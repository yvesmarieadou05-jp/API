from django.db import models

from core.validators import valider_montant_positif
from tontines.models import MembreTontine


class Cotisation(models.Model):
    STATUT_CHOICES = [
        ('en_attente', 'En attente'),
        ('payee', 'Payée'),
        ('en_retard', 'En retard'),
    ]

    membre = models.ForeignKey(
        MembreTontine, on_delete=models.CASCADE, related_name='cotisations'
    )
    # Sans validateur, l'API acceptait des montants négatifs : une cotisation de
    # -10 000 F créditait mécaniquement le membre.
    montant = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[valider_montant_positif]
    )
    date_echeance = models.DateField(db_index=True)
    statut = models.CharField(
        max_length=20, choices=STATUT_CHOICES, default='en_attente', db_index=True
    )

    class Meta:
        db_table = 'cotisations'
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(montant__gt=0), name='cotisation_montant_positif'
            ),
        ]

    def __str__(self):
        return f"Cotisation {self.id} - {self.membre}"

    @property
    def total_regle(self):
        """Somme des paiements aboutis, base de la clôture de la cotisation."""
        from django.db.models import Sum

        return self.paiements.filter(statut='succes').aggregate(
            total=Sum('montant')
        )['total'] or 0


class Paiement(models.Model):
    STATUT_CHOICES = [
        ('succes', 'Succès'),
        ('echec', 'Échec'),
        ('en_cours', 'En cours'),
    ]

    cotisation = models.ForeignKey(
        Cotisation, on_delete=models.PROTECT, related_name='paiements'
    )
    montant = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[valider_montant_positif]
    )
    reference_transaction = models.CharField(max_length=100, unique=True, blank=True, null=True)
    fournisseur_paiement = models.CharField(max_length=100, blank=True, null=True)
    date_paiement = models.DateTimeField(auto_now_add=True)
    statut = models.CharField(
        max_length=20, choices=STATUT_CHOICES, default='en_cours', db_index=True
    )

    class Meta:
        db_table = 'paiements'
        ordering = ['-date_paiement']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(montant__gt=0), name='paiement_montant_positif'
            ),
        ]

    def __str__(self):
        return f"Paiement {self.reference_transaction or self.id}"


class Penalite(models.Model):
    membre = models.ForeignKey(
        MembreTontine, on_delete=models.CASCADE, related_name='penalites'
    )
    montant = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[valider_montant_positif]
    )
    motif = models.TextField(blank=True, null=True)
    date_penalite = models.DateField(auto_now_add=True)

    class Meta:
        db_table = 'penalites'
        ordering = ['-id']
        constraints = [
            models.CheckConstraint(
                condition=models.Q(montant__gt=0), name='penalite_montant_positif'
            ),
        ]

    def __str__(self):
        return f"Pénalité {self.montant} - {self.membre}"
