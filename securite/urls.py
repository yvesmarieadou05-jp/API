from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DemandeResetMotDePasseView, ConfirmationResetMotDePasseView,
    SessionViewSet, LogAuditViewSet, ParametreSystemeViewSet
)

router = DefaultRouter()
router.register(r'sessions', SessionViewSet, basename='session')
router.register(r'logs', LogAuditViewSet, basename='log-audit')
router.register(r'parametres', ParametreSystemeViewSet, basename='parametre')

urlpatterns = [
    path('mot-de-passe/demande/', DemandeResetMotDePasseView.as_view(), name='reset-demande'),
    path('mot-de-passe/confirmer/', ConfirmationResetMotDePasseView.as_view(), name='reset-confirmer'),
    path('', include(router.urls)),
]
