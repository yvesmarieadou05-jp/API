import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken

from core.audit import journaliser
from core.permissions import EstCompteActif
from core.throttles import ThrottleResetMotDePasse, ThrottleTelephone

from .models import LogAudit, ParametreSysteme, ReinitialisationMotdepasse, Session
from .serializers import (
    ConfirmationResetSerializer, DemandeResetSerializer, LogAuditSerializer,
    ParametreSystemeSerializer, SessionSerializer,
)

logger = logging.getLogger('folopay.securite')
Utilisateur = get_user_model()

DUREE_VALIDITE_CODE = timedelta(minutes=15)

# Réponse strictement identique que le numéro existe ou non : sans cela, l'API
# se transforme en oracle permettant d'énumérer les comptes de la plateforme.
REPONSE_NEUTRE = {"detail": "Si ce numéro existe, un code a été envoyé."}


def _revoquer_tous_les_jetons(utilisateur):
    """Invalide tous les refresh tokens de l'utilisateur.

    Après un changement de mot de passe consécutif à une compromission, les
    jetons déjà émis restaient valides jusqu'à 7 jours : l'attaquant conservait
    son accès malgré la réinitialisation.
    """
    for jeton in OutstandingToken.objects.filter(user=utilisateur):
        BlacklistedToken.objects.get_or_create(token=jeton)


class DemandeResetMotDePasseView(APIView):
    """
    POST /api/securite/mot-de-passe/demande/  {"telephone": "0700000000"}
    Génère un code à 6 chiffres valable 15 minutes.
    NOTE : l'envoi SMS reste à brancher sur un fournisseur (Orange/MTN/Wave, Twilio).
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ThrottleResetMotDePasse, ThrottleTelephone]

    @extend_schema(
        request=DemandeResetSerializer,
        responses={200: OpenApiResponse(description="Réponse identique que le numéro existe ou non.")},
    )
    def post(self, request):
        serializer = DemandeResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        telephone = serializer.validated_data['telephone']

        utilisateur = Utilisateur.objects.filter(telephone=telephone).first()
        if utilisateur is None:
            return Response(REPONSE_NEUTRE, status=status.HTTP_200_OK)

        with transaction.atomic():
            # Les demandes précédentes sont neutralisées : sans cela, chaque appel
            # ajoutait un code valide supplémentaire et élargissait mécaniquement
            # la surface de devinette.
            ReinitialisationMotdepasse.objects.filter(
                utilisateur=utilisateur, utilise=False
            ).update(utilise=True)

            code = ReinitialisationMotdepasse.generer_code()
            ReinitialisationMotdepasse.objects.create(
                utilisateur=utilisateur,
                code_hash=ReinitialisationMotdepasse.hacher(code),
                expiration=timezone.now() + DUREE_VALIDITE_CODE,
            )

        journaliser(
            action='demande_reset_mot_de_passe', table_concernee='reinitialisation_motdepasse',
            utilisateur=utilisateur, request=request,
        )
        # TODO: brancher l'envoi SMS réel. Le code n'est journalisé qu'en
        # développement — jamais en production, où les logs sont souvent
        # centralisés et lus par des tiers.
        if settings.DEBUG:
            logger.info("[DEV] Code de réinitialisation pour %s : %s", telephone, code)

        return Response(REPONSE_NEUTRE, status=status.HTTP_200_OK)


class ConfirmationResetMotDePasseView(APIView):
    """POST /api/securite/mot-de-passe/confirmer/ {"telephone", "code", "nouveau_mot_de_passe"}"""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ThrottleResetMotDePasse, ThrottleTelephone]

    ERREUR_GENERIQUE = {"detail": "Code invalide ou expiré."}

    @extend_schema(
        request=ConfirmationResetSerializer,
        responses={200: OpenApiResponse(description="Mot de passe réinitialisé, sessions fermées."),
                   400: OpenApiResponse(description="Code invalide ou expiré.")},
    )
    def post(self, request):
        serializer = ConfirmationResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        donnees = serializer.validated_data

        with transaction.atomic():
            utilisateur = Utilisateur.objects.filter(telephone=donnees['telephone']).first()
            if utilisateur is None:
                return Response(self.ERREUR_GENERIQUE, status=status.HTTP_400_BAD_REQUEST)

            reset = (
                ReinitialisationMotdepasse.objects.select_for_update()
                .filter(utilisateur=utilisateur, utilise=False)
                .order_by('-id').first()
            )
            if reset is None or not reset.est_exploitable:
                return Response(self.ERREUR_GENERIQUE, status=status.HTTP_400_BAD_REQUEST)

            if not reset.code_valide(donnees['code']):
                # Le compteur est incrémenté en base : la limite de 5 essais
                # résiste au changement d'adresse IP, contrairement au seul
                # throttling réseau.
                ReinitialisationMotdepasse.objects.filter(pk=reset.pk).update(
                    tentatives=F('tentatives') + 1
                )
                reset.refresh_from_db(fields=['tentatives'])
                if reset.tentatives >= ReinitialisationMotdepasse.MAX_TENTATIVES:
                    ReinitialisationMotdepasse.objects.filter(pk=reset.pk).update(utilise=True)
                    journaliser(
                        action='reset_bloque_trop_de_tentatives',
                        table_concernee='reinitialisation_motdepasse',
                        utilisateur=utilisateur, request=request,
                    )
                return Response(self.ERREUR_GENERIQUE, status=status.HTTP_400_BAD_REQUEST)

            utilisateur.set_password(donnees['nouveau_mot_de_passe'])
            utilisateur.save(update_fields=['password'])

            reset.utilise = True
            reset.save(update_fields=['utilise'])

            _revoquer_tous_les_jetons(utilisateur)
            Session.objects.filter(utilisateur=utilisateur).delete()

        journaliser(
            action='reset_mot_de_passe_reussi', table_concernee='utilisateurs',
            utilisateur=utilisateur, request=request,
        )
        return Response(
            {"detail": "Mot de passe réinitialisé avec succès. Reconnectez-vous."},
            status=status.HTTP_200_OK,
        )


class SessionViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/securite/sessions/ -> sessions actives DE L'UTILISATEUR CONNECTÉ."""
    queryset = Session.objects.all()
    serializer_class = SessionSerializer
    permission_classes = [permissions.IsAuthenticated, EstCompteActif]

    def get_queryset(self):
        return Session.objects.filter(utilisateur=self.request.user).order_by('-date_connexion')


class LogAuditViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/securite/logs/ -> consultation des logs (administrateurs)."""

    queryset = LogAudit.objects.select_related('utilisateur').order_by('-date_action')
    serializer_class = LogAuditSerializer
    permission_classes = [permissions.IsAdminUser]


class ParametreSystemeViewSet(viewsets.ModelViewSet):
    """/api/securite/parametres/ -> réservé aux administrateurs."""

    queryset = ParametreSysteme.objects.all()
    serializer_class = ParametreSystemeSerializer
    permission_classes = [permissions.IsAdminUser]

    def perform_create(self, serializer):
        parametre = serializer.save()
        journaliser(
            action='creation_parametre', table_concernee='parametres_systeme',
            utilisateur=self.request.user, request=self.request,
            nouvelle_valeur=f"{parametre.cle}={parametre.valeur}",
        )

    def perform_update(self, serializer):
        ancienne = f"{serializer.instance.cle}={serializer.instance.valeur}"
        parametre = serializer.save()
        journaliser(
            action='modification_parametre', table_concernee='parametres_systeme',
            utilisateur=self.request.user, request=self.request,
            ancienne_valeur=ancienne, nouvelle_valeur=f"{parametre.cle}={parametre.valeur}",
        )
