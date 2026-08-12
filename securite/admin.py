from django.contrib import admin

from .models import LogAudit, ParametreSysteme, ReinitialisationMotdepasse, Session


@admin.register(LogAudit)
class LogAuditAdmin(admin.ModelAdmin):
    list_display = ['date_action', 'action', 'table_concernee', 'utilisateur', 'adresse_ip']
    list_filter = ['action', 'table_concernee']
    search_fields = ['action', 'table_concernee']
    list_select_related = ['utilisateur']
    # La piste d'audit est en lecture seule, y compris pour un administrateur :
    # une trace modifiable n'a aucune valeur probante.
    readonly_fields = [f.name for f in LogAudit._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ['id', 'utilisateur', 'appareil', 'adresse_ip', 'date_connexion', 'date_expiration']
    list_select_related = ['utilisateur']
    readonly_fields = ['token_hash', 'date_connexion']


@admin.register(ReinitialisationMotdepasse)
class ReinitialisationMotdepasseAdmin(admin.ModelAdmin):
    list_display = ['id', 'utilisateur', 'utilise', 'tentatives', 'expiration', 'date_creation']
    list_filter = ['utilise']
    # Le hachage n'est jamais éditable : le rendre modifiable rouvrirait un
    # chemin d'injection de code de réinitialisation.
    readonly_fields = ['code_hash', 'date_creation']


@admin.register(ParametreSysteme)
class ParametreSystemeAdmin(admin.ModelAdmin):
    list_display = ['cle', 'valeur']
    search_fields = ['cle']
