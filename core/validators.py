"""Validateurs partagés par toutes les apps FoloPay."""
import re
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.utils.translation import gettext_lazy as _

# Format accepté : national (0700000001) ou international E.164 (+2250700000001).
TELEPHONE_REGEX = r'^\+?[0-9]{8,15}$'

valider_telephone = RegexValidator(
    regex=TELEPHONE_REGEX,
    message=_(
        "Numéro invalide : 8 à 15 chiffres, avec un préfixe international "
        "facultatif (ex. 0700000001 ou +2250700000001)."
    ),
)

# Un montant monétaire est toujours strictement positif dans le domaine métier.
# Le seuil est un Decimal, jamais un float : un float propagé jusqu'au
# sérialiseur DRF introduit une comparaison en virgule flottante sur des sommes
# d'argent.
MONTANT_MINIMUM = Decimal('0.01')

valider_montant_positif = MinValueValidator(
    MONTANT_MINIMUM, message=_("Le montant doit être strictement positif.")
)


def normaliser_telephone(valeur):
    """Supprime espaces, points et tirets pour rendre l'unicité fiable.

    Sans cette normalisation, « 07 00 00 00 01 » et « 0700000001 » créent deux
    comptes distincts alors qu'il s'agit du même abonné.
    """
    if not valeur:
        return valeur
    nettoye = re.sub(r'[\s.\-()]', '', str(valeur))
    if not re.match(TELEPHONE_REGEX, nettoye):
        raise DjangoValidationError(
            _("Numéro invalide : 8 à 15 chiffres, préfixe international facultatif.")
        )
    return nettoye


def parametre_entier(request, nom):
    """Lit un filtre d'identifiant (?membre=12) ; None s'il est absent.

    Passée telle quelle à l'ORM, une valeur non numérique (« ?membre=abc »)
    levait ValueError, donc une erreur HTTP 500.
    """
    from rest_framework.exceptions import ValidationError

    valeur = request.query_params.get(nom)
    if not valeur:
        return None
    if not (valeur.isascii() and valeur.isdigit()):
        raise ValidationError({nom: "Identifiant entier attendu."})
    return int(valeur)
