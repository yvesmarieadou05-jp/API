from django.db import models


class Pays(models.Model):
    nom = models.CharField(max_length=100)
    code_iso = models.CharField(max_length=2, unique=True)
    indicatif_telephone = models.CharField(max_length=5)
    langue_principale = models.CharField(max_length=50)
    devise = models.CharField(max_length=10, default='XOF')
    zone_mobile_money = models.BooleanField(default=False)

    class Meta:
        db_table = 'pays'
        ordering = ['nom']

    def __str__(self):
        return f"{self.nom} ({self.indicatif_telephone})"
