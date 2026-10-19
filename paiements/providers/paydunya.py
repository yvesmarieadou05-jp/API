"""Client PayDunya (mode « checkout » : page de paiement hébergée par PayDunya).

Réglages (config/settings.py, lus depuis .env) :
    PAYDUNYA_MODE            "sandbox" (défaut) ou "live"
    PAYDUNYA_MASTER_KEY, PAYDUNYA_PUBLIC_KEY, PAYDUNYA_PRIVATE_KEY, PAYDUNYA_TOKEN
    PAYDUNYA_STORE_NAME
    PAYDUNYA_RETURN_URL, PAYDUNYA_CANCEL_URL   pages de retour (HTTPS)
    PAYDUNYA_CALLBACK_URL    URL publique COMPLÈTE de l'IPN (webhook)
"""
import requests
from django.conf import settings

from .base import ProviderErreur

TIMEOUT = 10  # secondes


def _base() -> str:
    if getattr(settings, "PAYDUNYA_MODE", "sandbox") == "live":
        return "https://app.paydunya.com/api/v1"
    return "https://app.paydunya.com/sandbox-api/v1"


def _entetes() -> dict:
    entetes = {
        "Content-Type": "application/json",
        "PAYDUNYA-MASTER-KEY": settings.PAYDUNYA_MASTER_KEY,
        "PAYDUNYA-PRIVATE-KEY": settings.PAYDUNYA_PRIVATE_KEY,
        "PAYDUNYA-TOKEN": settings.PAYDUNYA_TOKEN,
    }
    if settings.PAYDUNYA_PUBLIC_KEY:
        entetes["PAYDUNYA-PUBLIC-KEY"] = settings.PAYDUNYA_PUBLIC_KEY
    return entetes


def _json(reponse) -> dict:
    try:
        data = reponse.json()
    except ValueError as exc:
        raise ProviderErreur("Réponse PayDunya illisible") from exc
    if not isinstance(data, dict):
        raise ProviderErreur("Réponse PayDunya inattendue")
    return data


def creer_session(*, montant, reference: str) -> dict:
    """Crée une facture PayDunya. Retourne {"id": <token>, "url": <page de paiement>}.

    `reference` (notre Transaction.reference) est aussi transmise en custom_data.
    """
    if montant != int(montant):
        raise ProviderErreur("Le XOF n'a pas de décimales.")
    corps = {
        "invoice": {
            "total_amount": int(montant),
            "description": f"Cotisation {reference[:8]}",
        },
        "store": {"name": settings.PAYDUNYA_STORE_NAME},
        "custom_data": {"reference": reference},
        "actions": {
            "return_url": settings.PAYDUNYA_RETURN_URL,
            "cancel_url": settings.PAYDUNYA_CANCEL_URL,
            "callback_url": settings.PAYDUNYA_CALLBACK_URL,
        },
    }
    try:
        r = requests.post(
            f"{_base()}/checkout-invoice/create",
            json=corps, headers=_entetes(), timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise ProviderErreur("PayDunya injoignable") from exc
    data = _json(r)
    if r.status_code != 200 or data.get("response_code") != "00":
        raise ProviderErreur(
            f"PayDunya a refusé la facture "
            f"(HTTP {r.status_code}, réponse : {data})"
        )
    return {"id": data.get("token"), "url": data.get("response_text")}


def confirmer(token: str) -> dict:
    """Relit auprès de PayDunya l'état RÉEL d'une facture (source de vérité)."""
    try:
        r = requests.get(
            f"{_base()}/checkout-invoice/confirm/{token}",
            headers=_entetes(), timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise ProviderErreur("PayDunya injoignable") from exc
    if r.status_code != 200:
        raise ProviderErreur(f"Confirmation PayDunya : HTTP {r.status_code}")
    data = _json(r)
    # Un statut isolé ne suffit pas : PayDunya doit déclarer que la facture a été
    # trouvée ("00"). Vérifié ici pour que le webhook et le job de réconciliation
    # appliquent la même règle.
    if data.get("response_code") != "00":
        raise ProviderErreur("Confirmation PayDunya : réponse invalide")
    return data
