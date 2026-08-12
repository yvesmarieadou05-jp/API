from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'utilisateur', 'titre', 'message', 'type', 'lu', 'date_creation']
        # `utilisateur` était modifiable : n'importe quel compte pouvait injecter
        # une notification dans la boîte d'un autre membre — un canal de phishing
        # interne parfaitement crédible puisque le message paraissait émis par la
        # plateforme. Le destinataire est désormais imposé par le serveur.
        read_only_fields = ['utilisateur', 'date_creation']
