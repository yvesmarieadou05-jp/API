"""Tests de la logique financière : cotisations, encaissements, pénalités."""
from datetime import date
from decimal import Decimal

from finance.models import Cotisation, Paiement, Penalite
from tontines.models import MembreTontine, Tontine

from .base import BaseAPITestCase


class SocleFinance(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')   # créatrice
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')       # membre
        self.mallory = self.creer_utilisateur('0700000003', prenom='Mallory')  # tiers

        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)
        self.client_mallory = self.authentifier(self.mallory)

        self.tontine = Tontine.objects.create(
            nom='T', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )
        self.membre_bob = MembreTontine.objects.create(
            utilisateur=self.bob, tontine=self.tontine
        )
        self.cotisation = Cotisation.objects.create(
            membre=self.membre_bob, montant=Decimal('10000.00'),
            date_echeance=date(2026, 2, 1),
        )


class CloisonnementFinanceTests(SocleFinance):
    def test_tiers_ne_voit_aucune_cotisation(self):
        """Régression : `Cotisation.objects.all()` était exposé à tous."""
        self.assertEqual(self.resultats(self.client_mallory.get('/api/cotisations/')), [])
        self.assertEqual(
            self.client_mallory.get(f'/api/cotisations/{self.cotisation.id}/').status_code, 404
        )

    def test_tiers_ne_voit_aucun_paiement(self):
        """Régression : l'historique global des paiements était public entre membres."""
        Paiement.objects.create(
            cotisation=self.cotisation, montant=Decimal('10000.00'),
            reference_transaction='REF-1', statut='succes',
        )
        self.assertEqual(self.resultats(self.client_mallory.get('/api/paiements/')), [])
        self.assertEqual(len(self.resultats(self.client_bob.get('/api/paiements/'))), 1)

    def test_membre_ne_cree_pas_de_penalite(self):
        """Régression : n'importe qui créait une pénalité contre n'importe qui."""
        reponse = self.client_bob.post('/api/penalites/', {
            'membre': self.membre_bob.id, 'montant': '5000.00', 'motif': 'test',
        }, format='json')
        self.assertEqual(reponse.status_code, 403)

    def test_createur_cree_une_penalite(self):
        reponse = self.client_alice.post('/api/penalites/', {
            'membre': self.membre_bob.id, 'montant': '5000.00', 'motif': 'Retard',
        }, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)


class MontantsTests(SocleFinance):
    def test_penalite_negative_refusee(self):
        """Régression : une pénalité de -99 999 F était acceptée."""
        reponse = self.client_alice.post('/api/penalites/', {
            'membre': self.membre_bob.id, 'montant': '-99999.00',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertFalse(Penalite.objects.exists())

    def test_cotisation_negative_refusee(self):
        reponse = self.client_alice.post('/api/cotisations/', {
            'membre': self.membre_bob.id, 'montant': '-1.00', 'date_echeance': '2026-03-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_cotisation_nulle_refusee(self):
        reponse = self.client_alice.post('/api/cotisations/', {
            'membre': self.membre_bob.id, 'montant': '0.00', 'date_echeance': '2026-03-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)


class EncaissementTests(SocleFinance):
    @property
    def url(self):
        return f'/api/cotisations/{self.cotisation.id}/enregistrer-paiement/'

    def test_paiement_partiel_ne_solde_pas_la_cotisation(self):
        """Régression majeure : 1 F soldait une cotisation de 10 000 F."""
        reponse = self.client_alice.post(self.url, {'montant': '1.00'}, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)

        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'en_attente')

    def test_statut_succes_non_imposable_par_le_client(self):
        """Le client ne décide plus du statut du paiement."""
        reponse = self.client_alice.post(
            self.url, {'montant': '1.00', 'statut': 'succes'}, format='json'
        )
        self.assertEqual(reponse.status_code, 201)
        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'en_attente')

    def test_paiement_complet_solde_la_cotisation(self):
        reponse = self.client_alice.post(self.url, {'montant': '10000.00'}, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'payee')

    def test_paiements_cumules_soldent_la_cotisation(self):
        self.client_alice.post(self.url, {'montant': '4000.00'}, format='json')
        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'en_attente')

        self.client_alice.post(self.url, {'montant': '6000.00'}, format='json')
        self.cotisation.refresh_from_db()
        self.assertEqual(self.cotisation.statut, 'payee')

    def test_surpaiement_refuse(self):
        reponse = self.client_alice.post(self.url, {'montant': '99999.00'}, format='json')
        self.assertEqual(reponse.status_code, 400)
        self.assertFalse(Paiement.objects.exists())

    def test_double_encaissement_refuse(self):
        self.client_alice.post(self.url, {'montant': '10000.00'}, format='json')
        reponse = self.client_alice.post(self.url, {'montant': '10000.00'}, format='json')
        self.assertEqual(reponse.status_code, 409)

    def test_reference_dupliquee_refusee(self):
        """Rejeu d'une référence opérateur déjà encaissée."""
        self.client_alice.post(
            self.url, {'montant': '1000.00', 'reference_transaction': 'OM-123'}, format='json'
        )
        reponse = self.client_alice.post(
            self.url, {'montant': '1000.00', 'reference_transaction': 'OM-123'}, format='json'
        )
        self.assertEqual(reponse.status_code, 400)

    def test_reference_generee_si_absente(self):
        reponse = self.client_alice.post(self.url, {'montant': '1000.00'}, format='json')
        self.assertTrue(reponse.json()['reference_transaction'].startswith('PAY-'))

    def test_membre_simple_ne_peut_pas_encaisser(self):
        reponse = self.client_bob.post(self.url, {'montant': '10000.00'}, format='json')
        self.assertEqual(reponse.status_code, 403)


class RequetesFinanceTests(SocleFinance):
    def test_liste_cotisations_sans_n_plus_un(self):
        """Régression : `membre_nom` et les paiements imbriqués faisaient exploser
        le nombre de requêtes proportionnellement au volume."""
        for i in range(20):
            membre = MembreTontine.objects.create(
                utilisateur=self.creer_utilisateur(f'07100000{i:02d}'), tontine=self.tontine
            )
            Cotisation.objects.create(
                membre=membre, montant=Decimal('5000.00'), date_echeance=date(2026, 3, 1)
            )

        with self.assertNumQueries(4):
            # JWT -> utilisateur, COUNT de pagination, page (select_related +
            # agrégat des montants réglés), prefetch des paiements. Aucune
            # requête ne dépend du nombre de lignes.
            reponse = self.client_alice.get('/api/cotisations/')
        self.assertEqual(reponse.status_code, 200)
