from rest_framework import permissions, viewsets

from .models import Pays
from .serializers import PaysSerializer


class PaysViewSet(viewsets.ReadOnlyModelViewSet):
    """
    /api/pays/                        -> référentiel public (menus déroulants)
    /api/pays/?zone_mobile_money=true -> pays éligibles au mobile money
    """

    queryset = Pays.objects.all()
    serializer_class = PaysSerializer
    permission_classes = [permissions.AllowAny]
    # Référentiel figé et public : la pagination par défaut serait un frein
    # inutile pour un formulaire d'inscription.
    pagination_class = None

    def get_queryset(self):
        queryset = super().get_queryset()
        zone = self.request.query_params.get('zone_mobile_money')
        if zone is not None:
            valeur = zone.strip().lower()
            if valeur in ('true', '1', 'oui'):
                queryset = queryset.filter(zone_mobile_money=True)
            elif valeur in ('false', '0', 'non'):
                queryset = queryset.filter(zone_mobile_money=False)
            # Toute autre valeur est ignorée plutôt que traitée comme « false »,
            # ce qui masquait silencieusement les pays sur une faute de frappe.
        return queryset
