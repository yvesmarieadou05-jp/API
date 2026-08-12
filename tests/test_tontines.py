"""Tests de cloisonnement et de logique métier des tontines."""
from datetime import date

from tontines.models import MembreTontine, Tontine, TourBeneficiaire

from .base import BaseAPITestCase


class ClosionnementTontineTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')
        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)

        self.tontine = Tontine.objects.create(
            nom='Tontine Alice', frequence='mensuel',
            date_debut=date(2026, 1, 1), createur=self.alice,
        )

    def test_non_membre_ne_voit_pas_la_tontine(self):
        """Régression : `Tontine.objects.all()` exposait toutes les tontines."""
        resultats = self.resultats(self.client_bob.get('/api/tontines/'))
        self.assertEqual(resultats, [])

        self.assertEqual(
            self.client_bob.get(f'/api/tontines/{self.tontine.id}/').status_code, 404
        )

    def test_membre_voit_mais_ne_modifie_pas(self):
        MembreTontine.objects.create(utilisateur=self.bob, tontine=self.tontine)

        self.assertEqual(len(self.resultats(self.client_bob.get('/api/tontines/'))), 1)

        reponse = self.client_bob.patch(
            f'/api/tontines/{self.tontine.id}/', {'nom': 'PIRATE'}, format='json'
        )
        self.assertEqual(reponse.status_code, 403)
        self.tontine.refresh_from_db()
        self.assertEqual(self.tontine.nom, 'Tontine Alice')

    def test_non_membre_ne_supprime_pas(self):
        """Régression : Bob supprimait la tontine d'Alice (HTTP 204)."""
        reponse = self.client_bob.delete(f'/api/tontines/{self.tontine.id}/')
        self.assertIn(reponse.status_code, (403, 404))
        self.assertTrue(Tontine.objects.filter(id=self.tontine.id).exists())

    def test_createur_modifie(self):
        reponse = self.client_alice.patch(
            f'/api/tontines/{self.tontine.id}/', {'nom': 'Tontine 2026'}, format='json'
        )
        self.assertEqual(reponse.status_code, 200)

    def test_date_fin_anterieure_refusee(self):
        reponse = self.client_alice.post('/api/tontines/', {
            'nom': 'Incoherente', 'frequence': 'mensuel',
            'date_debut': '2026-06-01', 'date_fin': '2026-01-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)


class AdhesionTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')
        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)
        self.tontine = Tontine.objects.create(
            nom='T', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )

    def test_creation_adhesion_globale_ne_plante_plus(self):
        """Régression : `tontine` en lecture seule -> IntegrityError HTTP 500."""
        reponse = self.client_alice.post('/api/membres-tontines/', {
            'utilisateur': self.bob.id, 'tontine': self.tontine.id, 'statut': 'actif',
        }, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)

    def test_auto_inscription_dans_une_tontine_tierce_refusee(self):
        reponse = self.client_bob.post('/api/membres-tontines/', {
            'utilisateur': self.bob.id, 'tontine': self.tontine.id, 'statut': 'actif',
        }, format='json')
        self.assertEqual(reponse.status_code, 403)

    def test_adhesion_en_double_refusee(self):
        MembreTontine.objects.create(utilisateur=self.bob, tontine=self.tontine)
        reponse = self.client_alice.post('/api/membres-tontines/', {
            'utilisateur': self.bob.id, 'tontine': self.tontine.id,
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_ajout_membre_par_url_imbriquee(self):
        reponse = self.client_alice.post(
            f'/api/tontines/{self.tontine.id}/membres/',
            {'utilisateur': self.bob.id}, format='json',
        )
        self.assertEqual(reponse.status_code, 201, reponse.content)


class TourTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        self.alice = self.creer_utilisateur('0700000001', prenom='Alice')
        self.bob = self.creer_utilisateur('0700000002', prenom='Bob')
        self.client_alice = self.authentifier(self.alice)
        self.client_bob = self.authentifier(self.bob)

        self.tontine = Tontine.objects.create(
            nom='T', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )
        self.membre_bob = MembreTontine.objects.create(
            utilisateur=self.bob, tontine=self.tontine
        )
        self.tour = TourBeneficiaire.objects.create(
            tontine=self.tontine, membre=self.membre_bob, ordre=1,
            date_prevue=date(2026, 2, 1),
        )

    def test_creation_tour_globale_fonctionne(self):
        """Régression : `tontine` en lecture seule empêchait toute création."""
        membre_alice = MembreTontine.objects.create(
            utilisateur=self.alice, tontine=self.tontine
        )
        reponse = self.client_alice.post('/api/tours/', {
            'tontine': self.tontine.id, 'membre': membre_alice.id,
            'ordre': 2, 'date_prevue': '2026-03-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 201, reponse.content)

    def test_date_effective_non_imposable_par_le_client(self):
        """Un tour ne peut pas être déclaré versé depuis le corps de la requête."""
        membre_alice = MembreTontine.objects.create(
            utilisateur=self.alice, tontine=self.tontine
        )
        reponse = self.client_alice.post('/api/tours/', {
            'tontine': self.tontine.id, 'membre': membre_alice.id, 'ordre': 3,
            'date_prevue': '2026-04-01', 'date_effective': '2026-04-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 201)
        self.assertIsNone(reponse.json()['date_effective'])

    def test_ordre_duplique_refuse(self):
        membre_alice = MembreTontine.objects.create(
            utilisateur=self.alice, tontine=self.tontine
        )
        reponse = self.client_alice.post('/api/tours/', {
            'tontine': self.tontine.id, 'membre': membre_alice.id,
            'ordre': 1, 'date_prevue': '2026-03-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_membre_hors_tontine_refuse(self):
        autre = Tontine.objects.create(
            nom='Autre', frequence='mensuel', date_debut=date(2026, 1, 1), createur=self.alice
        )
        reponse = self.client_alice.post('/api/tours/', {
            'tontine': autre.id, 'membre': self.membre_bob.id,
            'ordre': 1, 'date_prevue': '2026-03-01',
        }, format='json')
        self.assertEqual(reponse.status_code, 400)

    def test_tour_suivant_reserve_au_createur(self):
        """Régression : n'importe quel compte authentifié clôturait un tour."""
        reponse = self.client_bob.post(f'/api/tontines/{self.tontine.id}/tour-suivant/')
        self.assertEqual(reponse.status_code, 403)

    def test_tour_suivant_bloque_si_cotisations_impayees(self):
        """Régression : la vérification documentée n'existait pas dans le code."""
        from finance.models import Cotisation

        Cotisation.objects.create(
            membre=self.membre_bob, montant=10000, date_echeance=date(2026, 1, 15)
        )
        reponse = self.client_alice.post(f'/api/tontines/{self.tontine.id}/tour-suivant/')
        self.assertEqual(reponse.status_code, 409)
        self.tour.refresh_from_db()
        self.assertIsNone(self.tour.date_effective)

    def test_tour_suivant_aboutit_si_tout_est_paye(self):
        from finance.models import Cotisation

        Cotisation.objects.create(
            membre=self.membre_bob, montant=10000,
            date_echeance=date(2026, 1, 15), statut='payee',
        )
        reponse = self.client_alice.post(f'/api/tontines/{self.tontine.id}/tour-suivant/')
        self.assertEqual(reponse.status_code, 200, reponse.content)
        self.tour.refresh_from_db()
        self.assertIsNotNone(self.tour.date_effective)


class PerformanceTests(BaseAPITestCase):
    def test_liste_tontines_sans_n_plus_un(self):
        """Régression : `nombre_membres` déclenchait un COUNT par tontine."""
        alice = self.creer_utilisateur('0700000001', prenom='Alice')
        client = self.authentifier(alice)

        for i in range(15):
            tontine = Tontine.objects.create(
                nom=f'T{i}', frequence='mensuel',
                date_debut=date(2026, 1, 1), createur=alice,
            )
            MembreTontine.objects.create(utilisateur=alice, tontine=tontine)

        with self.assertNumQueries(3):
            # 1) COUNT de pagination, 2) la page annotée, 3) le JWT -> utilisateur
            reponse = client.get('/api/tontines/')
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(len(self.resultats(reponse)), 15)
