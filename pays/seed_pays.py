# ============================================
# Script de remplissage initial (à lancer une fois)
# Usage : python manage.py shell < seed_pays.py
# ou via une migration de données Django
# ============================================
from .models import Pays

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

    # --- Hors zone mobile money (prêts pour plus tard, paiement classique uniquement) ---
    {"nom": "France",        "code_iso": "FR", "indicatif_telephone": "+33",  "langue_principale": "fr", "devise": "EUR", "zone_mobile_money": False},
    {"nom": "États-Unis",    "code_iso": "US", "indicatif_telephone": "+1",   "langue_principale": "en", "devise": "USD", "zone_mobile_money": False},
    {"nom": "Canada",        "code_iso": "CA", "indicatif_telephone": "+1",   "langue_principale": "en", "devise": "CAD", "zone_mobile_money": False},
    {"nom": "Belgique",      "code_iso": "BE", "indicatif_telephone": "+32",  "langue_principale": "fr", "devise": "EUR", "zone_mobile_money": False},
]

for data in PAYS_DATA:
    Pays.objects.get_or_create(code_iso=data["code_iso"], defaults=data)

print(f"{len(PAYS_DATA)} pays insérés/vérifiés.")
