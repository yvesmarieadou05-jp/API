from rest_framework.routers import DefaultRouter
from .views import PaysViewSet

router = DefaultRouter()
router.register(r'pays', PaysViewSet, basename='pays')

urlpatterns = router.urls
