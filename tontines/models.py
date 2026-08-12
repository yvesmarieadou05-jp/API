from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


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
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='en_cours', db_index=True)
    createur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tontines_creees',
        null=True, blank=True
    )

    class Meta:
        db_table = 'tontines'
        ordering = ['-id']

    def __str__(self):
        return self.nom

    def clean(self):
        if self.date_fin and self.date_debut and self.date_fin < self.date_debut:
            raise ValidationError(
                {'date_fin': "La date de fin ne peut pas précéder la date de début."}
            )


class MembreTontine(models.Model):
    STATUT_CHOICES = [
        ('actif', 'Actif'),
        ('inactif', 'Inactif'),
        ('exclu', 'Exclu'),
    ]

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='adhesions'
    )
    tontine = models.ForeignKey(Tontine, on_delete=models.CASCADE, related_name='membres')
    statut = models.CharField(max_length=20, choices=STATUT_CHOICES, default='actif', db_index=True)

    class Meta:
        db_table = 'membres_tontines'
        unique_together = (('utilisateur', 'tontine'),)

    def __str__(self):
        return f"{self.utilisateur} dans {self.tontine}"


class TourBeneficiaire(models.Model):
    tontine = models.ForeignKey(Tontine, on_delete=models.CASCADE, related_name='tours')
    membre = models.ForeignKey(MembreTontine, on_delete=models.CASCADE, related_name='tours')
    ordre = models.IntegerField(validators=[MinValueValidator(1)])
    date_prevue = models.DateField()
    date_effective = models.DateField(blank=True, null=True)

    class Meta:
        db_table = 'tours_beneficiaires'
        ordering = ['ordre']
        # Deux tours ne peuvent plus porter le même rang dans une tontine, ni un
        # même membre être bénéficiaire deux fois : sans ces contraintes, l'ordre
        # de distribution devenait ambigu et un membre pouvait être servi deux fois.
        constraints = [
            models.UniqueConstraint(fields=['tontine', 'ordre'], name='unicite_ordre_par_tontine'),
            models.UniqueConstraint(fields=['tontine', 'membre'], name='unicite_membre_par_tontine'),
        ]

    def __str__(self):
        return f"Tour {self.ordre} - {self.tontine}"

    def clean(self):
        if self.membre_id and self.tontine_id and self.membre.tontine_id != self.tontine_id:
            raise ValidationError(
                {'membre': "Ce membre n'appartient pas à la tontine indiquée."}
            )
