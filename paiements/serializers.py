from decimal import Decimal

from rest_framework import serializers

from .models import Transaction


class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = [
            'id', 'utilisateur', 'montant', 'operateur',
            'reference', 'statut', 'date_transaction',
        ]
        # `statut` passe en lecture seule : le client pouvait déclarer lui-même
        # `statut: "succes"` et faire apparaître une transaction mobile money
        # aboutie sans qu'aucun opérateur n'ait été sollicité. Le statut ne peut
        # provenir que du callback signé du fournisseur.
        read_only_fields = ['reference', 'date_transaction', 'utilisateur', 'statut']

    def validate_montant(self, value):
        if value < Decimal('0.01'):
            raise serializers.ValidationError("Le montant doit être strictement positif.")
        return value
