from django.conf import settings
from django.db import models

from core.validators import valider_montant_positif


class Transaction(models.Model):
    OPERATEUR_CHOICES = [
        ('orange_money', 'Orange Money'),
        ('mtn_money', 'MTN Money'),
        ('wave', 'Wave'),
        ('moov_money', 'Moov Money'),
    ]
    STATUT_CHOICES = [
        ('en_cours', 'En cours'),
        ('succes', 'Succès'),
        ('echec', 'Échec'),
        ('rembourse', 'Remboursé'),
    ]

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='transactions'
    )
    montant = models.DecimalField(
        max_digits=15, decimal_places=2, validators=[valider_montant_positif]
    )
    operateur = models.CharField(max_length=20, choices=OPERATEUR_CHOICES)
    reference = models.CharField(max_length=100, unique=True)
    statut = models.CharField(
        max_length=20, choices=STATUT_CHOICES, default='en_cours', db_index=True
    )
    date_transaction = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'transactions'
        ordering = ['-date_transaction']
        indexes = [models.Index(fields=['utilisateur', '-date_transaction'])]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(montant__gt=0), name='transaction_montant_positif'
            ),
        ]

    def __str__(self):
        return self.reference
