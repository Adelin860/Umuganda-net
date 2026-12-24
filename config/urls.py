from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("control/agencies/", include("agencies.urls")),
    path("control/", include("dashboard.urls")),
    path("agency/", include("portal.urls")),
    path("", include("reports.urls")),
    path("", include("collection.urls")),
    path("api/v1/", include("api.urls")),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)