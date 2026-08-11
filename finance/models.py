from django.db import models
from tontines.models import MembreTontine


class Cotisation(models.Model):
    STATUT_CHOICES = [
        ('en_attente', 'En attente'),
        ('payee', 'Payée'),
        ('en_retard', 'En retard'),
    ]

    membre = models.ForeignKey(MembreTontine, on_delete=models.CASCADE, related_name='cotisations')
    montant = models.DecimalField(max_digits=15, decimal_places=2)
    date_echeance = models.DateField()
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_attente')

    class Meta:
        db_table = 'cotisations'

    def __str__(self):
        return f"Cotisation {self.id} - {self.membre}"


class Paiement(models.Model):
    STATUT_CHOICES = [
        ('succes', 'Succès'),
        ('echec', 'Échec'),
        ('en_cours', 'En cours'),
    ]

    cotisation = models.ForeignKey(Cotisation, on_delete=models.CASCADE, related_name='paiements')
    montant = models.DecimalField(max_digits=15, decimal_places=2)
    reference_transaction = models.CharField(max_length=100, unique=True, blank=True, null=True)
    fournisseur_paiement = models.CharField(max_length=100, blank=True, null=True)
    date_paiement = models.DateTimeField(auto_now_add=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_cours')

    class Meta:
        db_table = 'paiements'

    def __str__(self):
        return f"Paiement {self.reference_transaction or self.id}"


class Penalite(models.Model):
    membre = models.ForeignKey(MembreTontine, on_delete=models.CASCADE, related_name='penalites')
    montant = models.DecimalField(max_digits=15, decimal_places=2)
    motif = models.TextField(blank=True, null=True)
    date_penalite = models.DateField(auto_now_add=True)

    class Meta:
        db_table = 'penalites'

    def __str__(self):
        return f"Pénalité {self.montant} - {self.membre}"
