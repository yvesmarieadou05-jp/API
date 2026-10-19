from drf_spectacular.utils import extend_schema_field
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from core.serializers import MotDePasseField, TelephoneField

from .models import Role

Utilisateur = get_user_model()


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ['id', 'nom_role']


class UtilisateurSerializer(serializers.ModelSerializer):
    """Lecture d'un profil. Le mot de passe n'est jamais exposé."""

    roles = serializers.SerializerMethodField()

    class Meta:
        model = Utilisateur
        fields = [
            'id', 'nom', 'prenom', 'email', 'telephone',
            'statut_compte', 'date_creation', 'roles',
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_roles(self, obj) -> list[str]:
    # Les rôles sont préchargés par la vue grâce à prefetch_related.
      return [
            liaison.role.nom_role
            for liaison in obj.utilisateur_roles.all()
        ]





class ProfilSerializer(UtilisateurSerializer):
    """Mise à jour de SON PROPRE profil.

    `statut_compte` reste en lecture seule : la version d'origine permettait à un
    compte suspendu de se remettre lui-même en « actif » par un simple PATCH.
    `telephone` est également figé — c'est l'identifiant de connexion, le changer
    équivaut à une usurpation et doit passer par une procédure vérifiée par SMS.
    """

    class Meta(UtilisateurSerializer.Meta):
        read_only_fields = ['id', 'telephone', 'statut_compte', 'date_creation', 'roles']

    def validate_email(self, value):
        if not value:
            return None
        normalise = Utilisateur.objects.normalize_email(value)
        doublon = Utilisateur.objects.filter(email__iexact=normalise)
        if self.instance is not None:
            doublon = doublon.exclude(pk=self.instance.pk)
        if doublon.exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return normalise


class InscriptionSerializer(serializers.ModelSerializer):
    """Création d'un compte. Le mot de passe est écrit, jamais relu."""

    mot_de_passe = MotDePasseField()
    telephone = TelephoneField(max_length=20)

    class Meta:
        model = Utilisateur
        fields = ['id', 'nom', 'prenom', 'email', 'telephone', 'mot_de_passe']
        read_only_fields = ['id']

    def validate_telephone(self, value):
        if Utilisateur.objects.filter(telephone=value).exists():
            raise serializers.ValidationError("Ce numéro de téléphone est déjà enregistré.")
        return value

    def validate_email(self, value):
        if not value:
            return None
        normalise = Utilisateur.objects.normalize_email(value)
        if Utilisateur.objects.filter(email__iexact=normalise).exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return normalise

    @transaction.atomic
    def create(self, validated_data):
        mot_de_passe = validated_data.pop('mot_de_passe')
        # `create_user` est la seule voie de création : elle garantit le hachage du
        # mot de passe et empêche l'injection de is_staff / is_superuser depuis le
        # corps de la requête (privilege escalation).
        return Utilisateur.objects.create_user(password=mot_de_passe, **validated_data)


class ChangementMotDePasseSerializer(serializers.Serializer):
    ancien_mot_de_passe = serializers.CharField(write_only=True, trim_whitespace=False)
    nouveau_mot_de_passe = MotDePasseField()

    def validate_ancien_mot_de_passe(self, value):
        utilisateur = self.context['request'].user
        if not utilisateur.check_password(value):
            raise serializers.ValidationError("Ancien mot de passe incorrect.")
        return value

    def validate(self, attrs):
        if attrs['ancien_mot_de_passe'] == attrs['nouveau_mot_de_passe']:
            raise serializers.ValidationError(
                {"nouveau_mot_de_passe": "Le nouveau mot de passe doit être différent de l'ancien."}
            )
        return attrs


class DeconnexionSerializer(serializers.Serializer):
    """Révocation explicite d'un refresh token (endpoint de déconnexion)."""

    refresh = serializers.CharField(write_only=True)
