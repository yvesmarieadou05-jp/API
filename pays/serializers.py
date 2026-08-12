from rest_framework import serializers

from .models import Pays


class PaysSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pays
        fields = [
            'id', 'nom', 'code_iso', 'indicatif_telephone',
            'langue_principale', 'devise', 'zone_mobile_money',
        ]
