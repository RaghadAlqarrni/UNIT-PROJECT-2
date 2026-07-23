"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # Provides set_language, used by the navbar's Arabic/English switcher.
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("app_main.urls")),
]

if settings.DEBUG:
    # Django's runserver serves STATIC_URL automatically, but not MEDIA_URL.
    # In production the web server or object store handles both.
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
