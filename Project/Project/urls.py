from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

from app_main.views import custom_404_view

handler404 = custom_404_view

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("", include("app_main.urls")),
    path("business/", include("app_business.urls")),
    path("accounts/", include("accounts.urls")),
    path("payment/", include("wallet.urls")),
    path("ai/", include("ai_analyst.urls")),
]

# Uploaded files: Django serves them in development, or in a small demo
# deployment when SERVE_MEDIA is on. A real deployment would use object storage.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.SERVE_MEDIA:
    urlpatterns += [re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT})]
