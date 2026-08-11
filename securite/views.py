import random
from django.utils import timezone
from datetime import timedelta
from rest_framework import viewsets, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from .models import LogAudit, Session, ReinitialisationMotdepasse, ParametreSysteme
from .serializers import (
    LogAuditSerializer, SessionSerializer, ParametreSystemeSerializer,
    DemandeResetSerializer, ConfirmationResetSerializer
)

Utilisateur = get_user_model()


class DemandeResetMotDePasseView(APIView):
    """
    POST /api/securite/mot-de-passe/demande/  {"telephone": "0700000000"}
    Génère un code à 6 chiffres valable 15 minutes.
    NOTE: l'envoi réel du SMS n'est pas géré ici (à brancher sur un fournisseur SMS plus tard).
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = DemandeResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        telephone = serializer.validated_data['telephone']

        try:
            utilisateur = Utilisateur.objects.get(telephone=telephone)
        except Utilisateur.DoesNotExist:
            # On ne révèle pas si le numéro existe ou non, pour la sécurité
            return Response({"detail": "Si ce numéro existe, un code a été envoyé."}, status=status.HTTP_200_OK)

        code = str(random.randint(100000, 999999))
        ReinitialisationMotdepasse.objects.create(
            utilisateur=utilisateur,
            code=code,
            expiration=timezone.now() + timedelta(minutes=15),
        )
        # TODO: brancher l'envoi SMS réel (Orange/MTN/Wave API ou Twilio)
        return Response({"detail": "Si ce numéro existe, un code a été envoyé."}, status=status.HTTP_200_OK)


class ConfirmationResetMotDePasseView(APIView):
    """POST /api/securite/mot-de-passe/confirmer/  {"telephone", "code", "nouveau_mot_de_passe"}"""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = ConfirmationResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        try:
            utilisateur = Utilisateur.objects.get(telephone=data['telephone'])
            reset = ReinitialisationMotdepasse.objects.filter(
                utilisateur=utilisateur, code=data['code'], utilise=False
            ).latest('id')
        except (Utilisateur.DoesNotExist, ReinitialisationMotdepasse.DoesNotExist):
            return Response({"detail": "Code invalide."}, status=status.HTTP_400_BAD_REQUEST)

        if reset.expiration < timezone.now():
            return Response({"detail": "Code expiré."}, status=status.HTTP_400_BAD_REQUEST)

        utilisateur.set_password(data['nouveau_mot_de_passe'])
        utilisateur.save()
        reset.utilise = True
        reset.save()

        return Response({"detail": "Mot de passe réinitialisé avec succès."}, status=status.HTTP_200_OK)


class SessionViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/securite/sessions/ -> sessions actives DE L'UTILISATEUR CONNECTÉ"""
    serializer_class = SessionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Session.objects.filter(utilisateur=self.request.user)


class LogAuditViewSet(viewsets.ReadOnlyModelViewSet):
    """/api/securite/logs/ -> consultation des logs (réservé admin en pratique)"""
    queryset = LogAudit.objects.all()
    serializer_class = LogAuditSerializer
    permission_classes = [permissions.IsAdminUser]


class ParametreSystemeViewSet(viewsets.ModelViewSet):
    """/api/securite/parametres/ -> réservé admin (ex: devise par défaut, taux pénalité...)"""
    queryset = ParametreSysteme.objects.all()
    serializer_class = ParametreSystemeSerializer
    permission_classes = [permissions.IsAdminUser]
