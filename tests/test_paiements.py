"""Tests du flux de paiement PayDunya : initiation, callback (IPN) et confirmation.

Aucun appel réseau : le fournisseur est simulé.
"""
import hashlib
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from finance.models import Cotisation, Paiement
from notifications.models import Notification
from paiements.models import EvenementWebhook, Transaction
from paiements.providers.base import ProviderErreur
from securite.models import LogAudit
from tontines.models import MembreTontine, Tontine

from .base import BaseAPITestCase

CLE = 'cle-principale-de-test'
HASH_VALIDE = hashlib.sha512(CLE.encode()).hexdigest()
CREER = 'paiements.providers.paydunya.creer_session'
CONFIRMER = 'paiements.webhook.paydunya.paydunya.confirmer'
URL_IPN = '/api/callback/paydunya/'


class SocleCotisation(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')  # créatrice
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')      # débiteur
        self.mallory = self.creer_utilisateur('0700000003', prenom='Mallory')
        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)
        self.client_mallory = self.authentifier(self.mallory)
        tontine = Tontine.objects.create(
            nom='T', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )
        self.membre_bob = MembreTontine.objects.create(utilisateur=self.bob, tontine=tontine)
        self.cotisation = Cotisation.objects.create(
            membre=self.membre_bob, montant=Decimal('10000.00'),
            date_echeance=date(2026, 2, 1),
        )


