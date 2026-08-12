from django.contrib import admin

from .models import MembreTontine, TourBeneficiaire, Tontine


@admin.register(Tontine)
class TontineAdmin(admin.ModelAdmin):
    list_display = ['id', 'nom', 'frequence', 'statut', 'date_debut', 'createur']
    list_filter = ['statut', 'frequence']
    search_fields = ['nom']
    list_select_related = ['createur']


@admin.register(MembreTontine)
class MembreTontineAdmin(admin.ModelAdmin):
    list_display = ['id', 'utilisateur', 'tontine', 'statut']
    list_filter = ['statut']
    list_select_related = ['utilisateur', 'tontine']


@admin.register(TourBeneficiaire)
class TourBeneficiaireAdmin(admin.ModelAdmin):
    list_display = ['id', 'tontine', 'membre', 'ordre', 'date_prevue', 'date_effective']
    list_select_related = ['tontine', 'membre__utilisateur']
