import hashlib
import hmac
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


class LogAudit(models.Model):
    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='logs_audit'
    )
    action = models.CharField(max_length=100, db_index=True)
    table_concernee = models.CharField(max_length=100)
    ancienne_valeur = models.TextField(blank=True, null=True)
    nouvelle_valeur = models.TextField(blank=True, null=True)
    date_action = models.DateTimeField(auto_now_add=True)
    adresse_ip = models.GenericIPAddressField(blank=True, null=True)

    class Meta:
        db_table = 'logs_audit'
        ordering = ['-date_action']
        indexes = [
            models.Index(fields=['-date_action', 'action'], name='logaudit_date_action_idx')
        ]

    def __str__(self):
        return f"{self.action} sur {self.table_concernee}"


class Session(models.Model):
    """Trace des sessions actives (appareil, IP, expiration).

    Le token n'est plus stocké en clair : seule son empreinte SHA-256 est
    conservée. Une base compromise ne livre donc plus de jetons rejouables.
    """

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='sessions'
    )
    token_hash = models.CharField(max_length=64, unique=True)
    appareil = models.CharField(max_length=150, blank=True, null=True)
    adresse_ip = models.GenericIPAddressField(blank=True, null=True)
    date_connexion = models.DateTimeField(auto_now_add=True)
    date_expiration = models.DateTimeField()

    class Meta:
        db_table = 'sessions'
        ordering = ['-date_connexion']

    def __str__(self):
        return f"Session {self.utilisateur} - {self.appareil}"

    @staticmethod
    def empreinte(token):
        return hashlib.sha256(token.encode('utf-8')).hexdigest()

    @property
    def est_expiree(self):
        return self.date_expiration <= timezone.now()


class ReinitialisationMotdepasse(models.Model):
    """Code de réinitialisation à usage unique.

    Trois faiblesses de l'implémentation d'origine sont corrigées :
    - le code était généré par `random.randint`, un générateur pseudo-aléatoire
      non cryptographique dont l'état est reconstructible ;
    - il était stocké en clair, donc directement exploitable en cas de fuite ;
    - aucun compteur de tentatives ne limitait l'énumération des 10^6 valeurs.
    """

    LONGUEUR_CODE = 6
    MAX_TENTATIVES = 5

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='reinitialisations'
    )
    code_hash = models.CharField(max_length=64)
    expiration = models.DateTimeField()
    utilise = models.BooleanField(default=False)
    tentatives = models.PositiveSmallIntegerField(default=0)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'reinitialisation_motdepasse'
        ordering = ['-id']
        indexes = [
            models.Index(fields=['utilisateur', 'utilise', '-id'], name='reinit_util_utilise_idx')
        ]

    def __str__(self):
        return f"Reset {self.utilisateur} ({'utilisé' if self.utilise else 'actif'})"

    @staticmethod
    def generer_code():
        """Code numérique à 6 chiffres tiré d'une source cryptographique."""
        return ''.join(secrets.choice('0123456789')
                       for _ in range(ReinitialisationMotdepasse.LONGUEUR_CODE))

    @staticmethod
    def hacher(code):
        # HMAC avec la clé du projet : une base volée ne permet pas de
        # pré-calculer les 10^6 empreintes possibles sans connaître le secret.
        return hmac.new(
            settings.SECRET_KEY.encode('utf-8'),
            str(code).encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()

    def code_valide(self, code):
        """Comparaison à temps constant, insensible aux attaques temporelles."""
        return hmac.compare_digest(self.code_hash, self.hacher(code))

    @property
    def est_exploitable(self):
        return (
            not self.utilise
            and self.tentatives < self.MAX_TENTATIVES
            and self.expiration > timezone.now()
        )


class ParametreSysteme(models.Model):
    cle = models.CharField(max_length=100, unique=True)
    valeur = models.TextField()

    class Meta:
        db_table = 'parametres_systeme'
        ordering = ['cle']

    def __str__(self):
        return self.cle
