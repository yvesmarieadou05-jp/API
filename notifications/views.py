from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.permissions import EstCompteActif, EstProprietaire

from .models import Notification
from .serializers import NotificationSerializer


class NotificationViewSet(viewsets.ModelViewSet):
    """
    /api/notifications/                 -> notifications DE L'UTILISATEUR CONNECTÉ
    /api/notifications/{id}/marquer-lu/ -> [POST] marquer une notification comme lue
    /api/notifications/tout-marquer-lu/ -> [POST] tout marquer comme lu
    """
    queryset = Notification.objects.all()
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated, EstCompteActif, EstProprietaire]

    def get_queryset(self):
        return (
            Notification.objects
            .filter(utilisateur=self.request.user)
            .order_by('-date_creation')
        )

    def perform_create(self, serializer):
        # Le destinataire est toujours l'appelant : impossible d'écrire dans la
        # boîte d'un tiers.
        serializer.save(utilisateur=self.request.user)

    @action(detail=True, methods=['post'], url_path='marquer-lu')
    def marquer_lu(self, request, pk=None):
        notification = self.get_object()
        if not notification.lu:
            notification.lu = True
            notification.save(update_fields=['lu'])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=['post'], url_path='tout-marquer-lu')
    def tout_marquer_lu(self, request):
        nombre = self.get_queryset().filter(lu=False).update(lu=True)
        return Response(
            {"detail": f"{nombre} notification(s) marquée(s) comme lue(s)."},
            status=status.HTTP_200_OK,
        )
