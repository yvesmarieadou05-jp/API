"""Contrôles de déploiement : `python manage.py check --deploy`."""
from django.conf import settings
from django.core.checks import Tags, Warning, register

# Caches qui ne se partagent pas entre processus.
CACHES_NON_PARTAGES = ('LocMemCache', 'DummyCache')


@register(Tags.security, deploy=True)
def verifier_cache_partage(app_configs, **kwargs):
    """Le throttling exige un cache partagé entre les processus (audit R-04)."""
    backend = settings.CACHES.get('default', {}).get('BACKEND', '')
    if backend.endswith(CACHES_NON_PARTAGES):
        return [
            Warning(
                "Le cache par défaut est local à chaque processus : la limitation "
                "de débit (connexion, inscription, réinitialisation) est multipliée "
                "par le nombre de workers.",
                hint="Définir REDIS_URL (et installer le paquet « redis »).",
                id='folopay.W001',
            )
        ]
    return []


@register(Tags.security, deploy=True)
def verifier_mode_paiement(app_configs, **kwargs):
    """Une instance de production ne doit pas tourner avec les clés de test PayDunya."""
    if getattr(settings, 'PAYDUNYA_MODE', '') == 'sandbox' and not settings.DEBUG:
        return [
            Warning(
                "PayDunya est en mode « sandbox » alors que DEBUG est désactivé : "
                "les paiements de test seraient acceptés comme de vrais paiements.",
                hint="PAYDUNYA_MODE=live avec les clés de production, "
                     "sauf sur une instance de recette volontairement en sandbox.",
                id='folopay.W002',
            )
        ]
    return []


@register(Tags.security, deploy=True)
def verifier_backend_sms(app_configs, **kwargs):
    """Hors DEBUG, le backend « console » refuse d'envoyer : aucun code ne partirait."""
    if getattr(settings, 'SMS_BACKEND', 'console') == 'console' and not settings.DEBUG:
        return [
            Warning(
                "SMS_BACKEND=console hors DEBUG : aucun code de réinitialisation "
                "de mot de passe ne sera envoyé.",
                hint="SMS_BACKEND=twilio avec TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM.",
                id='folopay.W003',
            )
        ]
    return []
