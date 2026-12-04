"""Non-régression des failles corrigées lors de l'audit de décembre 2026."""
import hashlib
import hmac
import json
import time
from datetime import date
from decimal import Decimal
from unittest import mock

from django.test import RequestFactory, SimpleTestCase, override_settings
from rest_framework.settings import api_settings
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework_simplejwt.tokens import RefreshToken

from core.audit import adresse_ip_client
from core.checks import verifier_backend_sms
from finance.models import Cotisation, Paiement
from paiements.webhook.wave import WaveCallbackView
from securite.models import Session
from tontines.models import MembreTontine, Tontine

from .base import MDP, SCOPES, BaseAPITestCase

CONNEXION = '/api/comptes/connexion/'
RAFRAICHIR = '/api/comptes/connexion/rafraichir/'
CHANGER_MDP = '/api/comptes/changer-mot-de-passe/'


class ContournementThrottlingTests(BaseAPITestCase):
    """X-Forwarded-For et format du numéro ne doivent plus contourner les limites."""

    taux_throttling = dict({s: '1000/hour' for s in SCOPES}, connexion='3/hour', telephone_cible='3/hour')

    def setUp(self):
        super().setUp()
        self.creer_utilisateur('0700000002', prenom='Bob')

    def test_x_forwarded_for_falsifie_ne_contourne_pas_la_limite_ip(self):
        statuts = [
            APIClient().post(
                CONNEXION, {'telephone': f'07000000{i:02d}', 'password': 'faux'},
                format='json', HTTP_X_FORWARDED_FOR=f'10.0.0.{i}',
            ).status_code
            for i in range(10, 15)
        ]
        self.assertIn(429, statuts)

    def test_varier_le_format_du_numero_ne_contourne_pas_la_limite(self):
        formats = ['0700000002', '07 00 00 00 02', '07.00.00.00.02', '07-00-00-00-02']
        # Une IP différente par essai (proxy de confiance) : seule la limite par
        # numéro peut bloquer.
        with mock.patch.object(api_settings, 'NUM_PROXIES', 1):
            statuts = [
                APIClient().post(
                    CONNEXION, {'telephone': f, 'password': 'faux'},
                    format='json', HTTP_X_FORWARDED_FOR=f'10.0.0.{i}',
                ).status_code
                for i, f in enumerate(formats)
            ]
        self.assertEqual(statuts[-1], 429)

    def test_corps_json_liste_ne_provoque_pas_d_erreur_500(self):
        reponse = APIClient().post('/api/securite/mot-de-passe/demande/', [1, 2], format='json')
        self.assertEqual(reponse.status_code, 400)


class AdresseIpTests(SimpleTestCase):
    def requete(self, xff):
        return RequestFactory().get('/', HTTP_X_FORWARDED_FOR=xff, REMOTE_ADDR='192.0.2.1')

    def test_sans_proxy_l_en_tete_est_ignore(self):
        self.assertEqual(adresse_ip_client(self.requete('6.6.6.6')), '192.0.2.1')

    def test_derriere_un_proxy_on_prend_l_entree_du_proxy(self):
        # « 6.6.6.6 » est écrit par le client, « 203.0.113.9 » par le proxy.
        with mock.patch.object(api_settings, 'NUM_PROXIES', 1):
            self.assertEqual(adresse_ip_client(self.requete('6.6.6.6, 203.0.113.9')), '203.0.113.9')


class ChangementMotDePasseRevocationTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')

    def changer(self):
        return self.authentifier(self.alice).post(CHANGER_MDP, {
            'ancien_mot_de_passe': MDP, 'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')

    def test_revoque_le_refresh_de_connexion_et_la_session(self):
        refresh = APIClient().post(
            CONNEXION, {'telephone': '0700000001', 'password': MDP}, format='json'
        ).json()['refresh']
        self.assertTrue(Session.objects.filter(utilisateur=self.alice).exists())

        self.assertEqual(self.changer().status_code, 200)

        self.assertEqual(APIClient().post(RAFRAICHIR, {'refresh': refresh}, format='json').status_code, 401)
        self.assertFalse(Session.objects.filter(utilisateur=self.alice).exists())

    def test_revoque_aussi_un_refresh_emis_hors_connexion(self):
        refresh = str(RefreshToken.for_user(self.alice))
        self.changer()
        self.assertEqual(APIClient().post(RAFRAICHIR, {'refresh': refresh}, format='json').status_code, 401)


class EnvoiSmsResetTests(BaseAPITestCase):
    def test_le_code_est_envoye_par_sms(self):
        self.creer_utilisateur('0700000002', prenom='Bob')
        with mock.patch('securite.views.envoyer_sms') as envoyer:
            self.client.post('/api/securite/mot-de-passe/demande/', {'telephone': '0700000002'}, format='json')
        envoyer.assert_called_once()
        self.assertEqual(envoyer.call_args.args[0], '0700000002')

    def test_numero_inconnu_aucun_sms(self):
        with mock.patch('securite.views.envoyer_sms') as envoyer:
            self.client.post('/api/securite/mot-de-passe/demande/', {'telephone': '0799999999'}, format='json')
        envoyer.assert_not_called()


class ControleDeploiementSmsTests(SimpleTestCase):
    @override_settings(DEBUG=False, SMS_BACKEND='console')
    def test_console_hors_debug_signale(self):
        self.assertEqual([w.id for w in verifier_backend_sms(None)], ['folopay.W003'])

    @override_settings(DEBUG=False, SMS_BACKEND='twilio')
    def test_twilio_accepte(self):
        self.assertEqual(verifier_backend_sms(None), [])


class FinanceRobustesseTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')
        self.client_alice = self.authentifier(self.alice)
        tontine = Tontine.objects.create(
            nom='T', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )
        membre = MembreTontine.objects.create(utilisateur=self.bob, tontine=tontine)
        self.cotisation = Cotisation.objects.create(
            membre=membre, montant=Decimal('10000.00'), date_echeance=date(2026, 2, 1),
        )
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('4000.00'),
            reference_transaction='PAY-TEST', statut='succes',
        )

    def test_filtres_non_numeriques_refuses_en_400(self):
        for url in ('/api/cotisations/?membre=abc', '/api/penalites/?membre=1x',
                    '/api/membres-tontines/?tontine=abc', '/api/membres-tontines/?utilisateur=abc',
                    '/api/tours/?tontine=abc'):
            with self.subTest(url=url):
                self.assertEqual(self.client_alice.get(url).status_code, 400)

    def test_suppression_d_une_cotisation_reglee_refusee_en_409(self):
        reponse = self.client_alice.delete(f'/api/cotisations/{self.cotisation.id}/')
        self.assertEqual(reponse.status_code, 409)
        self.assertTrue(Cotisation.objects.filter(pk=self.cotisation.pk).exists())

    def test_montant_inferieur_a_l_encaisse_refuse(self):
        url = f'/api/cotisations/{self.cotisation.id}/'
        self.assertEqual(self.client_alice.patch(url, {'montant': '3000.00'}, format='json').status_code, 400)
        self.assertEqual(self.client_alice.patch(url, {'montant': '4000.00'}, format='json').status_code, 200)


@override_settings(WAVE_WEBHOOK_SECRET='secret-de-test')
class WebhookWaveRobustesseTests(SimpleTestCase):
    def test_corps_signe_mais_non_objet_refuse_en_400(self):
        corps = json.dumps([1, 2]).encode()
        horodatage = str(int(time.time()))
        signature = hmac.new(b'secret-de-test', horodatage.encode() + corps, hashlib.sha256).hexdigest()
        requete = APIRequestFactory().post(
            '/api/callback/wave/', corps, content_type='application/json',
            HTTP_WAVE_SIGNATURE=f't={horodatage},v1={signature}',
        )
        self.assertEqual(WaveCallbackView.as_view()(requete).status_code, 400)
