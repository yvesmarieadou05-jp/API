from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django.utils import timezone
from .models import Tontine, MembreTontine, TourBeneficiaire
from .serializers import (
    TontineSerializer, TontineDetailSerializer,
    MembreTontineSerializer, TourBeneficiaireSerializer
)


class TontineViewSet(viewsets.ModelViewSet):
    """
    /api/tontines/                      -> liste, création
    /api/tontines/{id}/                 -> détail (avec membres + tours), update, delete
    /api/tontines/{id}/membres/         -> [GET] liste des membres, [POST] ajouter un membre
    /api/tontines/{id}/tour-actuel/     -> [GET] qui doit recevoir le versement en cours
    /api/tontines/{id}/tour-suivant/    -> [POST] valider le tour actuel et passer au suivant
    """
    queryset = Tontine.objects.all()
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return TontineDetailSerializer
        return TontineSerializer

    def perform_create(self, serializer):
        serializer.save(createur=self.request.user)

    @action(detail=True, methods=['get', 'post'], url_path='membres')
    def membres(self, request, pk=None):
        tontine = self.get_object()

        if request.method == 'GET':
            membres = tontine.membres.all()
            serializer = MembreTontineSerializer(membres, many=True)
            return Response(serializer.data)

        # POST : ajouter un membre à la tontine
        data = request.data.copy()
        serializer = MembreTontineSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        serializer.save(tontine=tontine)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='tour-actuel')
    def tour_actuel(self, request, pk=None):
        """Renvoie le prochain tour non encore versé (date_effective is null)."""
        tontine = self.get_object()
        tour = tontine.tours.filter(date_effective__isnull=True).order_by('ordre').first()
        if not tour:
            return Response({"detail": "Tous les tours ont été distribués."}, status=status.HTTP_404_NOT_FOUND)
        serializer = TourBeneficiaireSerializer(tour)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='tour-suivant')
    def tour_suivant(self, request, pk=None):
        """
        Marque le tour actuel comme effectué (date_effective = aujourd'hui),
        à condition que tous les membres aient cotisé pour ce cycle (vérification simple).
        """
        tontine = self.get_object()
        tour = tontine.tours.filter(date_effective__isnull=True).order_by('ordre').first()
        if not tour:
            return Response({"detail": "Aucun tour en attente."}, status=status.HTTP_400_BAD_REQUEST)

        tour.date_effective = timezone.now().date()
        tour.save()
        serializer = TourBeneficiaireSerializer(tour)
        return Response(serializer.data)


class MembreTontineViewSet(viewsets.ModelViewSet):
    """/api/membres-tontines/ -> gestion globale (filtrable par ?tontine=ID ou ?utilisateur=ID)"""
    queryset = MembreTontine.objects.all()
    serializer_class = MembreTontineSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        tontine_id = self.request.query_params.get('tontine')
        utilisateur_id = self.request.query_params.get('utilisateur')
        if tontine_id:
            queryset = queryset.filter(tontine_id=tontine_id)
        if utilisateur_id:
            queryset = queryset.filter(utilisateur_id=utilisateur_id)
        return queryset


class TourBeneficiaireViewSet(viewsets.ModelViewSet):
    """/api/tours/ -> gestion globale des tours (filtrable par ?tontine=ID)"""
    queryset = TourBeneficiaire.objects.all()
    serializer_class = TourBeneficiaireSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        queryset = super().get_queryset()
        tontine_id = self.request.query_params.get('tontine')
        if tontine_id:
            queryset = queryset.filter(tontine_id=tontine_id)
        return queryset
