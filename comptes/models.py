from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.db import models


class UtilisateurManager(BaseUserManager):
    """Manager custom : la connexion se fait par téléphone, pas par username."""

    def create_user(self, telephone, nom, prenom, mot_de_passe=None, **extra_fields):
        if not telephone:
            raise ValueError("Le numéro de téléphone est obligatoire.")
        utilisateur = self.model(
            telephone=telephone,
            nom=nom,
            prenom=prenom,
            email=extra_fields.pop('email', None),
            **extra_fields
        )
        utilisateur.set_password(mot_de_passe)
        utilisateur.save(using=self._db)
        return utilisateur

    def create_superuser(self, telephone, nom, prenom, mot_de_passe=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(telephone, nom, prenom, mot_de_passe, **extra_fields)


class Utilisateur(AbstractBaseUser, PermissionsMixin):
    STATUT_CHOICES = [
        ('actif', 'Actif'),
        ('inactif', 'Inactif'),
        ('suspendu', 'Suspendu'),
    ]

    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100)
    email = models.EmailField(max_length=150, unique=True, null=True, blank=True)
    telephone = models.CharField(max_length=10, unique=True)
    statut_compte = models.CharField(max_length=20, choices=STATUT_CHOICES, default='actif')
    date_creation = models.DateTimeField(auto_now_add=True)

    # Champs requis par Django pour le système d'auth / admin
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    objects = UtilisateurManager()

    USERNAME_FIELD = 'telephone'       # on se connecte avec le téléphone
    REQUIRED_FIELDS = ['nom', 'prenom']  # demandés en plus lors de createsuperuser

    class Meta:
        db_table = 'utilisateurs'

    def __str__(self):
        return f"{self.prenom} {self.nom} ({self.telephone})"


class Role(models.Model):
    nom_role = models.CharField(max_length=150, unique=True)

    class Meta:
        db_table = 'roles'

    def __str__(self):
        return self.nom_role


class UtilisateurRole(models.Model):
    utilisateur = models.ForeignKey(Utilisateur, on_delete=models.CASCADE, related_name='utilisateur_roles')
    role = models.ForeignKey(Role, on_delete=models.CASCADE, related_name='role_utilisateurs')

    class Meta:
        db_table = 'utilisateurs_roles'
        unique_together = (('utilisateur', 'role'),)

    def __str__(self):
        return f"{self.utilisateur} - {self.role}"