class InitiationTests(SocleCotisation):
    def payer(self, client, cotisation=None, **extra):
        donnees = {
            'cotisation': (cotisation or self.cotisation).id, 'operateur': 'orange_money',
        }
        donnees.update(extra)
        return client.post('/api/transactions/', donnees, format='json')

    @mock.patch(CREER, return_value={'id': 'tok-1', 'url': 'https://pay.example/1'})
    def test_initiation_nominale(self, creer):
        reponse = self.payer(self.client_bob)
        self.assertEqual(reponse.status_code, 201)
        tx = Transaction.objects.get()
        self.assertEqual(tx.utilisateur, self.bob)
        self.assertEqual(tx.cotisation, self.cotisation)
        self.assertEqual(tx.montant, Decimal('10000.00'))
        self.assertEqual(tx.statut, 'en_cours')
        self.assertEqual(tx.fournisseur_session_id, 'tok-1')
        creer.assert_called_once_with(montant=Decimal('10000.00'), reference=tx.reference)
        self.assertTrue(LogAudit.objects.filter(action='creation_transaction').exists())

    @mock.patch(CREER, return_value={'id': 'tok-1', 'url': 'https://pay.example/1'})
    def test_le_montant_est_le_reste_du(self, creer):
        """Après un encaissement partiel, on ne peut payer que le solde."""
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('4000.00'),
            reference_transaction='PAY-OLD', statut='succes',
        )
        reponse = self.payer(self.client_bob, montant='1.00')
        self.assertEqual(reponse.status_code, 201)
        self.assertEqual(Transaction.objects.get().montant, Decimal('6000.00'))

    @mock.patch(CREER)
    def test_cotisation_d_un_autre_refusee(self, creer):
        reponse = self.payer(self.client_mallory)
        self.assertEqual(reponse.status_code, 400)
        creer.assert_not_called()
        self.assertFalse(Transaction.objects.exists())

    @mock.patch(CREER)
    def test_cotisation_deja_soldee_refusee(self, creer):
        self.cotisation.statut = 'payee'
        self.cotisation.save()
        self.assertEqual(self.payer(self.client_bob).status_code, 400)
        creer.assert_not_called()

    @mock.patch(CREER)
    def test_cotisation_entierement_reglee_refusee(self, creer):
        """Soldée par paiements mais statut pas encore à jour : reste dû = 0."""
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('10000.00'),
            reference_transaction='PAY-FULL', statut='succes',
        )
        reponse = self.payer(self.client_bob)
        self.assertEqual(reponse.status_code, 409)
        creer.assert_not_called()

    @mock.patch(CREER, side_effect=ProviderErreur('panne'))
    def test_fournisseur_en_panne(self, creer):
        reponse = self.payer(self.client_bob)
        self.assertEqual(reponse.status_code, 502)
        tx = Transaction.objects.get()
        self.assertEqual(tx.statut, 'echec')
        self.assertEqual(reponse.json()['reference'], tx.reference)

    @mock.patch(CREER, return_value={'id': '', 'url': ''})
    def test_reponse_fournisseur_incomplete(self, creer):
        self.assertEqual(self.payer(self.client_bob).status_code, 502)
        self.assertEqual(Transaction.objects.get().statut, 'echec')

    def test_anonyme_refuse(self):
        reponse = self.payer(APIClient())
        self.assertEqual(reponse.status_code, 401)

    # --- une seule session récente par cotisation ---------------------------
    def creer_transaction(self, reference, statut='en_cours', age_minutes=0):
        tx = Transaction.objects.create(
            utilisateur=self.bob, cotisation=self.cotisation, montant=Decimal('10000.00'),
            operateur='wave', reference=reference, statut=statut,
            fournisseur_session_id=f'tok-{reference}',
        )
        Transaction.objects.filter(pk=tx.pk).update(
            date_transaction=timezone.now() - timedelta(minutes=age_minutes))
        return tx

    @mock.patch(CREER)
    def test_session_recente_bloque_une_seconde_demande(self, creer):
        self.creer_transaction('TXN-RECENTE', age_minutes=5)
        reponse = self.payer(self.client_bob)
        self.assertEqual(reponse.status_code, 409)
        creer.assert_not_called()
        self.assertEqual(Transaction.objects.count(), 1)

    @mock.patch(CREER, return_value={'id': 'tok-new', 'url': 'https://pay.example/new'})
    def test_session_abandonnee_ne_verrouille_pas_la_cotisation(self, creer):
        """Le membre a fermé la page de paiement il y a 3 jours : il doit pouvoir réessayer."""
        ancienne = self.creer_transaction('TXN-ABANDON', age_minutes=3 * 24 * 60)
        self.assertEqual(self.payer(self.client_bob).status_code, 201)
        ancienne.refresh_from_db()
        self.assertEqual(ancienne.statut, 'en_cours')  # toujours créditable si payée plus tard

    @mock.patch(CREER, return_value={'id': 'tok-new', 'url': 'https://pay.example/new'})
    def test_session_echouee_ne_bloque_pas(self, creer):
        self.creer_transaction('TXN-ECHEC', statut='echec', age_minutes=1)
        self.assertEqual(self.payer(self.client_bob).status_code, 201)

    @override_settings(PAIEMENT_DELAI_SESSION_MINUTES=2)
    @mock.patch(CREER, return_value={'id': 'tok-new', 'url': 'https://pay.example/new'})
    def test_delai_configurable(self, creer):
        self.creer_transaction('TXN-5MIN', age_minutes=5)
        self.assertEqual(self.payer(self.client_bob).status_code, 201)


