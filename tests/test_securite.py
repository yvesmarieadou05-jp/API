"""Tests du parcours de réinitialisation, des sessions et de l'audit."""
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from securite.models import LogAudit, ReinitialisationMotdepasse, Session

from .base import SCOPES, MDP, BaseAPITestCase


class ReinitialisationTests(BaseAPITestCase):
    url_demande = '/api/securite/mot-de-passe/demande/'
    url_confirmation = '/api/securite/mot-de-passe/confirmer/'

    # Quotas volontairement larges : ces tests valident le compteur de tentatives
    # persisté en base, pas la limitation de débit (couverte plus bas).
    taux_throttling = {scope: '1000/hour' for scope in SCOPES}

    def setUp(self):
        super().setUp()
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')

    def _demander_code(self):
        """Déclenche une demande et récupère le code en clair côté test.

        Le code n'étant plus stocké en clair, on force ici une valeur connue
        pour tester le parcours complet.
        """
        self.client.post(self.url_demande, {'telephone': '0700000002'}, format='json')
        reset = ReinitialisationMotdepasse.objects.filter(utilisateur=self.bob).latest('id')
        code = '123456'
        reset.code_hash = ReinitialisationMotdepasse.hacher(code)
        reset.save(update_fields=['code_hash'])
        return reset, code

    def test_reponse_neutre_pour_un_numero_inconnu(self):
        """Aucune énumération de comptes possible."""
        connu = self.client.post(self.url_demande, {'telephone': '0700000002'}, format='json')
        cache.clear()
        inconnu = self.client.post(self.url_demande, {'telephone': '0700000099'}, format='json')
        self.assertEqual(connu.status_code, inconnu.status_code)
        self.assertEqual(connu.json(), inconnu.json())

    def test_code_non_stocke_en_clair(self):
        """Régression : le code à 6 chiffres était lisible en base."""
        self.client.post(self.url_demande, {'telephone': '0700000002'}, format='json')
        reset = ReinitialisationMotdepasse.objects.latest('id')
        self.assertFalse(hasattr(reset, 'code'))
        self.assertEqual(len(reset.code_hash), 64)

    def test_nouvelle_demande_invalide_la_precedente(self):
        """Régression : chaque demande ajoutait un code valide supplémentaire."""
        self.client.post(self.url_demande, {'telephone': '0700000002'}, format='json')
        premier = ReinitialisationMotdepasse.objects.latest('id')
        self.client.post(self.url_demande, {'telephone': '0700000002'}, format='json')
        premier.refresh_from_db()
        self.assertTrue(premier.utilise)
        self.assertEqual(
            ReinitialisationMotdepasse.objects.filter(utilise=False).count(), 1
        )

    def test_reinitialisation_reussie(self):
        _, code = self._demander_code()
        reponse = self.client.post(self.url_confirmation, {
            'telephone': '0700000002', 'code': code,
            'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')
        self.assertEqual(reponse.status_code, 200, reponse.content)
        self.bob.refresh_from_db()
        self.assertTrue(self.bob.check_password('Nouveau!Secret2026'))

    def test_code_a_usage_unique(self):
        _, code = self._demander_code()
        payload = {
            'telephone': '0700000002', 'code': code,
            'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }
        self.assertEqual(self.client.post(self.url_confirmation, payload, format='json').status_code, 200)
        self.assertEqual(self.client.post(self.url_confirmation, payload, format='json').status_code, 400)

    def test_blocage_apres_cinq_tentatives(self):
        """Régression : 50 essais consécutifs passaient sans aucun blocage."""
        reset, code = self._demander_code()
        for i in range(5):
            self.client.post(self.url_confirmation, {
                'telephone': '0700000002', 'code': f'{i:06d}',
                'nouveau_mot_de_passe': 'Nouveau!Secret2026',
            }, format='json')

        reponse = self.client.post(self.url_confirmation, {
            'telephone': '0700000002', 'code': code,
            'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')
        self.assertEqual(reponse.status_code, 400, "Le code aurait dû être neutralisé.")
        self.bob.refresh_from_db()
        self.assertTrue(self.bob.check_password(MDP))

    def test_code_expire_refuse(self):
        reset, code = self._demander_code()
        reset.expiration = timezone.now() - timedelta(minutes=1)
        reset.save(update_fields=['expiration'])
        reponse = self.client.post(self.url_confirmation, {
            'telephone': '0700000002', 'code': code,
            'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_nouveau_mot_de_passe_faible_refuse(self):
        _, code = self._demander_code()
        reponse = self.client.post(self.url_confirmation, {
            'telephone': '0700000002', 'code': code, 'nouveau_mot_de_passe': '123456',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_reinitialisation_revoque_les_jetons_existants(self):
        """Régression : après un reset, les JWT volés restaient valides 7 jours."""
        from rest_framework_simplejwt.tokens import RefreshToken

        refresh = str(RefreshToken.for_user(self.bob))
        _, code = self._demander_code()
        self.client.post(self.url_confirmation, {
            'telephone': '0700000002', 'code': code,
            'nouveau_mot_de_passe': 'Nouveau!Secret2026',
        }, format='json')

        reponse = self.client.post(
            '/api/comptes/connexion/rafraichir/', {'refresh': refresh}, format='json'
        )
        self.assertEqual(reponse.status_code, 401)


class ThrottlingResetTests(BaseAPITestCase):
    """Deuxième barrière : la limitation de débit réseau, en amont du compteur."""

    taux_throttling = dict({scope: '1000/hour' for scope in SCOPES},
                           reset_mot_de_passe='5/hour', telephone_cible='5/hour')

    def setUp(self):
        super().setUp()
        self.creer_utilisateur('0700000002', prenom='Bob')

    def test_bruteforce_du_code_bloque(self):
        """Régression : 50 essais consécutifs passaient sans blocage réseau."""
        statuts = [
            self.client.post('/api/securite/mot-de-passe/confirmer/', {
                'telephone': '0700000002', 'code': f'{i:06d}',
                'nouveau_mot_de_passe': 'Nouveau!Secret2026',
            }, format='json').status_code
            for i in range(10)
        ]
        self.assertIn(429, statuts, "Aucune limitation de débit sur la confirmation.")


class SessionTests(BaseAPITestCase):
    def test_token_de_session_non_expose(self):
        """Régression : `GET /api/securite/sessions/` renvoyait le jeton en clair."""
        bob = self.creer_utilisateur('0700000002', prenom='Bob')
        Session.objects.create(
            utilisateur=bob,
            token_hash=Session.empreinte('SECRET-TOKEN-BOB'),
            date_expiration=timezone.now() + timedelta(days=1),
        )
        reponse = self.authentifier(bob).get('/api/securite/sessions/')
        self.assertEqual(reponse.status_code, 200)
        corps = reponse.content.decode()
        self.assertNotIn('SECRET-TOKEN-BOB', corps)
        self.assertNotIn('"token"', corps)


class AdministrationTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')

    def test_logs_reserves_aux_admins(self):
        self.assertEqual(
            self.authentifier(self.bob).get('/api/securite/logs/').status_code, 403
        )

    def test_parametres_reserves_aux_admins(self):
        self.assertEqual(
            self.authentifier(self.bob).get('/api/securite/parametres/').status_code, 403
        )


class AuditTests(BaseAPITestCase):
    def test_piste_audit_alimentee(self):
        """Régression : la table `logs_audit` n'était jamais écrite."""
        self.client.post('/api/comptes/inscription/', {
            'nom': 'Kone', 'prenom': 'Alice', 'telephone': '0700000001',
            'mot_de_passe': MDP,
        }, format='json')
        self.assertTrue(LogAudit.objects.filter(action='inscription').exists())

    def test_connexion_journalisee_avec_ip(self):
        self.creer_utilisateur('0700000001', prenom='Alice')
        self.client.post(
            '/api/comptes/connexion/',
            {'telephone': '0700000001', 'password': MDP}, format='json',
        )
        log = LogAudit.objects.filter(action='connexion_reussie').first()
        self.assertIsNotNone(log)
        self.assertIsNotNone(log.adresse_ip)
