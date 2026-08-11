from django.db import models
from django.conf import settings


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

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='transactions')
    montant = models.DecimalField(max_digits=15, decimal_places=2)
    operateur = models.CharField(max_length=20, choices=OPERATEUR_CHOICES)
    reference = models.CharField(max_length=100, unique=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_cours')
    date_transaction = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'transactions'
        ordering = ['-date_transaction']

    def __str__(self):
        return self.reference
