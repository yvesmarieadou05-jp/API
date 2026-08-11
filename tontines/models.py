from django.db import models
from django.conf import settings


class Tontine(models.Model):
    FREQUENCE_CHOICES = [
        ('hebdomadaire', 'Hebdomadaire'),
        ('mensuel', 'Mensuel'),
        ('trimestriel', 'Trimestriel'),
    ]
    STATUT_CHOICES = [
        ('en_cours', 'En cours'),
        ('terminee', 'Terminée'),
        ('suspendue', 'Suspendue'),
    ]

    nom = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    frequence = models.CharField(max_length=20, choices=FREQUENCE_CHOICES)
    date_debut = models.DateField()
    date_fin = models.DateField(blank=True, null=True)
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_cours')
    createur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tontines_creees',
        null=True, blank=True
    )

    class Meta:
        db_table = 'tontines'

    def __str__(self):
        return self.nom


class MembreTontine(models.Model):
    STATUT_CHOICES = [
        ('actif', 'Actif'),
        ('inactif', 'Inactif'),
        ('exclu', 'Exclu'),
    ]

    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='adhesions')
    tontine = models.ForeignKey(Tontine, on_delete=models.CASCADE, related_name='membres')
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='actif')

    class Meta:
        db_table = 'membres_tontines'
        unique_together = (('utilisateur', 'tontine'),)

    def __str__(self):
        return f"{self.utilisateur} dans {self.tontine}"


class TourBeneficiaire(models.Model):
    tontine = models.ForeignKey(Tontine, on_delete=models.CASCADE, related_name='tours')
    membre = models.ForeignKey(MembreTontine, on_delete=models.CASCADE, related_name='tours')
    ordre = models.IntegerField()
    date_prevue = models.DateField()
    date_effective = models.DateField(blank=True, null=True)

    class Meta:
        db_table = 'tours_beneficiaires'
        ordering = ['ordre']

    def __str__(self):
        return f"Tour {self.ordre} - {self.tontine}"
