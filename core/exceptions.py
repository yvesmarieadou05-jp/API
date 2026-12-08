"""Gestionnaire d'exceptions DRF du projet."""
from django.db.models import ProtectedError
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler


def gestionnaire_exceptions(exc, context):
    """Ajoute à DRF la traduction des suppressions bloquées par `on_delete=PROTECT`.

    Supprimer une cotisation (ou la tontine, le membre qui la porte) déjà réglée
    levait `ProtectedError` : HTTP 500 au lieu d'un refus explicite.
    """
    if isinstance(exc, ProtectedError):
        return Response(
            {"detail": "Suppression impossible : des paiements y sont rattachés."},
            status=status.HTTP_409_CONFLICT,
        )
    return exception_handler(exc, context)
