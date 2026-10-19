"""La documentation OpenAPI se génère et décrit les routes de paiement."""
from unittest import skipUnless

from django.conf import settings
from rest_framework.test import APIClient

from .base import BaseAPITestCase


@skipUnless(settings.API_DOCS_ACTIVEES, "Documentation OpenAPI désactivée (hors DEBUG)")
class DocumentationTests(BaseAPITestCase):
    def schema(self):
        reponse = APIClient().get('/api/schema/?format=json')
        self.assertEqual(reponse.status_code, 200)
        return reponse.json()

    def test_schema_decrit_les_routes_de_paiement(self):
        chemins = self.schema()['paths']
        self.assertIn('/api/transactions/', chemins)
        self.assertIn('post', chemins['/api/transactions/'])

    def test_routes_publiques_documentees(self):
        """Les vues sans sérialiseur (réinitialisation, déconnexion...) ne sont pas ignorées."""
        chemins = self.schema()['paths']
        for chemin in (
            '/api/securite/mot-de-passe/demande/', '/api/securite/mot-de-passe/confirmer/',
            '/api/comptes/deconnexion/', '/api/comptes/changer-mot-de-passe/',
            '/api/paiement/succes/', '/api/paiement/annule/',
        ):
            self.assertIn(chemin, chemins)

    def test_callback_fournisseur_masque(self):
        self.assertNotIn('/api/callback/paydunya/', self.schema()['paths'])

    def test_authentification_jwt_declaree(self):
        self.assertIn('jwtAuth', self.schema()['components']['securitySchemes'])

    def test_page_swagger_servie(self):
        self.assertEqual(APIClient().get('/api/docs/').status_code, 200)
