"""
URLs principales du projet FoloPay.
Chaque app a son propre fichier urls.py, regroupées ici sous /api/.
"""
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),

    path('api/comptes/', include('comptes.urls')),
    path('api/', include('tontines.urls')),       # /api/tontines/, /api/tours/, ...
    path('api/', include('finance.urls')),        # /api/cotisations/, /api/paiements/, ...
    path('api/', include('notifications.urls')),  # /api/notifications/
    path('api/', include('paiements.urls')),      # /api/transactions/
    path('api/', include('pays.urls')),           # /api/pays/
    path('api/securite/', include('securite.urls')),
]
