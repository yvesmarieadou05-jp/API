from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from core.serializers import MotDePasseField, TelephoneField

from .models import LogAudit, ParametreSysteme, Session


class LogAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = LogAudit
        fields = [
            'id', 'utilisateur', 'action', 'table_concernee',
            'ancienne_valeur', 'nouvelle_valeur', 'date_action', 'adresse_ip',
        ]
        read_only_fields = fields  # les logs ne se créent jamais via l'API


class SessionSerializer(serializers.ModelSerializer):
    """Le jeton n'est plus exposé.

    L'ancien sérialiseur renvoyait le champ `token` en clair : un simple
    `GET /api/securite/sessions/` livrait des jetons de session directement
    rejouables. Seul un identifiant tronqué non réutilisable subsiste.
    """

    empreinte = serializers.SerializerMethodField()
    expiree = serializers.BooleanField(source='est_expiree', read_only=True)

    class Meta:
        model = Session
        fields = [
            'id', 'empreinte', 'appareil', 'adresse_ip',
            'date_connexion', 'date_expiration', 'expiree',
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_empreinte(self, obj) -> str | None:
        return f"…{obj.token_hash[-8:]}" if obj.token_hash else None


class DemandeResetSerializer(serializers.Serializer):
    """Étape 1 : l'utilisateur demande un code via son téléphone."""

    telephone = TelephoneField(max_length=20)


class ConfirmationResetSerializer(serializers.Serializer):
    """Étape 2 : le code reçu + le nouveau mot de passe."""

    telephone = TelephoneField(max_length=20)
    code = serializers.CharField(min_length=6, max_length=6)
    nouveau_mot_de_passe = MotDePasseField()


class ParametreSystemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametreSysteme
        fields = ['id', 'cle', 'valeur']
