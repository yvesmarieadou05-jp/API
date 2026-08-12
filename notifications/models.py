from django.conf import settings
from django.db import models


class Notification(models.Model):
    TYPE_CHOICES = [
        ('info', 'Info'),
        ('alerte', 'Alerte'),
        ('rappel', 'Rappel'),
        ('succes', 'Succès'),
    ]

    utilisateur = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications'
    )
    titre = models.CharField(max_length=200)
    message = models.TextField()
    type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='info')
    lu = models.BooleanField(default=False, db_index=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'notifications'
        ordering = ['-date_creation']
        # Index composite : la requête « mes notifications, les plus récentes
        # d'abord » est le seul accès à cette table côté API.
        indexes = [models.Index(fields=['utilisateur', '-date_creation'])]

    def __str__(self):
        return self.titre
