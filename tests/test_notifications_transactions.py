"""Tests des notifications, des transactions mobile money et du référentiel pays."""
from decimal import Decimal

from notifications.models import Notification
from paiements.models import Transaction
from pays.models import Pays

from .base import BaseAPITestCase


class NotificationTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')
        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)

    def test_usurpation_de_destinataire_impossible(self):
        """Régression : Alice injectait une notification dans la boîte de Bob."""
        reponse = self.client_alice.post('/api/notifications/', {
            'utilisateur': self.bob.id, 'titre': 'Phishing',
            'message': 'Envoyez 50 000 F', 'type': 'alerte',
        }, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertEqual(reponse.json()['utilisateur'], self.alice.id)
        self.assertFalse(Notification.objects.filter(utilisateur=self.bob).exists())

    def test_cloisonnement_de_lecture(self):
        Notification.objects.create(utilisateur=self.bob, titre='Privé', message='...')
        self.assertEqual(self.resultats(self.client_alice.get('/api/notifications/')), [])

    def test_acces_direct_a_la_notification_d_un_tiers_refuse(self):
        notif = Notification.objects.create(utilisateur=self.bob, titre='Privé', message='...')
        self.assertEqual(
            self.client_alice.get(f'/api/notifications/{notif.id}/').status_code, 404
        )

    def test_marquer_lu(self):
        notif = Notification.objects.create(utilisateur=self.alice, titre='A lire', message='...')
        reponse = self.client_alice.post(f'/api/notifications/{notif.id}/marquer-lu/')
        self.assertEqual(reponse.status_code, 200)
        notif.refresh_from_db()
        self.assertTrue(notif.lu)

    def test_tout_marquer_lu_ne_touche_que_les_siennes(self):
        Notification.objects.create(utilisateur=self.alice, titre='A', message='...')
        autre = Notification.objects.create(utilisateur=self.bob, titre='B', message='...')

        self.client_alice.post('/api/notifications/tout-marquer-lu/')
        autre.refresh_from_db()
        self.assertFalse(autre.lu)


class TransactionTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.client_alice = self.authentifier(self.alice)

    def test_statut_succes_non_imposable(self):
        """Régression : le client déclarait `statut: succes` sans encaissement réel."""
        reponse = self.client_alice.post('/api/transactions/', {
            'montant': '1000000.00', 'operateur': 'wave', 'statut': 'succes',
        }, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertEqual(reponse.json()['statut'], 'en_cours')

    def test_montant_negatif_refuse(self):
        """Régression : une transaction de -5 000 F était enregistrée."""
        reponse = self.client_alice.post('/api/transactions/', {
            'montant': '-5000.00', 'operateur': 'wave',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertFalse(Transaction.objects.exists())

    def test_operateur_inconnu_refuse(self):
        reponse = self.client_alice.post('/api/transactions/', {
            'montant': '1000.00', 'operateur': 'banque_fictive',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_reference_generee_par_le_serveur(self):
        reponse = self.client_alice.post('/api/transactions/', {
            'montant': '1000.00', 'operateur': 'orange_money', 'reference': 'TXN-FRAUDE',
        }, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertNotEqual(reponse.json()['reference'], 'TXN-FRAUDE')
        self.assertTrue(reponse.json()['reference'].startswith('TXN-'))

    def test_historique_immuable(self):
        """Une écriture comptable ne se modifie ni ne s'efface."""
        transaction = Transaction.objects.create(
            utilisateur=self.alice, montant=Decimal('1000.00'),
            operateur='wave', reference='TXN-TEST',
        )
        self.assertEqual(
            self.client_alice.patch(
                f'/api/transactions/{transaction.id}/', {'statut': 'succes'}, format='json'
            ).status_code, 405
        )
        self.assertEqual(
            self.client_alice.delete(f'/api/transactions/{transaction.id}/').status_code, 405
        )

    def test_cloisonnement(self):
        bob = self.creer_utilisateur('0700000002', prenom='Bob')
        Transaction.objects.create(
            utilisateur=bob, montant=Decimal('500.00'), operateur='wave', reference='TXN-BOB'
        )
        self.assertEqual(self.resultats(self.client_alice.get('/api/transactions/')), [])


class PaysTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        Pays.objects.create(
            nom="Côte d'Ivoire", code_iso='CI', indicatif_telephone='+225',
            langue_principale='fr', devise='XOF', zone_mobile_money=True,
        )
        Pays.objects.create(
            nom='France', code_iso='FR', indicatif_telephone='+33',
            langue_principale='fr', devise='EUR', zone_mobile_money=False,
        )

    def test_referentiel_public(self):
        reponse = self.client.get('/api/pays/')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(len(reponse.json()), 2)

    def test_filtre_mobile_money(self):
        reponse = self.client.get('/api/pays/?zone_mobile_money=true')
        self.assertEqual(len(reponse.json()), 1)

    def test_valeur_de_filtre_invalide_ignoree(self):
        """Régression : `?zone_mobile_money=oui!` était traité comme « false »
        et masquait silencieusement les pays éligibles."""
        reponse = self.client.get('/api/pays/?zone_mobile_money=nimportequoi')
        self.assertEqual(len(reponse.json()), 2)

    def test_commande_de_peuplement(self):
        from io import StringIO

        from django.core.management import call_command

        sortie = StringIO()
        call_command('seed_pays', stdout=sortie)
        self.assertIn('synchronisé', sortie.getvalue())
        self.assertGreaterEqual(Pays.objects.count(), 15)
