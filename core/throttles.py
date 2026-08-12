"""Limitation de débit sur les points d'entrée sensibles.

Le smoke test initial a montré 30 tentatives de connexion et 50 essais de code de
réinitialisation acceptés sans le moindre ralentissement : le code à 6 chiffres
était donc énumérable en quelques minutes.
"""
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle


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
        telephone = (request.data or {}).get('telephone')
        if not telephone:
            return None
        return self.cache_format % {'scope': self.scope, 'ident': telephone}
