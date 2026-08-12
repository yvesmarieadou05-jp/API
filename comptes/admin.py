from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Role, Utilisateur, UtilisateurRole


@admin.register(Utilisateur)
class UtilisateurAdmin(UserAdmin):
    """Admin adapté à un modèle sans `username` ni `first_name`/`last_name`."""

    ordering = ['id']
    list_display = ['telephone', 'prenom', 'nom', 'email', 'statut_compte', 'is_staff']
    list_filter = ['statut_compte', 'is_staff', 'is_superuser', 'is_active']
    search_fields = ['telephone', 'nom', 'prenom', 'email']
    readonly_fields = ['date_creation', 'last_login']
    fieldsets = (
        (None, {'fields': ('telephone', 'password')}),
        ('Identité', {'fields': ('nom', 'prenom', 'email')}),
        ('Statut', {'fields': ('statut_compte', 'is_active')}),
        ('Permissions', {'fields': ('is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Dates', {'fields': ('date_creation', 'last_login')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('telephone', 'nom', 'prenom', 'email', 'password1', 'password2'),
        }),
    )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ['id', 'nom_role']
    search_fields = ['nom_role']


@admin.register(UtilisateurRole)
class UtilisateurRoleAdmin(admin.ModelAdmin):
    list_display = ['id', 'utilisateur', 'role']
    list_select_related = ['utilisateur', 'role']
