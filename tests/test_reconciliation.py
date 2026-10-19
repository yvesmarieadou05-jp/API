"""Tests du job de réconciliation des transactions « en_cours »."""
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.utils import timezone

from finance.models import Paiement
from notifications.models import Notification
from paiements.models import Transaction
from paiements.providers.base import ProviderErreur

from .test_paiements import SocleCotisation

CONFIRMER = 'paiements.providers.paydunya.confirmer'


def confirmation(statut='completed', montant=10000, reference='TXN-R1'):
    return {
        'response_code': '00', 'status': statut,
        'invoice': {'total_amount': montant}, 'custom_data': {'reference': reference},
    }


class ReconciliationTests(SocleCotisation):
    def setUp(self):
        super().setUp()
        self.tx = self.creer_tx('TXN-R1', 'tok-r1')

    def creer_tx(self, reference, token, minutes=60, montant='10000.00'):
        tx = Transaction.objects.create(
            utilisateur=self.bob, cotisation=self.cotisation, montant=Decimal(montant),
            operateur='wave', reference=reference, fournisseur_session_id=token,
        )
        Transaction.objects.filter(pk=tx.pk).update(
            date_transaction=timezone.now() - timedelta(minutes=minutes)
        )
        return tx

    def lancer(self, *args):
        sortie, erreur = StringIO(), StringIO()
        call_command('reconcilier_paiements', *args, stdout=sortie, stderr=erreur)
        return sortie.getvalue(), erreur.getvalue()

    @mock.patch(CONFIRMER)
    def test_notification_perdue_rattrapee(self, confirmer):
        """Le webhook n'est jamais arrivé : le job solde quand même la cotisation."""
        confirmer.return_value = confirmation()
        sortie, _ = self.lancer()

        self.tx.refresh_from_db()
        self.cotisation.refresh_from_db()
        self.assertEqual(self.tx.statut, 'succes')
        self.assertEqual(self.cotisation.statut, 'payee')
        self.assertEqual(Paiement.objects.get().reference_transaction, 'TXN-R1')
        self.assertIn('succes : 1', sortie)

    @mock.patch(CONFIRMER)
    def test_transaction_recente_ignoree(self, confirmer):
        """Le membre est peut-être encore en train de payer."""
        Transaction.objects.filter(pk=self.tx.pk).update(date_transaction=timezone.now())
        self.lancer()
        confirmer.assert_not_called()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')

    @mock.patch(CONFIRMER)
    def test_delai_configurable(self, confirmer):
        confirmer.return_value = confirmation()
        self.lancer('--delai-minutes', '90')  # la transaction a 60 min : trop récente
        confirmer.assert_not_called()

    @mock.patch(CONFIRMER)
    def test_en_attente_reste_en_cours(self, confirmer):
        """Jamais d'échec automatique : la facture peut encore être payée."""
        confirmer.return_value = confirmation(statut='pending')
        sortie, _ = self.lancer()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertIn('en_attente : 1', sortie)

    @mock.patch(CONFIRMER)
    def test_annulation_passe_en_echec(self, confirmer):
        confirmer.return_value = confirmation(statut='cancelled')
        self.lancer()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'echec')
        self.assertFalse(Paiement.objects.exists())

    @mock.patch(CONFIRMER)
    def test_montant_incoherent_jamais_credite_et_signale(self, confirmer):
        confirmer.return_value = confirmation(montant=100)
        sortie, erreur = self.lancer()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())
        self.assertIn('incoherent : 1', sortie)
        self.assertIn('ATTENTION', erreur)

    @mock.patch(CONFIRMER, side_effect=ProviderErreur('panne'))
    def test_fournisseur_injoignable_ne_change_rien(self, confirmer):
        sortie, _ = self.lancer()
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertIn('fournisseur_injoignable : 1', sortie)

    @mock.patch(CONFIRMER)
    def test_simulation_ne_modifie_rien(self, confirmer):
        confirmer.return_value = confirmation()
        sortie, _ = self.lancer('--dry-run')
        self.tx.refresh_from_db()
        self.assertEqual(self.tx.statut, 'en_cours')
        self.assertFalse(Paiement.objects.exists())
        self.assertIn('simulation', sortie)

    @mock.patch(CONFIRMER)
    def test_transaction_sans_session_passe_en_echec(self, confirmer):
        self.tx.delete()  # seule reste la transaction sans session
        orpheline = self.creer_tx('TXN-ORPH', '')
        self.lancer()
        confirmer.assert_not_called()
        orpheline.refresh_from_db()
        self.assertEqual(orpheline.statut, 'echec')

    @mock.patch(CONFIRMER)
    def test_idempotent(self, confirmer):
        confirmer.return_value = confirmation()
        self.lancer()
        self.lancer()
        self.assertEqual(Paiement.objects.count(), 1)
        self.assertEqual(Notification.objects.filter(titre='Paiement reçu').count(), 1)

    @mock.patch(CONFIRMER)
    def test_limite_de_transactions_par_passage(self, confirmer):
        confirmer.return_value = confirmation(statut='pending')
        self.creer_tx('TXN-R2', 'tok-r2')
        self.creer_tx('TXN-R3', 'tok-r3')
        self.lancer('--limite', '2')
        self.assertEqual(confirmer.call_count, 2)
