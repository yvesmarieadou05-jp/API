"""Tests du suivi des sessions (R-05), du cache partagé (R-04) et de la purge."""
from datetime import timedelta
from io import StringIO

from django.core.checks import Warning
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from core.checks import verifier_cache_partage
from securite.models import Session

from .base import MDP, BaseAPITestCase

CONNEXION = '/api/comptes/connexion/'
RAFRAICHIR = '/api/comptes/connexion/rafraichir/'
DECONNEXION = '/api/comptes/deconnexion/'
SESSIONS = '/api/securite/sessions/'


class SessionTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')

    def se_connecter(self, telephone='0700000001', **entetes):
        return APIClient().post(
            CONNEXION, {'telephone': telephone, 'password': MDP}, format='json', **entetes
        )

    def test_la_connexion_cree_une_session(self):
        reponse = self.se_connecter(HTTP_USER_AGENT='FoloPay-Android/1.0')
        self.assertEqual(reponse.status_code, 200)

        session = Session.objects.get()
        self.assertEqual(session.utilisateur, self.alice)
        self.assertEqual(session.appareil, 'FoloPay-Android/1.0')
        self.assertEqual(session.adresse_ip, '127.0.0.1')
        self.assertEqual(session.token_hash, Session.empreinte(reponse.json()['refresh']))
        # Jamais le jeton en clair, seulement son empreinte SHA-256.
        self.assertNotEqual(session.token_hash, reponse.json()['refresh'])
        self.assertEqual(len(session.token_hash), 64)
        duree = session.date_expiration - timezone.now()
        self.assertAlmostEqual(duree.total_seconds(), 7 * 86400, delta=120)

    def test_connexion_echouee_ne_cree_pas_de_session(self):
        reponse = APIClient().post(
            CONNEXION, {'telephone': '0700000001', 'password': 'faux'}, format='json'
        )
        self.assertEqual(reponse.status_code, 401)
        self.assertFalse(Session.objects.exists())

    def test_ip_falsifiee_n_est_pas_enregistree(self):
        """Sans proxy de confiance, X-Forwarded-For (écrit par le client) est ignoré."""
        self.se_connecter(HTTP_X_FORWARDED_FOR='pas-une-ip, 1.2.3.4')
        self.assertEqual(Session.objects.get().adresse_ip, '127.0.0.1')

    def test_ip_invalide_transmise_par_le_proxy_n_est_pas_enregistree(self):
        from unittest import mock

        from rest_framework.settings import api_settings

        with mock.patch.object(api_settings, 'NUM_PROXIES', 1):
            self.se_connecter(HTTP_X_FORWARDED_FOR='1.2.3.4, pas-une-ip')
        self.assertIsNone(Session.objects.get().adresse_ip)

    def test_agent_utilisateur_tronque(self):
        self.se_connecter(HTTP_USER_AGENT='A' * 500)
        self.assertEqual(len(Session.objects.get().appareil), 150)

    def test_le_rafraichissement_suit_la_rotation(self):
        refresh = self.se_connecter().json()['refresh']
        reponse = APIClient().post(RAFRAICHIR, {'refresh': refresh}, format='json')
        self.assertEqual(reponse.status_code, 200)

        nouveau = reponse.json()['refresh']
        self.assertNotEqual(nouveau, refresh)
        self.assertEqual(Session.objects.count(), 1)  # même session, pas un doublon
        self.assertEqual(Session.objects.get().token_hash, Session.empreinte(nouveau))

    def test_connexion_anterieure_au_suivi_apparait_apres_rafraichissement(self):
        """Un jeton émis avant ce suivi n'a pas de ligne : elle est créée à la rotation."""
        ancien = str(RefreshToken.for_user(self.alice))
        reponse = APIClient().post(RAFRAICHIR, {'refresh': ancien}, format='json')
        self.assertEqual(reponse.status_code, 200)
        session = Session.objects.get()
        self.assertEqual(session.utilisateur, self.alice)
        self.assertEqual(session.token_hash, Session.empreinte(reponse.json()['refresh']))

    def test_rafraichissement_invalide_ne_cree_rien(self):
        reponse = APIClient().post(RAFRAICHIR, {'refresh': 'invalide'}, format='json')
        self.assertEqual(reponse.status_code, 401)
        self.assertFalse(Session.objects.exists())

    def test_la_deconnexion_supprime_la_session(self):
        donnees = self.se_connecter().json()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {donnees['access']}")
        reponse = client.post(DECONNEXION, {'refresh': donnees['refresh']}, format='json')
        self.assertEqual(reponse.status_code, 205)
        self.assertFalse(Session.objects.exists())

    def test_la_deconnexion_garde_les_autres_appareils(self):
        premier = self.se_connecter().json()
        self.se_connecter()  # second appareil
        self.assertEqual(Session.objects.count(), 2)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {premier['access']}")
        client.post(DECONNEXION, {'refresh': premier['refresh']}, format='json')
        self.assertEqual(Session.objects.count(), 1)

    def test_deconnexion_ne_ferme_pas_la_session_d_un_autre(self):
        """Bob présente le refresh d'Alice : la session d'Alice ne disparaît pas."""
        refresh_alice = self.se_connecter().json()['refresh']
        client_bob = self.authentifier(self.bob)
        client_bob.post(DECONNEXION, {'refresh': refresh_alice}, format='json')
        self.assertTrue(Session.objects.filter(utilisateur=self.alice).exists())

    def test_liste_des_sessions_sans_jeton(self):
        donnees = self.se_connecter(HTTP_USER_AGENT='Appareil-test').json()
        self.se_connecter(telephone='0700000002')  # session d'un autre utilisateur
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {donnees['access']}")

        reponse = client.get(SESSIONS)
        sessions = self.resultats(reponse)
        self.assertEqual(len(sessions), 1)  # seulement les siennes
        self.assertEqual(sessions[0]['appareil'], 'Appareil-test')
        corps = reponse.content.decode()
        self.assertNotIn(donnees['refresh'], corps)
        self.assertNotIn(Session.empreinte(donnees['refresh']), corps)


class PurgeSessionsTests(BaseAPITestCase):
    def test_purge_des_sessions_expirees(self):
        alice = self.creer_utilisateur('0700000001', prenom='Alice')
        maintenant = timezone.now()
        Session.objects.create(
            utilisateur=alice, token_hash='a' * 64, date_expiration=maintenant - timedelta(days=1)
        )
        active = Session.objects.create(
            utilisateur=alice, token_hash='b' * 64, date_expiration=maintenant + timedelta(days=1)
        )
        sortie = StringIO()
        call_command('purger_sessions', stdout=sortie)
        self.assertEqual(list(Session.objects.all()), [active])
        self.assertIn('1 session(s)', sortie.getvalue())


class CachePartageTests(SimpleTestCase):
    @override_settings(CACHES={'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
    def test_cache_local_signale_en_production(self):
        avertissements = verifier_cache_partage(None)
        self.assertEqual(len(avertissements), 1)
        self.assertIsInstance(avertissements[0], Warning)
        self.assertEqual(avertissements[0].id, 'folopay.W001')

    @override_settings(CACHES={'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': 'redis://127.0.0.1:6379/1'}})
    def test_cache_redis_accepte(self):
        self.assertEqual(verifier_cache_partage(None), [])
