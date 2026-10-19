"""Contrat commun à tous les opérateurs.

Chaque module d'opérateur (wave.py, mtn.py, orange.py...) expose :
    creer_session(*, montant, reference) -> {"id": str, "url": str}
et lève ProviderErreur en cas d'échec.
"""


class ProviderErreur(Exception):
    """Échec d'appel à un opérateur de paiement."""
__all__ = ["PROVIDERS", "ProviderErreur"]