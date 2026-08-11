from django.db import models
from django.conf import settings


class LogAudit(models.Model):
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='logs_audit'
    )
    action = models.CharField(max_length=100)
    table_concernee = models.CharField(max_length=100)
    ancienne_valeur = models.TextField(blank=True, null=True)
    nouvelle_valeur = models.TextField(blank=True, null=True)
    date_action = models.DateTimeField(auto_now_add=True)
    adresse_ip = models.GenericIPAddressField(blank=True, null=True)

    class Meta:
        db_table = 'logs_audit'
        ordering = ['-date_action']

    def __str__(self):
        return f"{self.action} sur {self.table_concernee}"


class Session(models.Model):
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sessions')
    token = models.CharField(max_length=255, unique=True)
    appareil = models.CharField(max_length=150, blank=True, null=True)
    adresse_ip = models.GenericIPAddressField(blank=True, null=True)
    date_connexion = models.DateTimeField(auto_now_add=True)
    date_expiration = models.DateTimeField()

    class Meta:
        db_table = 'sessions'

    def __str__(self):
        return f"Session {self.utilisateur} - {self.appareil}"


class ReinitialisationMotdepasse(models.Model):
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reinitialisations')
    code = models.CharField(max_length=10)
    expiration = models.DateTimeField()
    utilise = models.BooleanField(default=False)

    class Meta:
        db_table = 'reinitialisation_motdepasse'

    def __str__(self):
        return f"Reset {self.utilisateur} - {self.code}"


class ParametreSysteme(models.Model):
    cle = models.CharField(max_length=100, unique=True)
    valeur = models.TextField()

    class Meta:
        db_table = 'parametres_systeme'

    def __str__(self):
        return self.cle
