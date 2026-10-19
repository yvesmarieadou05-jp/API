from drf_spectacular.utils import extend_schema
from rest_framework.routers import DefaultRouter
from .views import TontineViewSet, MembreTontineViewSet, TourBeneficiaireViewSet

router = DefaultRouter()
router.register(r'tontines', TontineViewSet, basename='tontine')
router.register(r'membres-tontines', MembreTontineViewSet, basename='membre-tontine')
router.register(r'tours', TourBeneficiaireViewSet, basename='tour')

urlpatterns = router.urls
