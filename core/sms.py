"""Envoi de SMS avec fournisseur interchangeable.

Réglages (.env -> settings.py) :
    SMS_BACKEND          "console" (dev) ou "twilio"
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM

Usage, dans securite/views.py après génération du code de réinitialisation :
    from core.sms import envoyer_sms
    envoyer_sms(telephone, f"FoloPay : votre code est {code}. Valable 15 minutes.")

Un fournisseur local (Orange, MTN) s'ajoute en écrivant une fonction
_envoyer_<nom> et en l'enregistrant dans BACKENDS.
"""
import logging

import requests
from django.conf import settings

logger = logging.getLogger(__name__)
TIMEOUT = 10


class SmsErreur(Exception):
    pass


def _envoyer_console(telephone: str, message: str) -> None:
    # Dev uniquement : le message (donc le code) apparaît dans les logs.
    if not settings.DEBUG:
        raise SmsErreur("Backend console interdit hors DEBUG")
    logger.info("SMS vers %s : %s", telephone, message)


def _envoyer_twilio(telephone: str, message: str) -> None:
    sid = settings.TWILIO_ACCOUNT_SID
    try:
        r = requests.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            auth=(sid, settings.TWILIO_AUTH_TOKEN),
            data={"From": settings.TWILIO_FROM, "To": telephone, "Body": message},
            timeout=TIMEOUT,
        )
    except requests.RequestException as exc:
        raise SmsErreur("Fournisseur SMS injoignable") from exc
    if r.status_code >= 300:
        raise SmsErreur(f"Fournisseur SMS : HTTP {r.status_code}")


BACKENDS = {"console": _envoyer_console, "twilio": _envoyer_twilio}


def envoyer_sms(telephone: str, message: str) -> bool:
    """Retourne True si envoyé. Ne lève jamais : la réponse de l'API de
    réinitialisation doit rester identique que l'envoi réussisse ou non
    (pour ne pas révéler quels numéros existent)."""
    backend = BACKENDS.get(getattr(settings, "SMS_BACKEND", "console"))
    try:
        if backend is None:
            raise SmsErreur("SMS_BACKEND inconnu")
        backend(telephone, message)
        return True
    except SmsErreur:
        logger.exception("Échec d'envoi SMS")
        return False
