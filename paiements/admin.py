from django.contrib import admin

from .models import Transaction


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ['reference', 'utilisateur', 'montant', 'operateur', 'statut', 'date_transaction']
    list_filter = ['operateur', 'statut']
    search_fields = ['reference']
    list_select_related = ['utilisateur']
    readonly_fields = ['reference', 'date_transaction']
