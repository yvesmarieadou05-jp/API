"""Client PayDunya : réponses de confirmation (aucun appel réseau)."""
from unittest import mock

from django.test import SimpleTestCase, override_settings

from paiements.providers import paydunya
from paiements.providers.base import ProviderErreur


def reponse(statut_http=200, corps=None):
    r = mock.Mock()
    r.status_code = statut_http
    r.json.return_value = corps
    return r


@override_settings(PAYDUNYA_MASTER_KEY='m', PAYDUNYA_PRIVATE_KEY='p',
                   PAYDUNYA_TOKEN='t', PAYDUNYA_PUBLIC_KEY='')
class ConfirmerTests(SimpleTestCase):
    def appeler(self, r):
        with mock.patch('paiements.providers.paydunya.requests.get', return_value=r):
            return paydunya.confirmer('tok-1')

    def test_reponse_valide(self):
        corps = {'response_code': '00', 'status': 'completed'}
        self.assertEqual(self.appeler(reponse(200, corps)), corps)

    def test_code_de_reponse_autre_que_00_refuse(self):
        with self.assertRaises(ProviderErreur):
            self.appeler(reponse(200, {'response_code': '99', 'status': 'completed'}))

    def test_code_de_reponse_absent_refuse(self):
        with self.assertRaises(ProviderErreur):
            self.appeler(reponse(200, {'status': 'completed'}))

    def test_corps_qui_n_est_pas_un_objet_refuse(self):
        with self.assertRaises(ProviderErreur):
            self.appeler(reponse(200, ['completed']))

    def test_http_en_erreur_refuse(self):
        with self.assertRaises(ProviderErreur):
            self.appeler(reponse(500, {'response_code': '00'}))

    def test_cle_publique_envoyee_seulement_si_configuree(self):
        self.assertNotIn('PAYDUNYA-PUBLIC-KEY', paydunya._entetes())
        with override_settings(PAYDUNYA_PUBLIC_KEY='pub'):
            self.assertEqual(paydunya._entetes()['PAYDUNYA-PUBLIC-KEY'], 'pub')
