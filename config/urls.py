"""URL configuration for the TradeLedger project."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("apps.analytics.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("trades/", include("apps.journal.urls_trades")),
    path("setups/", include("apps.journal.urls")),
    path("imports/", include("apps.imports.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    # Serve locally stored trade screenshots during development.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
