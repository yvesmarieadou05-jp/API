import logging

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from core.audit import journaliser
from core.permissions import EstCompteActif, EstProprietaire

from .models import Transaction
from .serializers import TransactionSerializer
from .services.payement_services import (
    FournisseurIndisponible, PaiementErreur, initier_paiement,
)

logger = logging.getLogger(__name__)


class TransactionViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    """Initiation, consultation et liste des transactions de l'utilisateur connecté.

    POST {"cotisation": <id>, "operateur": "wave"} ouvre une session de paiement
    chez le fournisseur et renvoie `url_paiement`. Le montant est calculé par le
    serveur ; le statut ne change que par le callback du fournisseur.
    """
    queryset = Transaction.objects.all()
    serializer_class = TransactionSerializer
    permission_classes = [
        permissions.IsAuthenticated,
        EstCompteActif,
        EstProprietaire,
    ]

    def get_queryset(self):
        return (
            Transaction.objects
            .filter(utilisateur=self.request.user)
            .order_by('-date_transaction')
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            tx, url_paiement = initier_paiement(
                utilisateur=request.user,
                cotisation=serializer.validated_data['cotisation'],
                operateur=serializer.validated_data['operateur'],
            )
        except FournisseurIndisponible as exc:
            return Response(
                {
                    'detail': str(exc),
                    'reference': exc.transaction.reference,
                    'statut': exc.transaction.statut,
                },
                status=exc.http_status,
            )
        except PaiementErreur as exc:
            return Response({'detail': str(exc)}, status=exc.http_status)

        journaliser(
            action='creation_transaction',
            table_concernee='transactions',
            utilisateur=request.user,
            request=request,
            nouvelle_valeur=(
                f"reference={tx.reference} montant={tx.montant} "
                f"operateur={tx.operateur} cotisation={tx.cotisation_id}"
            ),
        )
        return Response(
            {
                'transaction': self.get_serializer(tx).data,
                'url_paiement': url_paiement,
            },
            status=status.HTTP_201_CREATED,
        )


class PaiementSuccesView(APIView):
    """Page de retour après paiement. Elle n'a AUCUN effet sur les comptes."""

    permission_classes = [permissions.AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({
            'message': (
                "Retour du fournisseur reçu. Le statut définitif est confirmé "
                "par le serveur : consultez votre transaction."
            )
        })


class PaiementAnnuleView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        return Response({
            'message': "Paiement annulé. Aucun montant n'a été débité par FoloPay."
        })
