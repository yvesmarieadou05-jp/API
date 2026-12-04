from django.contrib.auth import get_user_model
from django.db import transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from core.audit import journaliser
from core.permissions import EstCompteActif
from core.throttles import ThrottleInscription
from securite.sessions import fermer_session, revoquer_toutes_les_sessions

from .models import Role
from .serializers import (
    ChangementMotDePasseSerializer, DeconnexionSerializer, InscriptionSerializer,
    ProfilSerializer, RoleSerializer, UtilisateurSerializer,
)

Utilisateur = get_user_model()


class InscriptionView(generics.CreateAPIView):
    """POST /api/comptes/inscription/ -> crée un nouveau compte (public)."""

    queryset = Utilisateur.objects.all()
    serializer_class = InscriptionSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ThrottleInscription]

    def perform_create(self, serializer):
        utilisateur = serializer.save()
        journaliser(
            action='inscription',
            table_concernee='utilisateurs',
            utilisateur=utilisateur,
            request=self.request,
            nouvelle_valeur=f"id={utilisateur.id}",
        )


class ProfilView(generics.RetrieveUpdateAPIView):
    """GET/PUT/PATCH /api/comptes/profil/ -> son propre profil uniquement."""

    serializer_class = ProfilSerializer
    permission_classes = [permissions.IsAuthenticated, EstCompteActif]

    def get_object(self):
        return (
            Utilisateur.objects
            .prefetch_related('utilisateur_roles__role')
            .get(pk=self.request.user.pk)
        )


class ChangementMotDePasseView(APIView):
    """POST /api/comptes/changer-mot-de-passe/"""

    permission_classes = [permissions.IsAuthenticated, EstCompteActif]

    @extend_schema(
        request=ChangementMotDePasseSerializer,
        responses={200: OpenApiResponse(description="Mot de passe modifié ; reconnexion requise."),
                   400: OpenApiResponse(description="Mot de passe actuel erroné ou nouveau mot de passe refusé.")},
    )
    @transaction.atomic
    def post(self, request):
        serializer = ChangementMotDePasseSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)

        utilisateur = request.user
        utilisateur.set_password(serializer.validated_data['nouveau_mot_de_passe'])
        utilisateur.save(update_fields=['password'])
        # « Reconnectez-vous » doit être vrai : les jetons déjà émis (peut-être
        # volés, motif fréquent du changement) sont révoqués.
        revoquer_toutes_les_sessions(utilisateur)

        journaliser(
            action='changement_mot_de_passe',
            table_concernee='utilisateurs',
            utilisateur=utilisateur,
            request=request,
        )
        return Response(
            {"detail": "Mot de passe modifié avec succès. Reconnectez-vous."},
            status=status.HTTP_200_OK,
        )


class DeconnexionView(APIView):
    """POST /api/comptes/deconnexion/ -> révoque le refresh token fourni.

    Sans cet endpoint, un refresh token volé restait exploitable pendant 7 jours
    sans aucun moyen de le neutraliser.
    """

    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        request=DeconnexionSerializer,
        responses={205: OpenApiResponse(description="Session fermée, refresh token révoqué."),
                   400: OpenApiResponse(description="Token invalide ou déjà révoqué.")},
    )
    def post(self, request):
        serializer = DeconnexionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data['refresh']).blacklist()
            fermer_session(serializer.validated_data['refresh'], request.user)
        except TokenError:
            return Response(
                {"detail": "Token invalide ou déjà révoqué."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        journaliser(
            action='deconnexion',
            table_concernee='utilisateurs',
            utilisateur=request.user,
            request=request,
        )
        return Response(status=status.HTTP_205_RESET_CONTENT)


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/comptes/roles/ -> liste des rôles disponibles."""

    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [permissions.IsAuthenticated, EstCompteActif]


class UtilisateurViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/comptes/utilisateurs/ -> annuaire réservé aux administrateurs.

    Auparavant ouvert à tout porteur de JWT : n'importe quel membre pouvait
    aspirer nom, prénom, e-mail et téléphone de toute la base (fuite de données
    personnelles, OWASP API3 « Excessive Data Exposure »).
    """

    queryset = Utilisateur.objects.prefetch_related('utilisateur_roles__role').order_by('id')
    serializer_class = UtilisateurSerializer
    permission_classes = [permissions.IsAdminUser]
