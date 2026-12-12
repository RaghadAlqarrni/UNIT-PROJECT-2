from django.urls import path

from . import views

app_name = "ai_analyst"

urlpatterns = [
    path("analyze/<int:project_id>/", views.analyze_view, name="analyze"),
]
