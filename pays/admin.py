from django.contrib import admin

from .models import Pays


@admin.register(Pays)
class PaysAdmin(admin.ModelAdmin):
    list_display = ['nom', 'code_iso', 'indicatif_telephone', 'devise', 'zone_mobile_money']
    list_filter = ['zone_mobile_money', 'devise']
    search_fields = ['nom', 'code_iso']
