"""Limitation de débit sur les points d'entrée sensibles.

Le smoke test initial a montré 30 tentatives de connexion et 50 essais de code de
réinitialisation acceptés sans le moindre ralentissement : le code à 6 chiffres
était donc énumérable en quelques minutes.
"""
import contextlib

from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle

from .validators import normaliser_telephone


class ThrottleConnexion(AnonRateThrottle):
    scope = 'connexion'


class ThrottleInscription(AnonRateThrottle):
    scope = 'inscription'


class ThrottleResetMotDePasse(AnonRateThrottle):
    scope = 'reset_mot_de_passe'


class ThrottleTelephone(SimpleRateThrottle):
    """Limite par numéro de téléphone ciblé, en plus de la limite par IP.

    Un attaquant disposant d'un pool d'adresses IP contournerait une limite
    purement réseau ; la clé métier ferme cette porte.
    """

    scope = 'telephone_cible'

    def get_cache_key(self, request, view):
        donnees = request.data
        telephone = donnees.get('telephone') if isinstance(donnees, dict) else None
        if not telephone:
            return None
        # Normalisé comme à l'inscription : sinon « 07 00 00 00 01 » et
        # « 0700000001 » comptaient comme deux cibles et la limite tombait.
        with contextlib.suppress(DjangoValidationError):
            telephone = normaliser_telephone(telephone)
        return self.cache_format % {'scope': self.scope, 'ident': telephone}
