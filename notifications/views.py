from rest_framework import serializers, viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'utilisateur', 'titre', 'message', 'type', 'lu', 'date_creation']
        read_only_fields = ['date_creation']


class NotificationViewSet(viewsets.ModelViewSet):
    """
    /api/notifications/                    -> liste des notifications DE L'UTILISATEUR CONNECTÉ uniquement
    /api/notifications/{id}/marquer-lu/    -> [POST] marquer une notif comme lue
    /api/notifications/tout-marquer-lu/    -> [POST] marquer toutes les notifs comme lues
    """
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Chaque utilisateur ne voit QUE ses propres notifications
        return Notification.objects.filter(utilisateur=self.request.user)

    @action(detail=True, methods=['post'], url_path='marquer-lu')
    def marquer_lu(self, request, pk=None):
        notification = self.get_object()
        notification.lu = True
        notification.save()
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=['post'], url_path='tout-marquer-lu')
    def tout_marquer_lu(self, request):
        self.get_queryset().update(lu=True)
        return Response({"detail": "Toutes les notifications ont été marquées comme lues."}, status=status.HTTP_200_OK)
