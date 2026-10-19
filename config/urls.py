from django.conf import settings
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

# Documentation interactive : /api/docs/ (Swagger) et /api/schema/ (OpenAPI brut).
# Active en DEBUG, ou si DJANGO_EXPOSE_API_DOCS=True (voir settings.py).
if settings.API_DOCS_ACTIVEES:
    from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

    urlpatterns += [
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='docs'),
    ]
