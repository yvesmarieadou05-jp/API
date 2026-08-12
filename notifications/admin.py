from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ['id', 'utilisateur', 'titre', 'type', 'lu', 'date_creation']
    list_filter = ['type', 'lu']
    search_fields = ['titre']
    list_select_related = ['utilisateur']
