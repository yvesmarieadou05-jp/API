from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from .views import InscriptionView, ProfilView, ChangementMotDePasseView, RoleViewSet, UtilisateurViewSet
from .auth_views import ConnexionView

router = DefaultRouter()
router.register(r'roles', RoleViewSet, basename='role')
router.register(r'utilisateurs', UtilisateurViewSet, basename='utilisateur')

urlpatterns = [
    path('inscription/', InscriptionView.as_view(), name='inscription'),
    path('connexion/', ConnexionView.as_view(), name='connexion'),
    path('connexion/rafraichir/', TokenRefreshView.as_view(), name='connexion-rafraichir'),
    path('profil/', ProfilView.as_view(), name='profil'),
    path('changer-mot-de-passe/', ChangementMotDePasseView.as_view(), name='changer-mot-de-passe'),
    path('', include(router.urls)),
]
