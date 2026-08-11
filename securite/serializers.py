from rest_framework import serializers
from .models import LogAudit, Session, ReinitialisationMotdepasse, ParametreSysteme


class LogAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = LogAudit
        fields = [
            'id', 'utilisateur', 'action', 'table_concernee',
            'ancienne_valeur', 'nouvelle_valeur', 'date_action', 'adresse_ip'
        ]
        read_only_fields = fields  # les logs ne se créent jamais manuellement via l'API


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Session
        fields = ['id', 'utilisateur', 'token', 'appareil', 'adresse_ip', 'date_connexion', 'date_expiration']
        read_only_fields = ['token', 'date_connexion']


class DemandeResetSerializer(serializers.Serializer):
    """Étape 1 : l'utilisateur demande un code via son téléphone."""
    telephone = serializers.CharField()


class ConfirmationResetSerializer(serializers.Serializer):
    """Étape 2 : l'utilisateur fournit le code reçu + son nouveau mot de passe."""
    telephone = serializers.CharField()
    code = serializers.CharField(max_length=10)
    nouveau_mot_de_passe = serializers.CharField(min_length=6)


class ParametreSystemeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParametreSysteme
        fields = ['id', 'cle', 'valeur']
