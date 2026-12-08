"""Régressions issues de la relecture indépendante du flux de paiement."""
import os
import subprocess
import sys
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.checks import Warning
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from core.checks import verifier_mode_paiement
from finance.models import Paiement
from notifications.models import Notification
from paiements.models import EvenementWebhook, Transaction
from paiements.providers import paydunya
from paiements.providers.base import ProviderErreur
from securite.models import LogAudit

from .test_paiements import CLE, CONFIRMER, CREER, HASH_VALIDE, URL_IPN, SocleCotisation

RACINE = Path(__file__).resolve().parent.parent


def confirmation(statut='completed', montant=10000, reference='TXN-ABC'):
    return {'response_code': '00', 'status': statut,
            'invoice': {'total_amount': montant}, 'custom_data': {'reference': reference}}


@override_settings(PAYDUNYA_MASTER_KEY=CLE)
class CallbackMalFormeTests(SocleCotisation):
    """Le corps de l'IPN vient d'un inconnu, avant tout contrôle : jamais de 500."""

    def setUp(self):
        super().setUp()
        self.tx = Transaction.objects.create(
            utilisateur=self.bob, cotisation=self.cotisation, montant=Decimal('10000.00'),
            operateur='wave', reference='TXN-ABC', fournisseur_session_id='tok-1',
        )

    def poster(self, corps, **kw):
        return APIClient().post(URL_IPN, corps, format='json', **kw)

    @mock.patch(CONFIRMER)
    def test_corps_non_objet_refuse_sans_erreur_500(self, confirmer):
        for corps in ([1, 2], 'abc', 5, None):
            with self.subTest(corps=corps):
                self.assertEqual(self.poster(corps).status_code, 401)
        confirmer.assert_not_called()

    @mock.patch(CONFIRMER)
    def test_types_imbriques_inattendus_refuses(self, confirmer):
        for corps in (
            {'data': {'invoice': 'x', 'hash': 'zz'}},
            {'data': {'invoice': [1], 'hash': HASH_VALIDE}},
            {'data': {'hash': HASH_VALIDE, 'invoice': {'token': {'a': 1}}}},
            {'data': {'hash': HASH_VALIDE, 'invoice': {'token': 12}}},
            {'data': {'hash': ['a'], 'invoice': {'token': 'tok-1'}}},
            {'data': 'texte'},
        ):
            with self.subTest(corps=corps):
                self.assertEqual(self.poster(corps).status_code, 401)
        confirmer.assert_not_called()

    @mock.patch(CONFIRMER)
    def test_reponse_fournisseur_mal_typee_ne_plante_pas(self, confirmer):
        """`invoice` / `custom_data` mal typés : pas d'exception, donc pas d'IPN rejouée en boucle."""
        confirmer.return_value = {'response_code': '00', 'status': 'completed',
                                  'invoice': 'x', 'custom_data': [1]}
        corps = {'data': {'hash': HASH_VALIDE, 'invoice': {'token': 'tok-1'}}}
        self.assertEqual(self.poster(corps).status_code, 200)
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_paiement_tardif_sur_transaction_en_echec_est_signale(self, confirmer):
        """L'argent est reçu sur une transaction déjà en échec : jamais ignoré en silence."""
        self.tx.statut = 'echec'
        self.tx.save()
        confirmer.return_value = confirmation()
        corps = {'data': {'hash': HASH_VALIDE, 'invoice': {'token': 'tok-1'}}}
        for _ in range(3):  # PayDunya rejoue souvent
            self.assertEqual(self.poster(corps).status_code, 200)

        self.assertEqual(LogAudit.objects.filter(action='anomalie_paiement').count(), 1)
        self.assertEqual(Notification.objects.filter(utilisateur=self.bob).count(), 1)
        self.assertEqual(EvenementWebhook.objects.count(), 1)
        self.assertFalse(Paiement.objects.exists())
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'echec')  # on ne réécrit pas l'historique

    @mock.patch(CONFIRMER)
    def test_transaction_deja_reussie_rejouee_ne_declenche_pas_d_anomalie(self, confirmer):
        self.tx.statut = 'succes'
        self.tx.save()
        confirmer.return_value = confirmation()
        corps = {'data': {'hash': HASH_VALIDE, 'invoice': {'token': 'tok-1'}}}
        self.poster(corps)
        self.assertFalse(LogAudit.objects.filter(action='anomalie_paiement').exists())

    def test_rafraichissement_avec_corps_non_objet_pas_de_500(self):
        reponse = APIClient().post('/api/comptes/connexion/rafraichir/', [1, 2], format='json')
        self.assertIn(reponse.status_code, (400, 401))


