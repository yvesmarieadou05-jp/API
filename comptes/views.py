from rest_framework import generics, viewsets, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from django.contrib.auth import get_user_model
from .models import Role
from .serializers import (
    UtilisateurSerializer, InscriptionSerializer,
    ChangementMotDePasseSerializer, RoleSerializer
)

Utilisateur = get_user_model()


class InscriptionView(generics.CreateAPIView):
    """POST /api/comptes/inscription/  -> crée un nouveau compte (public)."""
    queryset = Utilisateur.objects.all()
    serializer_class = InscriptionSerializer
    permission_classes = [permissions.AllowAny]


class ProfilView(generics.RetrieveUpdateAPIView):
    """GET/PUT/PATCH /api/comptes/profil/ -> consulter ou modifier SON PROPRE profil."""
    serializer_class = UtilisateurSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ChangementMotDePasseView(APIView):
    """POST /api/comptes/changer-mot-de-passe/"""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ChangementMotDePasseSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data['nouveau_mot_de_passe'])
        request.user.save()
        return Response({"detail": "Mot de passe modifié avec succès."}, status=status.HTTP_200_OK)


class RoleViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/comptes/roles/ -> liste des rôles disponibles (admin, membre, etc.)."""
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [permissions.IsAuthenticated]


class UtilisateurViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/comptes/utilisateurs/ -> liste/consultation (admin uniquement en pratique)."""
    queryset = Utilisateur.objects.all()
    serializer_class = UtilisateurSerializer
    permission_classes = [permissions.IsAuthenticated]
