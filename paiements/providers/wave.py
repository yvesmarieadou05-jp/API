"""Client minimal pour l'API Checkout de Wave Business.

Réglages attendus (config/settings.py, lus depuis .env) :
    WAVE_API_KEY            clé API (Bearer)
    WAVE_SIGNING_SECRET     optionnel : secret de signature des requêtes sortantes
                            (si la signature est activée sur la clé dans le portail Wave)
    WAVE_SUCCESS_URL / WAVE_ERROR_URL   pages de retour (HTTPS)
    WAVE_BASE_URL           défaut https://api.wave.com
"""
from .base import ProviderErreur
import hashlib
import hmac
import json
import time

import requests
from django.conf import settings

TIMEOUT = 10  # secondes


class  WaveErreur(ProviderErreur):
    """Échec d'appel à l'API Wave."""


def _entetes(corps: str, cle_idempotence: str | None) -> dict:
    entetes = {
        "Authorization": f"Bearer {settings.WAVE_API_KEY}",
        "Content-Type": "application/json",
    }
    if cle_idempotence:
        entetes["Idempotency-Key"] = cle_idempotence
    secret = getattr(settings, "WAVE_SIGNING_SECRET", "")
    if secret:
        t = str(int(time.time()))
        signature = hmac.new(
            secret.encode(), (t + corps).encode(), hashlib.sha256
        ).hexdigest()
        entetes["Wave-Signature"] = f"t={t},v1={signature}"
    return entetes


def creer_session(*, montant, reference: str) -> dict:
    """Crée une session de paiement Wave.

    `reference` = Transaction.reference (devient `client_reference` chez Wave,
    c'est le lien entre l'événement Wave et notre base).
    Retourne le JSON Wave : utiliser `id` et `wave_launch_url`.
    """
    if montant != int(montant):
        raise WaveErreur("Le XOF n'a pas de décimales.")
    corps = json.dumps(
        {
            "amount": str(int(montant)),
            "currency": "XOF",
            "client_reference": reference,
            "success_url": settings.WAVE_SUCCESS_URL,
            "error_url": settings.WAVE_ERROR_URL,
        }
    )
    base = getattr(settings, "WAVE_BASE_URL", "https://api.wave.com")
    try:
        # `data=corps` : on envoie exactement la chaîne qui a été signée.
        r = requests.post(
            f"{base}/v1/checkout/sessions",
            data=corps,
            headers=_entetes(corps, cle_idempotence=reference),
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise WaveErreur("Wave injoignable") from exc
    if r.status_code not in (200, 201):
        raise WaveErreur(f"Wave a répondu {r.status_code}")
    data = r.json()
    return {"id": data["id"], "url": data["wave_launch_url"]}
