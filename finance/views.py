import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.db.models.functions import Coalesce
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from core.audit import journaliser
from core.permissions import EstCompteActif, LectureMembreEcritureCreateur
from core.validators import parametre_entier
from tontines.views import tontines_visibles

from .models import Cotisation, Paiement, Penalite
from .serializers import (
    CotisationSerializer, EnregistrementPaiementSerializer,
    PaiementSerializer, PenaliteSerializer,
)


class BaseFinanceViewSet(viewsets.ModelViewSet):
    """Socle commun : cloisonnement par tontine et contrôle du créateur en écriture.

    Les trois ViewSets financiers exposaient auparavant `objects.all()` : tout
    compte authentifié lisait et modifiait les cotisations, paiements et
    pénalités de l'ensemble des tontines de la plateforme.
    """

    permission_classes = [
        permissions.IsAuthenticated, EstCompteActif, LectureMembreEcritureCreateur
    ]

    def _tontines_autorisees(self):
        return tontines_visibles(self.request.user)

    def _verifier_createur(self, membre):
        tontine = membre.tontine
        if not (self.request.user.is_staff or tontine.createur_id == self.request.user.id):
            raise PermissionDenied(
                "Seul le créateur de la tontine peut gérer ses données financières."
            )


class CotisationViewSet(BaseFinanceViewSet):
    """
    /api/cotisations/                            -> liste (filtres ?membre= ?statut=)
    /api/cotisations/{id}/enregistrer-paiement/  -> [POST] encaisser un paiement
    """
    queryset = Cotisation.objects.all()
    serializer_class = CotisationSerializer

    def get_queryset(self):
        queryset = (
            Cotisation.objects
            .filter(membre__tontine__in=self._tontines_autorisees())
            .select_related('membre__utilisateur', 'membre__tontine')
            .prefetch_related('paiements')
            # Le cumul encaissé est calculé en une agrégation globale plutôt
            # qu'en un SUM par ligne sérialisée.
            .annotate(montant_regle_annote=Coalesce(
                Sum('paiements__montant', filter=Q(paiements__statut='succes')),
                Decimal('0.00'),
            ))
            .order_by('-id')
        )
        membre_id = parametre_entier(self.request, 'membre')
        statut = self.request.query_params.get('statut')
        if membre_id is not None:
            queryset = queryset.filter(membre_id=membre_id)
        if statut:
            queryset = queryset.filter(statut=statut)
        return queryset

    def perform_create(self, serializer):
        self._verifier_createur(serializer.validated_data['membre'])
        serializer.save()

    def perform_update(self, serializer):
        self._verifier_createur(
            serializer.validated_data.get('membre', serializer.instance.membre)
        )
        serializer.save()

    @action(detail=True, methods=['post'], url_path='enregistrer-paiement')
    def enregistrer_paiement(self, request, pk=None):
        """Enregistre un encaissement et clôture la cotisation si elle est soldée.

        Corrections apportées :
        - le statut du paiement n'est plus dicté par le client ;
        - la cotisation ne passe à « payée » que si le cumul encaissé atteint le
          montant dû (un versement de 1 F soldait une cotisation de 10 000 F) ;
        - la cotisation est verrouillée et l'opération rendue atomique pour
          éviter le double encaissement concurrent ;
        - une cotisation déjà soldée est refusée.
        """
        cotisation = self.get_object()
        self._verifier_createur(cotisation.membre)

        entree = EnregistrementPaiementSerializer(data=request.data)
        entree.is_valid(raise_exception=True)
        donnees = entree.validated_data

        with transaction.atomic():
            cotisation = (
                Cotisation.objects.select_for_update()
                .select_related('membre__tontine')
                .get(pk=cotisation.pk)
            )
            if cotisation.statut == 'payee':
                return Response(
                    {"detail": "Cette cotisation est déjà soldée."},
                    status=status.HTTP_409_CONFLICT,
                )

            reste_du = cotisation.montant - cotisation.total_regle
            if donnees['montant'] > reste_du:
                return Response(
                    {
                        "detail": "Le montant dépasse le solde restant dû.",
                        "solde_restant": str(reste_du),
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            paiement = Paiement.objects.create(
                cotisation=cotisation,
                montant=donnees['montant'],
                fournisseur_paiement=donnees.get('fournisseur_paiement') or None,
                reference_transaction=(
                    donnees.get('reference_transaction')
                    or f"PAY-{uuid.uuid4().hex[:12].upper()}"
                ),
                statut='succes',
            )

            if cotisation.total_regle >= cotisation.montant:
                cotisation.statut = 'payee'
                cotisation.save(update_fields=['statut'])

        journaliser(
            action='encaissement_cotisation', table_concernee='paiements',
            utilisateur=request.user, request=request,
            nouvelle_valeur=(
                f"paiement={paiement.id} cotisation={cotisation.id} "
                f"montant={paiement.montant} statut_cotisation={cotisation.statut}"
            ),
        )
        return Response(PaiementSerializer(paiement).data, status=status.HTTP_201_CREATED)


class PaiementViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/paiements/ -> historique restreint aux tontines de l'utilisateur."""
    queryset = Paiement.objects.all()
    serializer_class = PaiementSerializer
    permission_classes = [
        permissions.IsAuthenticated, EstCompteActif, LectureMembreEcritureCreateur
    ]

    def get_queryset(self):
        return (
            Paiement.objects
            .filter(cotisation__membre__tontine__in=tontines_visibles(self.request.user))
            .select_related('cotisation__membre__utilisateur')
            .order_by('-date_paiement')
        )


class PenaliteViewSet(BaseFinanceViewSet):
    """/api/penalites/ -> CRUD réservé au créateur de la tontine (filtre ?membre=)."""
    queryset = Penalite.objects.all()
    serializer_class = PenaliteSerializer

    def get_queryset(self):
        queryset = (
            Penalite.objects
            .filter(membre__tontine__in=self._tontines_autorisees())
            .select_related('membre__utilisateur', 'membre__tontine')
            .order_by('-id')
        )
        membre_id = parametre_entier(self.request, 'membre')
        if membre_id is not None:
            queryset = queryset.filter(membre_id=membre_id)
        return queryset

    def perform_create(self, serializer):
        self._verifier_createur(serializer.validated_data['membre'])
        penalite = serializer.save()
        journaliser(
            action='creation_penalite', table_concernee='penalites',
            utilisateur=self.request.user, request=self.request,
            nouvelle_valeur=f"penalite={penalite.id} montant={penalite.montant}",
        )

    def perform_update(self, serializer):
        self._verifier_createur(
            serializer.validated_data.get('membre', serializer.instance.membre)
        )
        serializer.save()
