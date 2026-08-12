from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

from core.validators import normaliser_telephone, valider_telephone


class UtilisateurManager(BaseUserManager):
    """Manager custom : la connexion se fait par téléphone, pas par username."""

    def create_user(self, telephone, nom, prenom, password=None, **extra_fields):
        """Crée un utilisateur standard.

        Le paramètre s'appelle `password` (et non `mot_de_passe`) car c'est le nom
        imposé par le contrat de `BaseUserManager` : `manage.py createsuperuser`
        appelle `create_superuser(..., password=...)`. Avec l'ancienne signature,
        le mot de passe saisi arrivait dans `**extra_fields`, était écrit en clair
        dans le champ `password` puis écrasé par `set_password(None)` — produisant
        un compte administrateur dont le mot de passe était inutilisable.
        L'alias `mot_de_passe` reste accepté pour compatibilité.
        """
        password = extra_fields.pop('mot_de_passe', None) or password

        if not telephone:
            raise ValueError("Le numéro de téléphone est obligatoire.")
        if not password:
            raise ValueError("Le mot de passe est obligatoire.")

        telephone = normaliser_telephone(telephone)
        email = extra_fields.pop('email', None)
        if email:
            email = self.normalize_email(email)

        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)

        utilisateur = self.model(
            telephone=telephone,
            nom=nom,
            prenom=prenom,
            email=email or None,
            **extra_fields
        )
        utilisateur.set_password(password)
        utilisateur.full_clean(exclude=['password'])
        utilisateur.save(using=self._db)
        return utilisateur

    def create_superuser(self, telephone, nom, prenom, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)

        # Un « superuser » sans les deux drapeaux n'aurait pas accès à l'admin :
        # mieux vaut échouer explicitement qu'obtenir un compte inutilisable.
        if extra_fields.get('is_staff') is not True:
            raise ValueError("Un superutilisateur doit avoir is_staff=True.")
        if extra_fields.get('is_superuser') is not True:
            raise ValueError("Un superutilisateur doit avoir is_superuser=True.")

        return self.create_user(telephone, nom, prenom, password, **extra_fields)


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    STATUT_ACTIF = 'actif'
    STATUT_CHOICES = [
        (STATUT_ACTIF, 'Actif'),
        ('inactif', 'Inactif'),
        ('suspendu', 'Suspendu'),
    ]

    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    email = models.EmailField(max_length=150, unique=True, null=True, blank=True)
    # 20 caractères : un numéro international (+225 07 00 00 00 01) ne tient pas
    # dans les 10 caractères d'origine, ce qui rejetait tous les comptes hors
    # format national.
    telephone = models.CharField(
        max_length=20, unique=True, validators=[valider_telephone], db_index=True
    )
    statut_compte = models.CharField(max_length=20, choices=STATUT_CHOICES, default=STATUT_ACTIF)
    date_creation = models.DateTimeField(auto_now_add=True)

    # Champs requis par Django pour le système d'auth / admin
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UtilisateurManager()

    USERNAME_FIELD = 'telephone'
    REQUIRED_FIELDS = ['nom', 'prenom']

    class Meta:
        db_table = 'utilisateurs'
        verbose_name = 'Utilisateur'
        verbose_name_plural = 'Utilisateurs'

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.telephone})"

    @property
    def est_actif_metier(self):
        """Actif au sens Django ET au sens métier (non suspendu)."""
        return self.is_active and self.statut_compte == self.STATUT_ACTIF

    def save(self, *args, **kwargs):
        if self.telephone:
            self.telephone = normaliser_telephone(self.telephone)
        if not self.email:
            # Évite la collision d'unicité entre plusieurs chaînes vides.
            self.email = None
        return super().save(*args, **kwargs)


class Role(models.Model):
    nom_role = models.CharField(max_length=150, unique=True)

    class Meta:
        db_table = 'roles'
        ordering = ['nom_role']

    def __str__(self):
        return self.nom_role


class UtilisateurRole(models.Model):
    utilisateur = models.ForeignKey(
        Utilisateur, on_delete=models.CASCADE, related_name='utilisateur_roles'
    )
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_utilisateurs')

    class Meta:
        db_table = 'utilisateurs_roles'
        unique_together = (('utilisateur', 'role'),)

    def __str__(self):
        return f"{self.utilisateur} - {self.role}"