@override_settings(PAYDUNYA_MASTER_KEY=CLE)
class CallbackTests(SocleCotisation):
    def setUp(self):
        super().setUp()
        self.tx = Transaction.objects.create(
            utilisateur=self.bob, cotisation=self.cotisation, montant=Decimal('10000.00'),
            operateur='wave', reference='TXN-ABC', fournisseur_session_id='tok-1',
        )
        self.anonyme = APIClient()

    def ipn(self, hash_=HASH_VALIDE, token='tok-1', format='json'):
        if format == 'json':
            corps = {'data': {'hash': hash_, 'invoice': {'token': token}}}
        else:  # PayDunya envoie un formulaire : data[hash]=..., data[invoice][token]=...
            corps = {'data[hash]': hash_, 'data[invoice][token]': token}
        return self.anonyme.post(URL_IPN, corps, format=format)

    @staticmethod
    def confirmation(statut='completed', montant=10000, reference='TXN-ABC'):
        return {
            'response_code': '00', 'status': statut,
            'invoice': {'total_amount': montant},
            'custom_data': {'reference': reference},
        }

    # --- authenticité -----------------------------------------------------
    @mock.patch(CONFIRMER)
    def test_hash_invalide_rejete(self, confirmer):
        self.assertEqual(self.ipn(hash_='faux').status_code, 401)
        confirmer.assert_not_called()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')

    @mock.patch(CONFIRMER)
    def test_hash_absent_rejete(self, confirmer):
        reponse = self.anonyme.post(URL_IPN, {'data': {'invoice': {'token': 'tok-1'}}}, format='json')
        self.assertEqual(reponse.status_code, 401)

    @override_settings(PAYDUNYA_MASTER_KEY='')
    @mock.patch(CONFIRMER)
    def test_cle_non_configuree_refuse_tout(self, confirmer):
        """Sans clé, le hash attendu serait celui de '' : calculable par n'importe qui."""
        hash_vide = hashlib.sha512(b'').hexdigest()
        self.assertEqual(self.ipn(hash_=hash_vide).status_code, 401)
        confirmer.assert_not_called()

    # --- succès -----------------------------------------------------------
    @mock.patch(CONFIRMER)
    def test_succes_cree_le_paiement_et_solde_la_cotisation(self, confirmer):
        confirmer.return_value = self.confirmation()
        self.assertEqual(self.ipn().status_code, 200)

        self.tx.refresh_from_db()
        self.cotisation.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')
        self.assertEqual(self.cotisation.statut, 'payee')
        paiement = Paiement.objects.get()
        self.assertEqual(paiement.cotisation, self.cotisation)
        self.assertEqual(paiement.montant, Decimal('10000.00'))
        self.assertEqual(paiement.reference_transaction, 'TXN-ABC')
        self.assertEqual(paiement.statut, 'succes')
        self.assertTrue(LogAudit.objects.filter(action='encaissement_cotisation').exists())

    @mock.patch(CONFIRMER)
    def test_format_formulaire_accepte(self, confirmer):
        confirmer.return_value = self.confirmation()
        self.assertEqual(self.ipn(format='multipart').status_code, 200)
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')

    @mock.patch(CONFIRMER)
    def test_reference_absente_est_tracee_mais_ne_bloque_pas(self, confirmer):
        """Le format réel de la réponse PayDunya reste à confirmer en sandbox : refuser
        ici ignorerait silencieusement de vrais paiements."""
        reponse_pd = self.confirmation()
        reponse_pd.pop('custom_data')
        confirmer.return_value = reponse_pd
        with self.assertLogs('paiements.services.payement_services', level='WARNING') as journal:
            self.assertEqual(self.ipn().status_code, 200)
        self.assertIn('sans référence de contrôle', journal.output[0])
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')
        self.assertEqual(Paiement.objects.count(), 1)

    @mock.patch(CONFIRMER)
    def test_rejeu_sans_double_credit(self, confirmer):
        confirmer.return_value = self.confirmation()
        self.ipn()
        self.ipn()
        self.ipn()
        self.assertEqual(Paiement.objects.count(), 1)
        self.assertEqual(EvenementWebhook.objects.count(), 1)

    @mock.patch(CONFIRMER)
    def test_paiement_partiel_ne_solde_pas(self, confirmer):
        self.tx.montant = Decimal('4000.00')
        self.tx.save()
        confirmer.return_value = self.confirmation(montant=4000)
        self.ipn()
        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'en_attente')
        self.assertEqual(Paiement.objects.get().montant, Decimal('4000.00'))

    # --- contrôles de cohérence ------------------------------------------
    @mock.patch(CONFIRMER)
    def test_montant_different_jamais_credite(self, confirmer):
        confirmer.return_value = self.confirmation(montant=100)
        self.assertEqual(self.ipn().status_code, 200)
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_reference_differente_jamais_credite(self, confirmer):
        confirmer.return_value = self.confirmation(reference='TXN-AUTRE')
        self.ipn()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_statut_en_attente_ne_change_rien(self, confirmer):
        confirmer.return_value = self.confirmation(statut='pending')
        self.ipn()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_jeton_inconnu_acquitte_sans_effet(self, confirmer):
        confirmer.return_value = self.confirmation()
        self.assertEqual(self.ipn(token='inconnu').status_code, 200)
        self.assertFalse(Paiement.objects.exists())

    # --- échecs -----------------------------------------------------------
    @mock.patch(CONFIRMER)
    def test_annulation_passe_en_echec(self, confirmer):
        confirmer.return_value = self.confirmation(statut='cancelled')
        self.ipn()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'echec')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_echec_tardif_n_annule_pas_un_succes(self, confirmer):
        self.tx.statut = 'succes'
        self.tx.save()
        confirmer.return_value = self.confirmation(statut='cancelled')
        self.ipn()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')

    @mock.patch(CONFIRMER, side_effect=ProviderErreur('panne'))
    def test_confirmation_indisponible_demande_un_rejeu(self, confirmer):
        self.assertEqual(self.ipn().status_code, 503)
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')

    # --- cas limites d'argent --------------------------------------------
    @mock.patch(CONFIRMER)
    def test_cotisation_soldee_entre_temps_signale_une_anomalie(self, confirmer):
        """Le créateur a encaissé à la main avant l'IPN : l'argent est reçu, mais on
        ne crée pas de Paiement en trop ; l'anomalie est tracée pour remboursement."""
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('10000.00'),
            reference_transaction='PAY-MANUEL', statut='succes',
        )
        self.cotisation.statut = 'payee'
        self.cotisation.save()
        confirmer.return_value = self.confirmation()
        self.assertEqual(self.ipn().status_code, 200)

        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')
        self.assertEqual(Paiement.objects.count(), 1)
        self.assertTrue(LogAudit.objects.filter(action='anomalie_paiement').exists())


    # --- notifications ----------------------------------------------------
    @mock.patch(CONFIRMER)
    def test_succes_notifie_le_membre(self, confirmer):
        confirmer.return_value = self.confirmation()
        self.ipn()
        notif = Notification.objects.get(utilisateur=self.bob)
        self.assertEqual(notif.type, 'succes')
        self.assertIn('10 000 F CFA', notif.message)
        self.assertIn('TXN-ABC', notif.message)

    @mock.patch(CONFIRMER)
    def test_echec_notifie_le_membre(self, confirmer):
        confirmer.return_value = self.confirmation(statut='cancelled')
        self.ipn()
        notif = Notification.objects.get(utilisateur=self.bob)
        self.assertEqual(notif.type, 'alerte')
        self.assertIn("n'a pas abouti", notif.message)

    @mock.patch(CONFIRMER)
    def test_anomalie_notifie_le_membre(self, confirmer):
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('10000.00'),
            reference_transaction='PAY-MANUEL', statut='succes',
        )
        self.cotisation.statut = 'payee'
        self.cotisation.save()
        confirmer.return_value = self.confirmation()
        self.ipn()
        notif = Notification.objects.get(utilisateur=self.bob)
        self.assertEqual(notif.type, 'alerte')
        self.assertIn('à régulariser', notif.titre)

    @mock.patch(CONFIRMER)
    def test_pas_de_notification_si_rien_ne_change(self, confirmer):
        confirmer.return_value = self.confirmation(montant=100)
        self.ipn()
        self.assertFalse(Notification.objects.exists())

    @mock.patch(CONFIRMER)
    def test_une_notification_en_panne_n_annule_pas_le_paiement(self, confirmer):
        confirmer.return_value = self.confirmation()
        with mock.patch('notifications.models.Notification.objects.create',
                        side_effect=RuntimeError('boum')):
            self.assertEqual(self.ipn().status_code, 200)
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')
        self.assertEqual(Paiement.objects.count(), 1)


class PagesRetourTests(BaseAPITestCase):
    def test_pages_de_retour_publiques_et_sans_effet(self):
        client = APIClient()
        self.assertEqual(client.get('/api/paiement/succes/').status_code, 200)
        self.assertEqual(client.get('/api/paiement/annule/').status_code, 200)
        self.assertFalse(Transaction.objects.exists())