class FournisseurInattenduTests(SocleCotisation):
    @mock.patch(CREER, side_effect=AttributeError("réponse imprévue"))
    def test_erreur_imprevue_a_l_initiation_ne_laisse_pas_la_cotisation_bloquee(self, creer):
        reponse = self.client_bob.post('/api/transactions/', {
            'cotisation': self.cotisation.id, 'operateur': 'wave'}, format='json')
        self.assertEqual(reponse.status_code, 502)
        self.assertEqual(Transaction.objects.get().statut, 'echec')

    @override_settings(PAYDUNYA_MASTER_KEY='m', PAYDUNYA_PRIVATE_KEY='p',
                       PAYDUNYA_TOKEN='t', PAYDUNYA_PUBLIC_KEY='')
    def test_reponse_non_objet_est_une_erreur_du_fournisseur(self):
        r = mock.Mock(status_code=200)
        r.json.return_value = ['pas', 'un', 'objet']
        with mock.patch('paiements.providers.paydunya.requests.post', return_value=r):
            with self.assertRaises(ProviderErreur):
                paydunya.creer_session(montant=Decimal('1000'), reference='TXN-X')


class ReconciliationDurcieTests(SocleCotisation):
    def creer_tx(self, reference, token, minutes=60):
        tx = Transaction.objects.create(
            utilisateur=self.bob, cotisation=self.cotisation, montant=Decimal('10000.00'),
            operateur='wave', reference=reference, fournisseur_session_id=token,
        )
        Transaction.objects.filter(pk=tx.pk).update(
            date_transaction=timezone.now() - timedelta(minutes=minutes))
        return tx

    def lancer(self, *args):
        sortie, erreur = StringIO(), StringIO()
        call_command('reconcilier_paiements', *args, stdout=sortie, stderr=erreur)
        return sortie.getvalue(), erreur.getvalue()

    @mock.patch('paiements.providers.paydunya.confirmer')
    def test_une_erreur_n_arrete_pas_les_transactions_suivantes(self, confirmer):
        """Régression : une transaction à réponse imprévue bloquait tout le job."""
        ancienne = self.creer_tx('TXN-MAUVAISE', 'tok-mauvaise', minutes=120)
        saine = self.creer_tx('TXN-SAINE', 'tok-saine', minutes=60)

        def reponse(token):
            if token == 'tok-mauvaise':
                raise ValueError('réponse imprévue')
            return confirmation(reference='TXN-SAINE')
        confirmer.side_effect = reponse

        sortie, erreur = self.lancer()
        saine.refresh_from_db()
        ancienne.refresh_from_db()
        self.assertEqual(saine.statut, 'succes')      # traitée malgré l'erreur précédente
        self.assertEqual(ancienne.statut, 'en_cours')
        self.assertIn('erreur : 1', sortie)
        self.assertIn('ATTENTION', erreur)

    @mock.patch('paiements.providers.paydunya.confirmer')
    def test_les_factures_tres_anciennes_ne_bloquent_pas_la_file(self, confirmer):
        """Régression : au-delà de `limite` factures abandonnées, les récentes n'étaient
        plus jamais examinées."""
        self.creer_tx('TXN-VIEILLE-1', 'tok-v1', minutes=20 * 24 * 60)
        self.creer_tx('TXN-VIEILLE-2', 'tok-v2', minutes=15 * 24 * 60)
        recente = self.creer_tx('TXN-RECENTE', 'tok-recente', minutes=30)
        confirmer.return_value = confirmation(reference='TXN-RECENTE')

        self.lancer('--limite', '2')
        recente.refresh_from_db()
        self.assertEqual(recente.statut, 'succes')
        examinees = [c.args[0] for c in confirmer.call_args_list]
        self.assertNotIn('tok-v1', examinees)
        self.assertNotIn('tok-v2', examinees)

    @mock.patch('paiements.providers.paydunya.confirmer')
    def test_les_plus_recentes_sont_traitees_en_premier(self, confirmer):
        self.creer_tx('TXN-A', 'tok-a', minutes=300)
        self.creer_tx('TXN-B', 'tok-b', minutes=30)
        confirmer.return_value = confirmation(statut='pending')
        self.lancer('--limite', '1')
        self.assertEqual([c.args[0] for c in confirmer.call_args_list], ['tok-b'])

    @mock.patch('paiements.providers.paydunya.confirmer')
    def test_age_maximum_configurable(self, confirmer):
        self.creer_tx('TXN-A', 'tok-a', minutes=3 * 24 * 60)
        confirmer.return_value = confirmation(statut='pending')
        self.lancer('--age-max-jours', '2')
        confirmer.assert_not_called()
        self.lancer('--age-max-jours', '5')
        confirmer.assert_called_once()

    def test_delai_trop_court_refuse(self):
        """Évite de classer « sans session » une transaction dont la session se crée."""
        for delai in ('0', '1', '4', '-3'):
            with self.subTest(delai=delai):
                with self.assertRaises(CommandError):
                    self.lancer('--delai-minutes', delai)


