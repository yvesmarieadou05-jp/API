import uuid
from rest_framework import serializers, viewsets, permissions
from .models import Transaction


class TransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transaction
        fields = ['id', 'utilisateur', 'montant', 'operateur', 'reference', 'statut', 'date_transaction']
        read_only_fields = ['reference', 'date_transaction', 'utilisateur']


class TransactionViewSet(viewsets.ModelViewSet):
    """
    /api/transactions/  -> liste les transactions DE L'UTILISATEUR CONNECTÉ
    La référence est générée automatiquement (ex: TXN-3F8A2B1C).
    """
    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Transaction.objects.filter(utilisateur=self.request.user)

    def perform_create(self, serializer):
        reference = f"TXN-{uuid.uuid4().hex[:8].upper()}"
        serializer.save(utilisateur=self.request.user, reference=reference)
