"""Logique métier des paiements mobile money, indépendante du fournisseur.

Les vues et les webhooks appellent ces fonctions ; ils ne touchent jamais
directement au statut d'une Transaction.
"""
import logging
import uuid
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from core.audit import journaliser
from finance.models import Cotisation, Paiement
from notifications.models import Notification

from ..models import Transaction
from ..providers import PROVIDERS, ProviderErreur

logger = logging.getLogger(__name__)


class PaiementErreur(Exception):
    """Erreur métier présentable à l'utilisateur (refus de la demande)."""

    http_status = 400


class CotisationNonPayable(PaiementErreur):
    http_status = 409


class FournisseurIndisponible(PaiementErreur):
    """Le fournisseur n'a pas pu ouvrir de session de paiement."""

    http_status = 502

    def __init__(self, message, transaction):
        super().__init__(message)
        self.transaction = transaction


def reste_a_payer(cotisation):
    """Montant encore dû : cotisation moins paiements aboutis."""
    return cotisation.montant - cotisation.total_regle


def initier_paiement(*, utilisateur, cotisation, operateur):
    """Crée une Transaction « en_cours » et ouvre une session chez le fournisseur.

    Le montant n'est JAMAIS fourni par le client : c'est le reste à payer de la
    cotisation, calculé ici. Retourne (transaction, url_paiement).
    """
    fournisseur = PROVIDERS.get(settings.PAIEMENT_FOURNISSEUR)
    if fournisseur is None:
        raise PaiementErreur("Aucun fournisseur de paiement n'est configuré.")

    with db_transaction.atomic():
        # Verrou : deux demandes simultanées calculent le même reste à payer.
        cotisation = (
            Cotisation.objects.select_for_update()
            .select_related('membre')
            .get(pk=cotisation.pk)
        )
        if cotisation.membre.utilisateur_id != utilisateur.id:
            raise PaiementErreur("Cette cotisation ne vous concerne pas.")
        if cotisation.statut == 'payee':
            raise CotisationNonPayable("Cette cotisation est déjà soldée.")
        montant = reste_a_payer(cotisation)
        if montant <= 0:
            raise CotisationNonPayable("Cette cotisation est déjà soldée.")

        # Une seule session récente par cotisation, pour ne pas payer deux fois.
        # Bornée dans le temps : un membre qui ferme la page de paiement ne reçoit
        # aucune notification, donc une transaction « en_cours » peut ne jamais se
        # terminer. L'ancienne session reste « en_cours » et sera toujours créditée
        # si elle est payée plus tard (webhook ou réconciliation) ; un éventuel
        # double paiement tombe alors dans le cas « anomalie » de confirmer_transaction.
        delai = timedelta(minutes=settings.PAIEMENT_DELAI_SESSION_MINUTES)
        if Transaction.objects.filter(
            cotisation=cotisation, statut='en_cours',
            date_transaction__gte=timezone.now() - delai,
        ).exists():
            raise CotisationNonPayable(
                "Un paiement est déjà en cours pour cette cotisation. Terminez-le, "
                f"ou réessayez dans {settings.PAIEMENT_DELAI_SESSION_MINUTES} minutes."
            )

        tx = Transaction.objects.create(
            utilisateur=utilisateur,
            cotisation=cotisation,
            operateur=operateur,
            montant=montant,
            reference=f"TXN-{uuid.uuid4().hex[:12].upper()}",
            statut='en_cours',
        )

    # Appel réseau hors du verrou et de la transaction SQL.
    try:
        session = fournisseur.creer_session(montant=tx.montant, reference=tx.reference)
        session_id, url = session.get('id'), session.get('url')
        if not session_id or not url:
            raise ProviderErreur("Réponse du fournisseur incomplète")
    except Exception as exc:  # ProviderErreur, mais aussi toute réponse imprévue
        logger.exception("Échec de création de session pour %s", tx.reference)
        tx.statut = 'echec'
        tx.save(update_fields=['statut'])
        raise FournisseurIndisponible(
            "Impossible de créer la session de paiement. "
            "Aucun paiement ne doit être considéré comme réussi.",
            tx,
        ) from exc

    tx.fournisseur_session_id = session_id
    tx.save(update_fields=['fournisseur_session_id'])
    return tx, url


def confirmer_transaction(tx):
    """Passe la transaction à « succes » et solde la cotisation.

    À appeler UNIQUEMENT depuis le webhook, dans une transaction atomique, `tx`
    étant verrouillée (select_for_update) et encore « en_cours ».

    L'argent est bien reçu dès que le fournisseur confirme : la transaction passe
    donc toujours à « succes ». Si la cotisation ne peut plus l'absorber (déjà
    soldée entre-temps, par exemple par un encaissement manuel du créateur), aucun
    Paiement n'est créé, pour ne pas fausser les comptes ; l'anomalie est tracée
    dans la piste d'audit pour un remboursement manuel.
    """
    tx.statut = 'succes'
    tx.save(update_fields=['statut'])

    if tx.cotisation_id is None:
        _signaler_anomalie(tx, "transaction sans cotisation")
        return

    cotisation = Cotisation.objects.select_for_update().get(pk=tx.cotisation_id)
    if cotisation.statut == 'payee' or tx.montant > reste_a_payer(cotisation):
        _signaler_anomalie(tx, "paiement supérieur au reste dû de la cotisation")
        return

    paiement = Paiement.objects.create(
        cotisation=cotisation,
        montant=tx.montant,
        reference_transaction=tx.reference,
        fournisseur_paiement=settings.PAIEMENT_FOURNISSEUR,
        statut='succes',
    )
    if cotisation.total_regle >= cotisation.montant:
        cotisation.statut = 'payee'
        cotisation.save(update_fields=['statut'])

    journaliser(
        action='encaissement_cotisation', table_concernee='paiements',
        utilisateur=tx.utilisateur,
        nouvelle_valeur=(
            f"paiement={paiement.id} cotisation={cotisation.id} "
            f"montant={paiement.montant} transaction={tx.reference} "
            f"statut_cotisation={cotisation.statut}"
        ),
    )
    _notifier(
        tx.utilisateur, 'Paiement reçu', 'succes',
        f"Votre paiement de {_francs(tx.montant)} a bien été enregistré "
        f"(référence {tx.reference}).",
    )


