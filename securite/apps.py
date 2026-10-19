from django.apps import AppConfig


class SecuriteConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'securite'
    verbose_name = 'Sécurité et audit'

    def ready(self):
        from core import checks  # noqa: F401  (enregistre les contrôles de déploiement)
