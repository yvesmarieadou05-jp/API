from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    TransactionViewSet,
    PaiementSuccesView,
    PaiementAnnuleView,
)
from .webhook.paydunya import PaydunyaCallbackView


router = DefaultRouter()

router.register(
    r'transactions',
    TransactionViewSet,
    basename='transaction'
)

urlpatterns = router.urls + [
    path(
        "callback/paydunya/",
        PaydunyaCallbackView.as_view(),
        name="paydunya-callback",
    ),
    path(
        "paiement/succes/",
        PaiementSuccesView.as_view(),
        name="paiement-succes",
    ),
    path(
        "paiement/annule/",
        PaiementAnnuleView.as_view(),
        name="paiement-annule",
    ),
]
