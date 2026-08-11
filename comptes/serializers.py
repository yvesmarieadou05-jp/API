from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import Role, UtilisateurRole

Utilisateur = get_user_model()


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = ['id', 'nom_role']


class UtilisateurSerializer(serializers.ModelSerializer):
    """Pour afficher/consulter un profil (jamais le mot de passe)."""
    roles = serializers.SerializerMethodField()

    class Meta:
        model = Utilisateur
        fields = ['id', 'nom', 'prenom', 'email', 'telephone', 'statut_compte', 'date_creation', 'roles']
        read_only_fields = ['date_creation']

    def get_roles(self, obj):
        return [ur.role.nom_role for ur in obj.utilisateur_roles.select_related('role').all()]


class InscriptionSerializer(serializers.ModelSerializer):
    """Pour créer un compte. Le mot de passe est écrit, jamais relu."""
    mot_de_passe = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = Utilisateur
        fields = ['nom', 'prenom', 'email', 'telephone', 'mot_de_passe']

    def create(self, validated_data):
        mot_de_passe = validated_data.pop('mot_de_passe')
        utilisateur = Utilisateur.objects.create_user(mot_de_passe=mot_de_passe, **validated_data)
        return utilisateur


class ChangementMotDePasseSerializer(serializers.Serializer):
    ancien_mot_de_passe = serializers.CharField(write_only=True)
    nouveau_mot_de_passe = serializers.CharField(write_only=True, min_length=6)

    def validate_ancien_mot_de_passe(self, value):
        utilisateur = self.context['request'].user
        if not utilisateur.check_password(value):
            raise serializers.ValidationError("Ancien mot de passe incorrect.")
        return value
