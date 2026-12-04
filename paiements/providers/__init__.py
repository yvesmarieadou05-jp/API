"""Registre des fournisseurs de paiement. Pour en ajouter un : créer son module, l'importer ici."""
from . import paydunya
from .base import ProviderErreur

PROVIDERS = {
    "paydunya": paydunya,
}

__all__ = ["PROVIDERS", "ProviderErreur"]