def echouer_transaction(tx):
    """Passe la transaction à « echec » (annulation ou échec côté fournisseur)."""
    tx.statut = 'echec'
    tx.save(update_fields=['statut'])
    journaliser(
        action='echec_transaction', table_concernee='transactions',
        utilisateur=tx.utilisateur, nouvelle_valeur=f"transaction={tx.reference}",
    )
    _notifier(
        tx.utilisateur, 'Paiement non abouti', 'alerte',
        f"Votre paiement de {_francs(tx.montant)} n'a pas abouti "
        f"(référence {tx.reference}). Aucun montant n'a été enregistré : "
        "vous pouvez réessayer.",
    )


def appliquer_etat_fournisseur(tx, confirmation):
    """Applique à `tx` l'état de la facture RELU chez le fournisseur.

    Point d'entrée commun du webhook et du job de réconciliation, pour qu'ils
    appliquent exactement les mêmes règles. À appeler dans une transaction
    atomique, `tx` verrouillée et encore « en_cours ».

    Retourne : 'succes', 'echec', 'en_attente' ou 'incoherent' (référence ou
    montant qui ne correspondent pas : rien n'est crédité).
    """
    if not isinstance(confirmation, dict):
        return 'incoherent'
    statut = confirmation.get('status')
    # Types inattendus : jamais d'exception ici, sinon le callback se rejoue en boucle
    # et le job de réconciliation s'arrête sur cette transaction à chaque passage.
    facture = confirmation.get('invoice')
    facture = facture if isinstance(facture, dict) else {}
    donnees = confirmation.get('custom_data')
    reference = donnees.get('reference') if isinstance(donnees, dict) else None
    if not isinstance(reference, str):
        reference = None

    # La facture relue doit porter NOTRE référence. Une référence ABSENTE n'est pas
    # bloquante : la transaction est déjà retrouvée par le jeton de facture et le
    # montant est contrôlé, et le format réel de la réponse PayDunya reste à
    # confirmer en sandbox. Refuser ici ferait ignorer silencieusement de vrais
    # paiements. À rendre obligatoire une fois `custom_data` observé en sandbox.
    if reference and reference != tx.reference:
        logger.error("Référence incohérente chez le fournisseur (tx %s)", tx.pk)
        return 'incoherent'
    if not reference:
        logger.warning(
            "Facture sans référence de contrôle chez le fournisseur (tx %s)", tx.pk
        )

    if statut == 'completed':
        try:
            montant_ok = Decimal(str(facture.get('total_amount'))) == tx.montant
        except InvalidOperation:
            montant_ok = False
        if not montant_ok:
            logger.error("Montant incohérent chez le fournisseur (tx %s)", tx.pk)
            return 'incoherent'  # ne jamais créditer
        confirmer_transaction(tx)
        return 'succes'
    if statut in ('cancelled', 'failed'):
        echouer_transaction(tx)
        return 'echec'
    return 'en_attente'  # « pending » : une autre notification suivra


def signaler_paiement_tardif(tx):
    """Argent confirmé par le fournisseur sur une transaction déjà close (« echec »).

    Ne doit jamais passer inaperçu : trace d'audit + notification, pour régularisation
    ou remboursement manuel.
    """
    _signaler_anomalie(tx, f"paiement confirmé sur une transaction déjà « {tx.statut} »")


def _francs(montant):
    """10000.00 -> « 10 000 F CFA »."""
    return f"{montant:,.0f}".replace(',', ' ') + " F CFA"


def _notifier(utilisateur, titre, type_, message):
    """Crée une notification sans jamais faire échouer l'opération d'argent.

    Le savepoint isole l'écriture : une erreur ici n'annule pas le paiement déjà
    enregistré dans la transaction englobante.
    """
    try:
        with db_transaction.atomic():
            Notification.objects.create(
                utilisateur=utilisateur, titre=titre, type=type_, message=message
            )
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Échec de création de la notification « %s »", titre)


def _signaler_anomalie(tx, motif):
    logger.error("Anomalie de paiement %s : %s", tx.reference, motif)
    _notifier(
        tx.utilisateur, 'Paiement reçu, à régulariser', 'alerte',
        f"Votre paiement de {_francs(tx.montant)} (référence {tx.reference}) a été "
        "reçu mais ne peut pas être imputé automatiquement à la cotisation. "
        "Contactez le créateur de la tontine.",
    )
    journaliser(
        action='anomalie_paiement', table_concernee='transactions',
        utilisateur=tx.utilisateur,
        nouvelle_valeur=(
            f"transaction={tx.reference} montant={tx.montant} motif={motif} "
            "— argent reçu, à rembourser ou régulariser manuellement"
        ),
    )
