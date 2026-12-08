from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from core.audit import journaliser
from core.permissions import EstCompteActif, LectureMembreEcritureCreateur
from core.validators import parametre_entier

from .models import MembreTontine, TourBeneficiaire, Tontine
from .serializers import (
    MembreTontineImbriqueSerializer, MembreTontineSerializer,
    TontineDetailSerializer, TontineSerializer, TourBeneficiaireSerializer,
)


def tontines_visibles(utilisateur):
    """Tontines que l'utilisateur a le droit de voir : les siennes et celles où il siège.

    La version d'origine renvoyait `Tontine.objects.all()` : n'importe quel compte
    authentifié listait, renommait et supprimait les tontines des autres.
    """
    base = Tontine.objects.all()
    if utilisateur.is_staff:
        return base
    return base.filter(
        Q(createur=utilisateur) | Q(membres__utilisateur=utilisateur)
    ).distinct()


class TontineViewSet(viewsets.ModelViewSet):
    """
    /api/tontines/                   -> liste (les miennes), création
    /api/tontines/{id}/              -> détail, modification/suppression (créateur)
    /api/tontines/{id}/membres/      -> [GET] membres, [POST] ajout (créateur)
    /api/tontines/{id}/tour-actuel/  -> [GET] bénéficiaire du versement en cours
    /api/tontines/{id}/tour-suivant/ -> [POST] clôture le tour courant (créateur)
    """
    queryset = Tontine.objects.all()
    permission_classes = [
        permissions.IsAuthenticated, EstCompteActif, LectureMembreEcritureCreateur
    ]

    def get_queryset(self):
        return (
            tontines_visibles(self.request.user)
            .select_related('createur')
            .annotate(nombre_membres=Count('membres', filter=Q(membres__statut='actif'), distinct=True))
            # Ordre explicite : une pagination sur un queryset non ordonné peut
            # renvoyer deux fois la même ligne d'une page à l'autre.
            .order_by('-id')
        )

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return TontineDetailSerializer
        return TontineSerializer

    def perform_create(self, serializer):
        tontine = serializer.save(createur=self.request.user)
        journaliser(
            action='creation_tontine', table_concernee='tontines',
            utilisateur=self.request.user, request=self.request,
            nouvelle_valeur=f"id={tontine.id} nom={tontine.nom}",
        )

    def perform_destroy(self, instance):
        journaliser(
            action='suppression_tontine', table_concernee='tontines',
            utilisateur=self.request.user, request=self.request,
            ancienne_valeur=f"id={instance.id} nom={instance.nom}",
        )
        instance.delete()

    def _exiger_createur(self, tontine):
        if not (self.request.user.is_staff or tontine.createur_id == self.request.user.id):
            raise PermissionDenied("Seul le créateur de la tontine peut effectuer cette action.")

    @action(detail=True, methods=['get', 'post'], url_path='membres')
    def membres(self, request, pk=None):
        tontine = self.get_object()

        if request.method == 'GET':
            membres = tontine.membres.select_related('utilisateur').all()
            page = self.paginate_queryset(membres)
            serializer = MembreTontineImbriqueSerializer(page or membres, many=True)
            return self.get_paginated_response(serializer.data) if page is not None \
                else Response(serializer.data)

        self._exiger_createur(tontine)
        serializer = MembreTontineImbriqueSerializer(
            data=request.data, context={'tontine': tontine, 'request': request}
        )
        serializer.is_valid(raise_exception=True)
        membre = serializer.save(tontine=tontine)
        journaliser(
            action='ajout_membre_tontine', table_concernee='membres_tontines',
            utilisateur=request.user, request=request,
            nouvelle_valeur=f"tontine={tontine.id} utilisateur={membre.utilisateur_id}",
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], url_path='tour-actuel')
    def tour_actuel(self, request, pk=None):
        """Renvoie le prochain tour non encore versé (date_effective is null)."""
        tontine = self.get_object()
        tour = (
            tontine.tours.select_related('membre__utilisateur')
            .filter(date_effective__isnull=True).order_by('ordre').first()
        )
        if not tour:
            return Response(
                {"detail": "Tous les tours ont été distribués."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(TourBeneficiaireSerializer(tour).data)

    @action(detail=True, methods=['post'], url_path='tour-suivant')
    def tour_suivant(self, request, pk=None):
        """Clôture le tour courant après vérification des cotisations du cycle.

        Trois défauts sont corrigés ici :
        - la vérification annoncée dans la documentation n'existait pas, le tour
          pouvait être validé sans qu'aucun membre n'ait cotisé ;
        - n'importe quel compte authentifié pouvait déclencher l'action ;
        - deux requêtes simultanées clôturaient le même tour deux fois (course
          critique), d'où un verrou `select_for_update`.
        """
        from finance.models import Cotisation

        tontine = self.get_object()
        self._exiger_createur(tontine)

        with transaction.atomic():
            tour = (
                TourBeneficiaire.objects.select_for_update()
                .filter(tontine=tontine, date_effective__isnull=True)
                .order_by('ordre').first()
            )
            if not tour:
                raise ValidationError({"detail": "Aucun tour en attente."})

            impayees = Cotisation.objects.filter(
                membre__tontine=tontine,
                membre__statut='actif',
                date_echeance__lte=tour.date_prevue,
            ).exclude(statut='payee').count()
            if impayees:
                return Response(
                    {
                        "detail": "Le tour ne peut pas être clôturé : des cotisations "
                                  "du cycle restent impayées.",
                        "cotisations_impayees": impayees,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            tour.date_effective = timezone.now().date()
            tour.save(update_fields=['date_effective'])

        journaliser(
            action='cloture_tour', table_concernee='tours_beneficiaires',
            utilisateur=request.user, request=request,
            nouvelle_valeur=f"tour={tour.id} tontine={tontine.id}",
        )
        return Response(TourBeneficiaireSerializer(tour).data)


class MembreTontineViewSet(viewsets.ModelViewSet):
    """/api/membres-tontines/ -> adhésions des tontines auxquelles j'ai accès."""
    queryset = MembreTontine.objects.all()
    serializer_class = MembreTontineSerializer
    permission_classes = [
        permissions.IsAuthenticated, EstCompteActif, LectureMembreEcritureCreateur
    ]

    def get_queryset(self):
        queryset = (
            MembreTontine.objects
            .filter(tontine__in=tontines_visibles(self.request.user))
            .select_related('utilisateur', 'tontine')
            .order_by('id')
        )
        tontine_id = parametre_entier(self.request, 'tontine')
        utilisateur_id = parametre_entier(self.request, 'utilisateur')
        if tontine_id is not None:
            queryset = queryset.filter(tontine_id=tontine_id)
        if utilisateur_id is not None:
            queryset = queryset.filter(utilisateur_id=utilisateur_id)
        return queryset

    def _verifier_createur(self, tontine):
        if not (self.request.user.is_staff or tontine.createur_id == self.request.user.id):
            raise PermissionDenied(
                "Seul le créateur de la tontine peut gérer ses adhésions."
            )

    def perform_create(self, serializer):
        # Contrôle indispensable à la création : `has_object_permission` n'est pas
        # invoqué sur un POST, un membre pouvait donc s'auto-inscrire n'importe où.
        self._verifier_createur(serializer.validated_data['tontine'])
        membre = serializer.save()
        journaliser(
            action='ajout_membre_tontine', table_concernee='membres_tontines',
            utilisateur=self.request.user, request=self.request,
            nouvelle_valeur=f"tontine={membre.tontine_id} utilisateur={membre.utilisateur_id}",
        )

    def perform_update(self, serializer):
        self._verifier_createur(
            serializer.validated_data.get('tontine', serializer.instance.tontine)
        )
        serializer.save()


class TourBeneficiaireViewSet(viewsets.ModelViewSet):
    """/api/tours/ -> tours des tontines auxquelles j'ai accès (filtre ?tontine=ID)."""
    queryset = TourBeneficiaire.objects.all()
    serializer_class = TourBeneficiaireSerializer
    permission_classes = [
        permissions.IsAuthenticated, EstCompteActif, LectureMembreEcritureCreateur
    ]

    def get_queryset(self):
        queryset = (
            TourBeneficiaire.objects
            .filter(tontine__in=tontines_visibles(self.request.user))
            .select_related('membre__utilisateur', 'tontine')
            .order_by('tontine_id', 'ordre')
        )
        tontine_id = parametre_entier(self.request, 'tontine')
        if tontine_id is not None:
            queryset = queryset.filter(tontine_id=tontine_id)
        return queryset

    def _verifier_createur(self, tontine):
        if not (self.request.user.is_staff or tontine.createur_id == self.request.user.id):
            raise PermissionDenied("Seul le créateur de la tontine peut gérer ses tours.")

    def perform_create(self, serializer):
        self._verifier_createur(serializer.validated_data['tontine'])
        serializer.save()

    def perform_update(self, serializer):
        self._verifier_createur(
            serializer.validated_data.get('tontine', serializer.instance.tontine)
        )
        serializer.save()
