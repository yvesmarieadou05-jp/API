from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Cotisation, Paiement, Penalite
from .serializers import CotisationSerializer, PaiementSerializer, PenaliteSerializer


class CotisationViewSet(viewsets.ModelViewSet):
    """
    /api/cotisations/                  -> liste (filtrable ?membre=ID, ?statut=en_retard)
    /api/cotisations/{id}/enregistrer-paiement/  -> [POST] enregistrer un paiement et clore la cotisation
    """
    queryset = Cotisation.objects.all()
    serializer_class = CotisationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        membre_id = self.request.query_params.get('membre')
        statut = self.request.query_params.get('statut')
        if membre_id:
            queryset = queryset.filter(membre_id=membre_id)
        if statut:
            queryset = queryset.filter(statut=statut)
        return queryset

    @action(detail=True, methods=['post'], url_path='enregistrer-paiement')
    def enregistrer_paiement(self, request, pk=None):
        cotisation = self.get_object()
        data = request.data.copy()
        data['cotisation'] = cotisation.id

        serializer = PaiementSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        paiement = serializer.save()

        # Si le paiement est un succès, on marque la cotisation comme payée
        if paiement.statut == 'succes':
            cotisation.statut = 'payee'
            cotisation.save()

        return Response(serializer.data, status=status.HTTP_201_CREATED)


class PaiementViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/paiements/ -> historique en lecture (les créations passent par enregistrer-paiement)"""
    queryset = Paiement.objects.all()
    serializer_class = PaiementSerializer
    permission_classes = [permissions.IsAuthenticated]


class PenaliteViewSet(viewsets.ModelViewSet):
    """/api/penalites/ -> CRUD (filtrable ?membre=ID)"""
    queryset = Penalite.objects.all()
    serializer_class = PenaliteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        membre_id = self.request.query_params.get('membre')
        if membre_id:
            queryset = queryset.filter(membre_id=membre_id)
        return queryset
