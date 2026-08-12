"""Tests d'authentification et de gestion de compte."""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from .base import SCOPES, MDP, BaseAPITestCase

Utilisateur = get_user_model()


class InscriptionTests(BaseAPITestCase):
    url = '/api/comptes/inscription/'

    def test_inscription_valide(self):
        reponse = self.client.post(self.url, {
            'nom': 'Kone', 'prenom': 'Alice', 'email': 'alice@folopay.ci',
            'telephone': '0700000001', 'mot_de_passe': MDP,
        }, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertNotIn('mot_de_passe', reponse.json())
        utilisateur = Utilisateur.objects.get(telephone='0700000001')
        self.assertTrue(utilisateur.check_password(MDP))

    def test_mot_de_passe_faible_refuse(self):
        """Régression : « 123456 » était accepté par le seul min_length=6."""
        for faible in ('123456', 'password', 'motdepasse', '1234567890'):
            with self.subTest(mot_de_passe=faible):
                reponse = self.client.post(self.url, {
                    'nom': 'X', 'prenom': 'Y', 'telephone': '0700000002',
                    'mot_de_passe': faible,
                }, format='json')
                self.assertEqual(reponse.status_code, 400)
                self.assertIn('mot_de_passe', reponse.json())

    def test_telephone_international_accepte(self):
        """Régression : max_length=10 rejetait tout numéro au format E.164."""
        reponse = self.client.post(self.url, {
            'nom': 'Diallo', 'prenom': 'Awa', 'telephone': '+2250700000003',
            'mot_de_passe': MDP,
        }, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)

    def test_telephone_non_numerique_refuse(self):
        """Régression : « abcdefghij » créait un compte."""
        reponse = self.client.post(self.url, {
            'nom': 'X', 'prenom': 'Y', 'telephone': 'abcdefghij', 'mot_de_passe': MDP,
        }, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertIn('telephone', reponse.json())

    def test_telephone_normalise_empeche_les_doublons(self):
        self.client.post(self.url, {
            'nom': 'A', 'prenom': 'B', 'telephone': '0700000004', 'mot_de_passe': MDP,
        }, format='json')
        reponse = self.client.post(self.url, {
            'nom': 'C', 'prenom': 'D', 'telephone': '07 00 00 00 04', 'mot_de_passe': MDP,
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_escalade_de_privileges_impossible(self):
        """Un champ is_staff dans le corps ne doit pas créer un administrateur."""
        self.client.post(self.url, {
            'nom': 'Pirate', 'prenom': 'Mr', 'telephone': '0700000005',
            'mot_de_passe': MDP, 'is_staff': True, 'is_superuser': True,
        }, format='json')
        utilisateur = Utilisateur.objects.get(telephone='0700000005')
        self.assertFalse(utilisateur.is_staff)
        self.assertFalse(utilisateur.is_superuser)


class ConnexionTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')

    def test_connexion_reussie(self):
        reponse = self.client.post(
            '/api/comptes/connexion/',
            {'telephone': '0700000001', 'password': MDP}, format='json',
        )
        self.assertEqual(reponse.status_code, 200)
        self.assertIn('access', reponse.json())
        self.assertIn('refresh', reponse.json())

    def test_compte_suspendu_refuse(self):
        """Régression : un compte « suspendu » obtenait tout de même un JWT."""
        self.alice.statut_compte = 'suspendu'
        self.alice.save(update_fields=['statut_compte'])
        reponse = self.client.post(
            '/api/comptes/connexion/',
            {'telephone': '0700000001', 'password': MDP}, format='json',
        )
        self.assertEqual(reponse.status_code, 400)

    def test_rejeu_du_refresh_token_refuse(self):
        """Régression : la rotation était annoncée mais l'ancien jeton restait valide."""
        connexion = self.client.post(
            '/api/comptes/connexion/',
            {'telephone': '0700000001', 'password': MDP}, format='json',
        ).json()
        premier_refresh = connexion['refresh']

        r1 = self.client.post(
            '/api/comptes/connexion/rafraichir/',
            {'refresh': premier_refresh}, format='json',
        )
        self.assertEqual(r1.status_code, 200)

        r2 = self.client.post(
            '/api/comptes/connexion/rafraichir/',
            {'refresh': premier_refresh}, format='json',
        )
        self.assertEqual(r2.status_code, 401, "Le refresh token rejoué doit être rejeté.")

    def test_deconnexion_revoque_le_refresh_token(self):
        connexion = self.client.post(
            '/api/comptes/connexion/',
            {'telephone': '0700000001', 'password': MDP}, format='json',
        ).json()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {connexion['access']}")

        deconnexion = client.post(
            '/api/comptes/deconnexion/', {'refresh': connexion['refresh']}, format='json'
        )
        self.assertEqual(deconnexion.status_code, 205)

        rafraichir = self.client.post(
            '/api/comptes/connexion/rafraichir/',
            {'refresh': connexion['refresh']}, format='json',
        )
        self.assertEqual(rafraichir.status_code, 401)


class ProfilTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.client_alice = self.authentifier(self.alice)

    def test_lecture_de_son_profil(self):
        reponse = self.client_alice.get('/api/comptes/profil/')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json()['telephone'], '0700000001')

    def test_statut_compte_non_modifiable(self):
        """Régression : un compte suspendu se réactivait par un simple PATCH."""
        self.alice.statut_compte = 'suspendu'
        self.alice.save(update_fields=['statut_compte'])
        client = self.authentifier(self.alice)

        reponse = client.patch(
            '/api/comptes/profil/', {'statut_compte': 'actif'}, format='json'
        )
        # Le compte suspendu n'a même plus accès à l'endpoint.
        self.assertEqual(reponse.status_code, 403)
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.statut_compte, 'suspendu')

    def test_telephone_non_modifiable(self):
        """Le téléphone est l'identifiant de connexion : il ne se change pas librement."""
        self.client_alice.patch(
            '/api/comptes/profil/', {'telephone': '0799999999'}, format='json'
        )
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.telephone, '0700000001')

    def test_annuaire_utilisateurs_reserve_aux_admins(self):
        """Régression : tout porteur de JWT aspirait la base d'utilisateurs."""
        reponse = self.client_alice.get('/api/comptes/utilisateurs/')
        self.assertEqual(reponse.status_code, 403)

        admin = Utilisateur.objects.create_superuser(
            telephone='0700009999', nom='Root', prenom='Admin', password=MDP
        )
        reponse_admin = self.authentifier(admin).get('/api/comptes/utilisateurs/')
        self.assertEqual(reponse_admin.status_code, 200)

    def test_changement_mot_de_passe(self):
        reponse = self.client_alice.post('/api/comptes/changer-mot-de-passe/', {
            'ancien_mot_de_passe': MDP, 'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')
        self.assertEqual(reponse.status_code, 200)
        self.alice.refresh_from_db()
        self.assertTrue(self.alice.check_password('Nouveau!Secret2026'))

    def test_changement_mot_de_passe_faible_refuse(self):
        reponse = self.client_alice.post('/api/comptes/changer-mot-de-passe/', {
            'ancien_mot_de_passe': MDP, 'nouveau_mot_de_passe': '123456',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_changement_vers_le_meme_mot_de_passe_refuse(self):
        reponse = self.client_alice.post('/api/comptes/changer-mot-de-passe/', {
            'ancien_mot_de_passe': MDP, 'nouveau_mot_de_passe': MDP,
        }, format='json')
        self.assertEqual(reponse.status_code, 400)


class ManagerTests(BaseAPITestCase):
    def test_createsuperuser_produit_un_compte_utilisable(self):
        """Régression critique : `manage.py createsuperuser` créait un compte
        dont le mot de passe était inutilisable (`set_password(None)`)."""
        admin = Utilisateur._default_manager.create_superuser(
            telephone='0700000042', nom='Root', prenom='Admin', password='Sup3r!Secret2026'
        )
        admin.refresh_from_db()
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.has_usable_password())
        self.assertTrue(admin.check_password('Sup3r!Secret2026'))

    def test_mot_de_passe_obligatoire(self):
        with self.assertRaises(ValueError):
            Utilisateur.objects.create_user(telephone='0700000043', nom='A', prenom='B')


class ThrottlingTests(BaseAPITestCase):
    """Le throttling est réactivé explicitement ici."""

    taux_throttling = dict({scope: '1000/hour' for scope in SCOPES},
                           connexion='5/hour', telephone_cible='5/hour',
                           inscription='5/hour')

    def setUp(self):
        super().setUp()
        self.creer_utilisateur('0700000001', prenom='Alice')

    def test_bruteforce_connexion_bloque(self):
        """Régression : 30 tentatives passaient sans le moindre ralentissement."""
        statuts = [
            self.client.post(
                '/api/comptes/connexion/',
                {'telephone': '0700000001', 'password': f'faux{i}'}, format='json',
            ).status_code
            for i in range(10)
        ]
        self.assertIn(429, statuts, "Aucune limitation de débit sur la connexion.")

    def test_inscriptions_en_masse_bloquees(self):
        statuts = [
            self.client.post('/api/comptes/inscription/', {
                'nom': 'Spam', 'prenom': f'Bot{i}',
                'telephone': f'07200000{i:02d}', 'mot_de_passe': MDP,
            }, format='json').status_code
            for i in range(10)
        ]
        self.assertIn(429, statuts, "Aucune limitation de débit sur l'inscription.")
