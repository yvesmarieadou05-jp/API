"""Permissions métier FoloPay.

L'API d'origine se contentait de `IsAuthenticated` : tout porteur d'un JWT valide
pouvait lire, modifier et supprimer les données de n'importe quel autre membre
(Broken Object Level Authorization, OWASP API1:2023). Les classes ci-dessous
rétablissent le cloisonnement par tontine et par propriétaire.
"""
from rest_framework import permissions


def _est_admin(utilisateur):
    return bool(utilisateur and utilisateur.is_authenticated and utilisateur.is_staff)


class EstCreateurDeLaTontine(permissions.BasePermission):
    """Écriture réservée au créateur de la tontine (ou au staff)."""

    message = "Seul le créateur de la tontine peut effectuer cette action."

    def has_object_permission(self, request, view, obj):
        if _est_admin(request.user):
            return True
        tontine = obj if hasattr(obj, 'createur') else getattr(obj, 'tontine', None)
        return tontine is not None and tontine.createur_id == request.user.id


class LectureMembreEcritureCreateur(permissions.BasePermission):
    """Les membres lisent, seul le créateur écrit.

    Appliquée aux tontines et à tous les objets qui en dépendent (membres, tours,
    cotisations, pénalités).
    """

    message = "Vous n'avez pas les droits sur cette tontine."

    def has_object_permission(self, request, view, obj):
        if _est_admin(request.user):
            return True

        tontine = obj if hasattr(obj, 'createur') else getattr(obj, 'tontine', None)
        if tontine is None:
            membre = getattr(obj, 'membre', None)
            tontine = getattr(membre, 'tontine', None)
        if tontine is None:
            return False

        if request.method in permissions.SAFE_METHODS:
            return (
                tontine.createur_id == request.user.id
                or tontine.membres.filter(utilisateur=request.user).exists()
            )
        return tontine.createur_id == request.user.id


class EstProprietaire(permissions.BasePermission):
    """L'objet appartient à l'utilisateur connecté (champ `utilisateur`)."""

    message = "Cette ressource ne vous appartient pas."

    def has_object_permission(self, request, view, obj):
        if _est_admin(request.user):
            return True
        return getattr(obj, 'utilisateur_id', None) == request.user.id


class EstCompteActif(permissions.BasePermission):
    """Refuse l'accès aux comptes suspendus ou inactifs.

    `is_active` seul ne suffit pas : le champ métier `statut_compte` doit aussi
    être vérifié, sans quoi une suspension n'a aucun effet réel.
    """

    message = "Votre compte n'est pas actif."

    def has_permission(self, request, view):
        utilisateur = request.user
        if not (utilisateur and utilisateur.is_authenticated):
            return False
        return getattr(utilisateur, 'statut_compte', 'actif') == 'actif'