class ModePaiementTests(SimpleTestCase):
    @override_settings(DEBUG=False, PAYDUNYA_MODE='sandbox')
    def test_sandbox_hors_debug_signale(self):
        avertissements = verifier_mode_paiement(None)
        self.assertEqual(len(avertissements), 1)
        self.assertIsInstance(avertissements[0], Warning)
        self.assertEqual(avertissements[0].id, 'folopay.W002')

    @override_settings(DEBUG=False, PAYDUNYA_MODE='live')
    def test_live_hors_debug_accepte(self):
        self.assertEqual(verifier_mode_paiement(None), [])

    @override_settings(DEBUG=True, PAYDUNYA_MODE='sandbox')
    def test_sandbox_en_debug_accepte(self):
        self.assertEqual(verifier_mode_paiement(None), [])


class DemarrageProductionTests(SimpleTestCase):
    """Importe réellement les réglages dans un processus propre, en configuration de production."""

    BASE = {
        'DJANGO_DEBUG': 'False', 'DJANGO_SECRET_KEY': 'k' * 60,
        'DJANGO_ALLOWED_HOSTS': 'api.example.com', 'PAYDUNYA_MODE': 'live',
        'PAYDUNYA_MASTER_KEY': 'm', 'PAYDUNYA_PRIVATE_KEY': 'p', 'PAYDUNYA_TOKEN': 't',
        'PAYDUNYA_RETURN_URL': 'https://app.example.com/ok',
        'PAYDUNYA_CANCEL_URL': 'https://app.example.com/annule',
        'PAYDUNYA_CALLBACK_URL': 'https://api.example.com/api/callback/paydunya/',
        'PAIEMENT_DELAI_SESSION_MINUTES': '30', 'REDIS_URL': '',
    }

    def demarrer(self, **surcharges):
        env = {**os.environ, **self.BASE, **surcharges}
        env.pop('DJANGO_SETTINGS_MODULE', None)
        return subprocess.run(
            [sys.executable, '-I', '-c',
             f"import sys; sys.path.insert(0, {str(RACINE)!r}); import os; "
             "os.environ['DJANGO_SETTINGS_MODULE']='config.settings'; "
             "import django; django.setup(); print('DEMARRE')"],
            env=env, capture_output=True, text=True, timeout=60,
        )

    def test_configuration_correcte_demarre(self):
        resultat = self.demarrer()
        self.assertIn('DEMARRE', resultat.stdout, resultat.stderr[-400:])

    def test_mode_non_defini_refuse(self):
        resultat = self.demarrer(PAYDUNYA_MODE='')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('PAYDUNYA_MODE', resultat.stderr)

    def test_mode_invalide_refuse(self):
        resultat = self.demarrer(PAYDUNYA_MODE='Live')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('invalide', resultat.stderr)

    def test_url_de_callback_obligatoire(self):
        resultat = self.demarrer(PAYDUNYA_CALLBACK_URL='')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('PAYDUNYA_CALLBACK_URL', resultat.stderr)

    def test_url_de_callback_http_refusee(self):
        resultat = self.demarrer(PAYDUNYA_CALLBACK_URL='http://api.example.com/cb/')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('https://', resultat.stderr)

    def test_delai_de_session_nul_refuse(self):
        resultat = self.demarrer(PAIEMENT_DELAI_SESSION_MINUTES='0')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('au moins 1', resultat.stderr)

    def test_delai_de_session_illisible_refuse(self):
        resultat = self.demarrer(PAIEMENT_DELAI_SESSION_MINUTES='abc')
        self.assertNotEqual(resultat.returncode, 0)
        self.assertIn('nombre entier', resultat.stderr)
