"""Socle commun des tests d'API FoloPay."""
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase
from rest_framework.throttling import SimpleRateThrottle

Utilisateur = get_user_model()

MDP = 'Tontine!Abidjan2026'

SCOPES = ('anon', 'user', 'connexion', 'inscription', 'reset_mot_de_passe', 'telephone_cible')

# Sans neutralisation, les tests fonctionnels se heurteraient aux quotas de
# production et deviendraient instables. Note : `override_settings` est
# inopérant ici — DRF fige `SimpleRateThrottle.THROTTLE_RATES` au moment de
# l'import — d'où le patch direct de l'attribut de classe.
TAUX_DESACTIVES = {scope: None for scope in SCOPES}


class BaseAPITestCase(APITestCase):
    """Fabrique d'utilisateurs, helper JWT et maîtrise du throttling."""

    #: Surchargé par les tests qui ciblent explicitement la limitation de débit.
    taux_throttling = TAUX_DESACTIVES

    def setUp(self):
        super().setUp()
        cache.clear()
        patch = mock.patch.object(SimpleRateThrottle, 'THROTTLE_RATES', self.taux_throttling)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(cache.clear)

    @staticmethod
    def creer_utilisateur(telephone, prenom='Test', nom='Utilisateur', **extra):
        return Utilisateur.objects.create_user(
            telephone=telephone, nom=nom, prenom=prenom, password=MDP, **extra
        )

    def authentifier(self, utilisateur):
        """Renvoie un client authentifié en Bearer JWT pour cet utilisateur."""
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        client = APIClient()
        acces = RefreshToken.for_user(utilisateur).access_token
        client.credentials(HTTP_AUTHORIZATION=f'Bearer {acces}')
        return client

    @staticmethod
    def resultats(reponse):
        """Extrait la liste, que la réponse soit paginée ou non."""
        donnees = reponse.json()
        return donnees['results'] if isinstance(donnees, dict) and 'results' in donnees else donnees
