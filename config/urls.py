from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("control/agencies/", include("agencies.urls")),
    path("control/", include("dashboard.urls")),
    path("", include("core.urls")),
]