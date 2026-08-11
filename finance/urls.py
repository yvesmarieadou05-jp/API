from rest_framework.routers import DefaultRouter
from .views import CotisationViewSet, PaiementViewSet, PenaliteViewSet

router = DefaultRouter()
router.register(r'cotisations', CotisationViewSet, basename='cotisation')
router.register(r'paiements', PaiementViewSet, basename='paiement')
router.register(r'penalites', PenaliteViewSet, basename='penalite')

urlpatterns = router.urls
