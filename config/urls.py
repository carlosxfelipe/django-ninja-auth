from core.views import health_check
from django.contrib import admin
from django.urls import include, path

from config.api import api

urlpatterns = [
    path("admin/", admin.site.urls),
    path("panel/", include("accounts.panel_urls")),
    path("api/health", health_check, name="health_check"),
    path("api/v1/", api.urls),
]
