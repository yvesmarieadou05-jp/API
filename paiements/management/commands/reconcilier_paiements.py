"""Réconciliation des transactions restées « en_cours ».

Une notification (IPN) peut se perdre : serveur redémarré, panne réseau, PayDunya
qui abandonne après quelques essais. Sans ce job, le membre a payé mais sa
cotisation reste ouverte. La commande relit l'état RÉEL de chaque facture chez le
fournisseur et applique les mêmes règles que le webhook.

À planifier toutes les 10 minutes environ :
    Linux   : */10 * * * *  cd /chemin/projet && venv/bin/python manage.py reconcilier_paiements
    Windows : Planificateur de tâches -> venv\\Scripts\\python.exe manage.py reconcilier_paiements

Une transaction encore « pending » chez le fournisseur n'est PAS passée en échec :
la facture peut toujours être payée, et une transaction déjà en échec ignorerait ce
paiement tardif. Elle reste « en_cours ». Pour que ces factures abandonnées ne
s'accumulent pas en tête de file, seules les transactions des `--age-max-jours`
derniers jours sont examinées, les plus récentes d'abord.
"""
import logging
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction as db_transaction
from django.utils import timezone

from paiements.models import Transaction
from paiements.providers import PROVIDERS, ProviderErreur
from paiements.services.payement_services import (
    appliquer_etat_fournisseur, echouer_transaction,
)

logger = logging.getLogger(__name__)

# En dessous, on risquerait de classer « sans session » une transaction dont la
# session est simplement en cours de création, puis d'ignorer le paiement qui suit.
DELAI_MINIMUM_MINUTES = 5


class Command(BaseCommand):
    help = "Règle les transactions « en_cours » en relisant leur état chez le fournisseur."

    def add_arguments(self, parser):
        parser.add_argument(
            '--delai-minutes', type=int, default=15,
            help=f"N'examine que les transactions plus anciennes que ce délai "
                 f"(défaut : 15, minimum : {DELAI_MINIMUM_MINUTES}).",
        )
        parser.add_argument(
            '--age-max-jours', type=int, default=7,
            help="N'examine pas les transactions plus anciennes que cela (défaut : 7).",
        )
        parser.add_argument(
            '--limite', type=int, default=200,
            help="Nombre maximal de transactions examinées par passage (défaut : 200).",
        )
        parser.add_argument(
            '--dry-run', action='store_true',
            help="Interroge le fournisseur et affiche l'état trouvé, sans rien modifier.",
        )

    def handle(self, *args, **options):
        if options['delai_minutes'] < DELAI_MINIMUM_MINUTES:
            raise CommandError(
                f"--delai-minutes doit valoir au moins {DELAI_MINIMUM_MINUTES}."
            )
        fournisseur = PROVIDERS.get(settings.PAIEMENT_FOURNISSEUR)
        if fournisseur is None:
            raise CommandError("Aucun fournisseur de paiement n'est configuré.")

        maintenant = timezone.now()
        identifiants = list(
            Transaction.objects
            .filter(
                statut='en_cours',
                date_transaction__lt=maintenant - timedelta(minutes=options['delai_minutes']),
                date_transaction__gte=maintenant - timedelta(days=options['age_max_jours']),
            )
            .order_by('-date_transaction')  # les paiements récents d'abord
            .values_list('pk', flat=True)[:options['limite']]
        )
        simulation = options['dry_run']
        bilan = Counter()

        for pk in identifiants:
            # Une transaction en erreur ne doit jamais empêcher de traiter les suivantes.
            try:
                bilan[self._traiter(pk, fournisseur, simulation)] += 1
            except Exception:
                logger.exception("Réconciliation : échec sur la transaction %s", pk)
                bilan['erreur'] += 1

        self.stdout.write(
            f"Réconciliation{' (simulation)' if simulation else ''} : "
            f"{len(identifiants)} transaction(s) examinée(s)."
        )
        for cle, nombre in sorted(bilan.items()):
            self.stdout.write(f"  {cle} : {nombre}")
        if bilan['incoherent']:
            self.stderr.write(
                "ATTENTION : des factures ont un montant ou une référence incohérents. "
                "Rien n'a été crédité ; vérifiez-les dans le tableau de bord PayDunya."
            )
        if bilan['erreur']:
            self.stderr.write(
                "ATTENTION : des transactions n'ont pas pu être traitées (voir les logs)."
            )

    def _traiter(self, pk, fournisseur, simulation):
        """Traite une transaction ; retourne la clé du bilan."""
        tx = Transaction.objects.get(pk=pk)

        if not tx.fournisseur_session_id:
            # N'a jamais atteint le fournisseur (arrêt brutal entre la création de la
            # transaction et l'ouverture de la session) : rien à payer.
            if not simulation:
                self._regler(pk, echouer_transaction)
            return 'sans_session'

        try:
            confirmation = fournisseur.confirmer(tx.fournisseur_session_id)
        except ProviderErreur:
            return 'fournisseur_injoignable'

        if simulation:
            return f"chez_le_fournisseur:{confirmation.get('status')}"

        resultat = self._regler(pk, lambda t: appliquer_etat_fournisseur(t, confirmation))
        return resultat or 'deja_traitee'

    @staticmethod
    def _regler(pk, action):
        """Applique `action` sous verrou, seulement si la transaction est toujours en_cours."""
        with db_transaction.atomic():
            tx = Transaction.objects.select_for_update().get(pk=pk)
            if tx.statut != 'en_cours':
                return None  # traitée entre-temps par le webhook
            return action(tx)
