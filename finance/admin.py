from django.contrib import admin

from .models import Cotisation, Paiement, Penalite


@admin.register(Cotisation)
class CotisationAdmin(admin.ModelAdmin):
    list_display = ['id', 'membre', 'montant', 'date_echeance', 'statut']
    list_filter = ['statut']
    list_select_related = ['membre__utilisateur']


@admin.register(Paiement)
class PaiementAdmin(admin.ModelAdmin):
    list_display = ['id', 'reference_transaction', 'cotisation', 'montant', 'statut', 'date_paiement']
    list_filter = ['statut', 'fournisseur_paiement']
    search_fields = ['reference_transaction']
    readonly_fields = ['date_paiement']


@admin.register(Penalite)
class PenaliteAdmin(admin.ModelAdmin):
    list_display = ['id', 'membre', 'montant', 'date_penalite']
    list_select_related = ['membre__utilisateur']
