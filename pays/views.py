from rest_framework import serializers, viewsets, permissions
from .models import Pays


class PaysSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pays
        fields = ['id', 'nom', 'code_iso', 'indicatif_telephone', 'langue_principale', 'devise', 'zone_mobile_money']


class PaysViewSet(viewsets.ReadOnlyModelViewSet):
    """
    /api/pays/                       -> liste tous les pays (public, pour les menus déroulants à l'inscription)
    /api/pays/?zone_mobile_money=true -> filtre les pays éligibles au mobile money
    """
    queryset = Pays.objects.all()
    serializer_class = PaysSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = super().get_queryset()
        zone = self.request.query_params.get('zone_mobile_money')
        if zone is not None:
            queryset = queryset.filter(zone_mobile_money=(zone.lower() == 'true'))
        return queryset
