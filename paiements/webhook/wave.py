"""Callback Wave. Réglage : WAVE_WEBHOOK_SECRET (différent de la clé API).

Route (paiements/urls.py) :
    from .webhooks.wave import WaveCallbackView
    path("callback/wave/", WaveCallbackView.as_view())
"""
import hashlib
import hmac
import json
import logging
import time
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import EvenementWebhook, Transaction
from ..services.payement_services import confirmer_transaction, echouer_transaction

logger = logging.getLogger(__name__)

TOLERANCE_SECONDES = 300


def verifier_signature(corps: bytes, entete: str) -> bool:
    """Vérifie `Wave-Signature: t=<ts>,v1=<hmac>` (HMAC-SHA256 de ts + corps brut)."""
    secret = getattr(settings, "WAVE_WEBHOOK_SECRET", "")
    if not secret or not entete:
        return False
    horodatage, signatures = None, []
    for morceau in entete.split(","):
        cle, _, valeur = morceau.strip().partition("=")
        if cle == "t":
            horodatage = valeur
        elif cle == "v1":
            signatures.append(valeur)
    if not horodatage or not signatures:
        return False
    try:
        if abs(time.time() - int(horodatage)) > TOLERANCE_SECONDES:
            return False
    except ValueError:
        return False
    attendu = hmac.new(
        secret.encode(), horodatage.encode() + corps, hashlib.sha256
    ).hexdigest()
    return any(hmac.compare_digest(attendu, s) for s in signatures)


class WaveCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    def post(self, request):
        corps = request.body  # lire AVANT request.data
        if not verifier_signature(corps, request.headers.get("Wave-Signature", "")):
            logger.warning("Callback Wave : signature invalide")
            return Response(status=401)

        try:
            evenement = json.loads(corps)
        except ValueError:
            return Response(status=400)
        if not isinstance(evenement, dict):
            return Response(status=400)

        event_id = evenement.get("id")
        type_evt = evenement.get("type")
        data = evenement.get("data")
        if not isinstance(data, dict):
            data = {}

        with transaction.atomic():
            if event_id:
                _, cree = EvenementWebhook.objects.get_or_create(
                    fournisseur="wave", event_id=event_id
                )
                if not cree:
                    return Response(status=200)  # déjà traité

            tx = (
                Transaction.objects.select_for_update()
                .filter(reference=data.get("client_reference"))
                .first()
            )
            if tx is None or tx.statut != "en_cours":
                return Response(status=200)

            if type_evt == "checkout.session.completed":
                try:
                    montant_ok = Decimal(str(data.get("amount"))) == tx.montant
                except InvalidOperation:
                    montant_ok = False
                if not montant_ok or data.get("currency") != "XOF":
                    logger.error("Callback Wave : montant incohérent (tx %s)", tx.pk)
                    return Response(status=200)
                confirmer_transaction(tx)
            elif type_evt in ("checkout.session.payment_failed", "checkout.session.expired"):
                echouer_transaction(tx)

        # TODO : core.audit.journaliser(...) pour tracer le changement de statut.
        return Response(status=200)
