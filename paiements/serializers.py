from rest_framework import serializers

from finance.models import Cotisation

from .models import Transaction


class TransactionSerializer(serializers.ModelSerializer):
    # À la création, le client désigne seulement la cotisation à payer et le
    # canal souhaité. Le montant est calculé par le serveur (reste dû).
    cotisation = serializers.PrimaryKeyRelatedField(queryset=Cotisation.objects.all())

    class Meta:
        model = Transaction
        fields = [
            'id', 'utilisateur', 'cotisation', 'montant', 'operateur',
            'reference', 'statut', 'date_transaction',
        ]
        # `statut` et `montant` sont en lecture seule : le client pouvait déclarer
        # lui-même `statut: "succes"` ou un montant arbitraire. Le statut ne peut
        # provenir que du callback vérifié du fournisseur.
        read_only_fields = [
            'reference', 'date_transaction', 'utilisateur', 'statut', 'montant',
        ]

    def validate_cotisation(self, cotisation):
        utilisateur = self.context['request'].user
        # Même message que la cotisation existe ou non : ne révèle rien sur celles
        # des autres membres.
        if cotisation.membre.utilisateur_id != utilisateur.id or cotisation.statut == 'payee':
            raise serializers.ValidationError("Cotisation introuvable ou déjà soldée.")
        return cotisation
