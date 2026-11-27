"""Top-level URL configuration for CampusCart."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from accounts.urls import auth_urlpatterns

admin.site.site_header = "CampusCart administration"
admin.site.site_title = "CampusCart admin"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include(auth_urlpatterns)),
    path("accounts/", include("accounts.urls")),
    path("notifications/", include("notifications.urls")),
    path("", include("vendors.urls")),
    path("", include("catalog.urls")),
    path("", include("payments.urls")),
    path("", include("orders.urls")),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
