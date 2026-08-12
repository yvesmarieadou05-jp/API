from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .auth_views import ConnexionView, RafraichissementView
from .views import (
    ChangementMotDePasseView, DeconnexionView, InscriptionView,
    ProfilView, RoleViewSet, UtilisateurViewSet,
)

router = DefaultRouter()
router.register(r'roles', RoleViewSet, basename='role')
router.register(r'utilisateurs', UtilisateurViewSet, basename='utilisateur')

urlpatterns = [
    path('inscription/', InscriptionView.as_view(), name='inscription'),
    path('connexion/', ConnexionView.as_view(), name='connexion'),
    path('connexion/rafraichir/', RafraichissementView.as_view(), name='connexion-rafraichir'),
    path('deconnexion/', DeconnexionView.as_view(), name='deconnexion'),
    path('profil/', ProfilView.as_view(), name='profil'),
    path('changer-mot-de-passe/', ChangementMotDePasseView.as_view(), name='changer-mot-de-passe'),
    path('', include(router.urls)),
]
