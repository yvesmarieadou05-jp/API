import uuid

from rest_framework import mixins, permissions, viewsets

from core.audit import journaliser
from core.permissions import EstCompteActif, EstProprietaire

from .models import Transaction
from .serializers import TransactionSerializer


class TransactionViewSet(mixins.CreateModelMixin,
                         mixins.RetrieveModelMixin,
                         mixins.ListModelMixin,
                         viewsets.GenericViewSet):
    """
    /api/transactions/ -> transactions DE L'UTILISATEUR CONNECTÉ.

    La référence est générée côté serveur (ex. TXN-3F8A2B1C).
    Les verbes de modification et de suppression sont retirés : un mouvement
    d'argent est un enregistrement comptable immuable. Le `ModelViewSet`
    d'origine autorisait PUT/PATCH/DELETE, permettant de réécrire ou d'effacer
    l'historique financier.
    """

    serializer_class = TransactionSerializer
    permission_classes = [permissions.IsAuthenticated, EstCompteActif, EstProprietaire]

    def get_queryset(self):
        return (
            Transaction.objects
            .filter(utilisateur=self.request.user)
            .order_by('-date_transaction')
        )

    def perform_create(self, serializer):
        transaction_creee = serializer.save(
            utilisateur=self.request.user,
            reference=f"TXN-{uuid.uuid4().hex[:12].upper()}",
            statut='en_cours',
        )
        journaliser(
            action='creation_transaction', table_concernee='transactions',
            utilisateur=self.request.user, request=self.request,
            nouvelle_valeur=(
                f"reference={transaction_creee.reference} "
                f"montant={transaction_creee.montant} "
                f"operateur={transaction_creee.operateur}"
            ),
        )
