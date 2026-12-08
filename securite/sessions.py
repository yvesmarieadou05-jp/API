"""Suivi des sessions de connexion (audit R-05).

Une `Session` correspond à un refresh token émis à la connexion. Seule son empreinte
SHA-256 est stockée. Le modèle est tenu à jour à chaque étape de la vie du jeton :
connexion (création), rafraîchissement (rotation de l'empreinte), déconnexion et
réinitialisation de mot de passe (suppression).

Toutes les fonctions sont « au mieux » : un incident sur cette trace ne doit jamais
empêcher un utilisateur de se connecter ni de se déconnecter.
"""
import ipaddress
import logging

from django.conf import settings
from django.utils import timezone

from core.audit import adresse_ip_client

from .models import Session

logger = logging.getLogger('folopay.securite')


def _ip_valide(request):
    """L'en-tête X-Forwarded-For est fourni par le client : on le valide."""
    brut = adresse_ip_client(request)
    try:
        return str(ipaddress.ip_address(brut)) if brut else None
    except ValueError:
        return None


def _expiration():
    return timezone.now() + settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME']


def ouvrir_session(utilisateur, refresh, request):
    """Enregistre la session créée par une connexion réussie."""
    try:
        agent = (request.META.get('HTTP_USER_AGENT') or '')[:150] or None
        Session.objects.update_or_create(
            token_hash=Session.empreinte(str(refresh)),
            defaults={
                'utilisateur': utilisateur,
                'appareil': agent,
                'adresse_ip': _ip_valide(request),
                'date_expiration': _expiration(),
            },
        )
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Échec d'enregistrement de la session")


def renouveler_session(ancien_refresh, nouveau_refresh, request):
    """Suit la rotation du refresh token : même session, nouvelle empreinte.

    Une connexion antérieure au suivi n'a pas de ligne : elle est créée ici, ce qui
    garantit que toute session encore active apparaît dans la liste.
    """
    try:
        modifiees = Session.objects.filter(
            token_hash=Session.empreinte(str(ancien_refresh))
        ).update(
            token_hash=Session.empreinte(str(nouveau_refresh)),
            date_expiration=_expiration(),
        )
        if not modifiees:
            from django.contrib.auth import get_user_model
            from rest_framework_simplejwt.tokens import RefreshToken

            identifiant = RefreshToken(str(nouveau_refresh)).get(
                settings.SIMPLE_JWT.get('USER_ID_CLAIM', 'user_id')
            )
            utilisateur = get_user_model().objects.filter(pk=identifiant).first()
            if utilisateur:
                ouvrir_session(utilisateur, nouveau_refresh, request)
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Échec du suivi de la rotation de session")


def revoquer_toutes_les_sessions(utilisateur):
    """Blackliste tous les refresh tokens de l'utilisateur et efface ses sessions.

    À appeler après tout changement de mot de passe : sinon un attaquant déjà en
    possession d'un refresh token gardait l'accès jusqu'à 7 jours.
    """
    from rest_framework_simplejwt.token_blacklist.models import (
        BlacklistedToken, OutstandingToken,
    )

    for jeton in OutstandingToken.objects.filter(user=utilisateur):
        BlacklistedToken.objects.get_or_create(token=jeton)
    Session.objects.filter(utilisateur=utilisateur).delete()


def fermer_session(refresh, utilisateur):
    """Supprime la session liée à ce refresh token (déconnexion)."""
    try:
        Session.objects.filter(
            token_hash=Session.empreinte(str(refresh)), utilisateur=utilisateur
        ).delete()
    except Exception:  # pragma: no cover - défense en profondeur
        logger.exception("Échec de fermeture de la session")
