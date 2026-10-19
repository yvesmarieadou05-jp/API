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
