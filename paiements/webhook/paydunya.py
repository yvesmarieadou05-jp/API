"""IPN PayDunya.

Route (paiements/urls.py) :
    from .webhook.paydunya import PaydunyaCallbackView
    path("callback/paydunya/", PaydunyaCallbackView.as_view())

SÉCURITÉ : le `hash` envoyé par PayDunya est le SHA-512 de votre clé principale,
une valeur FIXE. Il ne prouve pas l'intégrité du message et peut être rejoué s'il
fuit. On ne l'utilise donc que comme filtre ; la seule source de vérité est la
relecture de la facture auprès de PayDunya (`paydunya.confirmer`), dont on contrôle
le statut ET le montant.
"""
import hashlib
import hmac
import logging

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import EvenementWebhook, Transaction
from ..providers import paydunya
from ..providers.base import ProviderErreur
from ..services.payement_services import (
    appliquer_etat_fournisseur, signaler_paiement_tardif,
)

logger = logging.getLogger(__name__)


def _extraire(request):
    """Retourne (hash, token) que l'IPN arrive en JSON ou en formulaire.

    Le corps est fourni par un inconnu AVANT tout contrôle d'authenticité : toute
    forme inattendue (liste, chaîne, types imbriqués) donne (None, None), donc un
    refus 401, jamais une erreur 500.
    """
    d = request.data
    if not isinstance(d, dict):  # JSON liste/chaîne/nombre ; un QueryDict est un dict
        return None, None
    data = d.get("data")
    if isinstance(data, dict):
        facture = data.get("invoice")
        facture = facture if isinstance(facture, dict) else {}
        hash_recu = data.get("hash")
        token = facture.get("token") or data.get("token")
    else:
        hash_recu, token = d.get("data[hash]"), d.get("data[invoice][token]")
    return (
        hash_recu if isinstance(hash_recu, str) else None,
        token if isinstance(token, str) else None,
    )


def _hash_valide(hash_recu) -> bool:
    cle = settings.PAYDUNYA_MASTER_KEY
    if not cle or not hash_recu:
        # Sans clé configurée, le hash attendu serait celui de la chaîne vide, que
        # n'importe qui peut calculer : on refuse tout.
        return False
    attendu = hashlib.sha512(cle.encode()).hexdigest()
    return hmac.compare_digest(str(hash_recu).encode(), attendu.encode())


@extend_schema(exclude=True)  # appelé par PayDunya, pas par l'application mobile
class PaydunyaCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []
    parser_classes = [JSONParser, FormParser, MultiPartParser]

    def post(self, request):
        hash_recu, token = _extraire(request)
        if not token or not _hash_valide(hash_recu):
            logger.warning("IPN PayDunya rejetée (hash ou token manquant/invalide)")
            return Response(status=401)

        # Source de vérité : on relit la facture chez PayDunya.
        try:
            confirmation = paydunya.confirmer(token)
        except ProviderErreur:
            logger.exception("IPN PayDunya : confirmation impossible")
            return Response(status=503)  # la réconciliation rattrapera si besoin

        statut = confirmation.get("status")

        with transaction.atomic():
            tx = (
                Transaction.objects.select_for_update()
                .filter(fournisseur_session_id=token)
                .first()
            )
            if tx is None:
                return Response(status=200)  # jeton inconnu
            if tx.statut != "en_cours":
                if tx.statut == "echec" and statut == "completed":
                    # Argent reçu sur une transaction déjà close : à ne jamais ignorer
                    # en silence. Une seule trace par événement (les rejeux sont fréquents).
                    _, nouveau = EvenementWebhook.objects.get_or_create(
                        fournisseur="paydunya", event_id=f"{token}:{statut}"
                    )
                    if nouveau:
                        signaler_paiement_tardif(tx)
                return Response(status=200)  # déjà traitée

            EvenementWebhook.objects.get_or_create(
                fournisseur="paydunya", event_id=f"{token}:{statut}"
            )
            # Mêmes règles que le job de réconciliation : statut, montant, référence.
            appliquer_etat_fournisseur(tx, confirmation)

        return Response(status=200)
