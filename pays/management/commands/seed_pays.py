"""Remplissage du référentiel pays.

Usage : python manage.py seed_pays

L'ancien `pays/seed_pays.py` utilisait un import relatif (`from .models import
Pays`) tout en documentant une exécution via `manage.py shell < seed_pays.py` :
ce mode d'exécution n'a pas de contexte de paquet, l'import échouait donc
systématiquement. Une commande de gestion résout le problème et rend
l'opération idempotente et rejouable en production.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from pays.models import Pays

PAYS_DATA = [
    # --- Zone mobile money active (priorité actuelle) ---
    {"nom": "Côte d'Ivoire", "code_iso": "CI", "indicatif_telephone": "+225", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Sénégal",       "code_iso": "SN", "indicatif_telephone": "+221", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Mali",          "code_iso": "ML", "indicatif_telephone": "+223", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Burkina Faso",  "code_iso": "BF", "indicatif_telephone": "+226", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Bénin",         "code_iso": "BJ", "indicatif_telephone": "+229", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Togo",          "code_iso": "TG", "indicatif_telephone": "+228", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Niger",         "code_iso": "NE", "indicatif_telephone": "+227", "langue_principale": "fr", "devise": "XOF", "zone_mobile_money": True},
    {"nom": "Guinée",        "code_iso": "GN", "indicatif_telephone": "+224", "langue_principale": "fr", "devise": "GNF", "zone_mobile_money": True},
    {"nom": "Ghana",         "code_iso": "GH", "indicatif_telephone": "+233", "langue_principale": "en", "devise": "GHS", "zone_mobile_money": True},
    {"nom": "Nigeria",       "code_iso": "NG", "indicatif_telephone": "+234", "langue_principale": "en", "devise": "NGN", "zone_mobile_money": True},
    {"nom": "Cameroun",      "code_iso": "CM", "indicatif_telephone": "+237", "langue_principale": "fr", "devise": "XAF", "zone_mobile_money": True},

    # --- Hors zone mobile money (paiement classique uniquement) ---
    {"nom": "France",        "code_iso": "FR", "indicatif_telephone": "+33",  "langue_principale": "fr", "devise": "EUR", "zone_mobile_money": False},
    {"nom": "États-Unis",    "code_iso": "US", "indicatif_telephone": "+1",   "langue_principale": "en", "devise": "USD", "zone_mobile_money": False},
    {"nom": "Canada",        "code_iso": "CA", "indicatif_telephone": "+1",   "langue_principale": "en", "devise": "CAD", "zone_mobile_money": False},
    {"nom": "Belgique",      "code_iso": "BE", "indicatif_telephone": "+32",  "langue_principale": "fr", "devise": "EUR", "zone_mobile_money": False},
]


class Command(BaseCommand):
    help = "Insère ou met à jour le référentiel des pays (idempotent)."

    @transaction.atomic
    def handle(self, *args, **options):
        crees = mis_a_jour = 0
        for donnees in PAYS_DATA:
            _, cree = Pays.objects.update_or_create(
                code_iso=donnees['code_iso'], defaults=donnees
            )
            crees += int(cree)
            mis_a_jour += int(not cree)

        self.stdout.write(self.style.SUCCESS(
            f"Référentiel pays synchronisé : {crees} créé(s), {mis_a_jour} mis à jour."
        ))
