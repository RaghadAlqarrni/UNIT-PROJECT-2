from django.urls import path

from . import views

app_name = "app_main"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("opportunities/", views.OpportunityListView.as_view(), name="opportunity_list"),
    path(
        "opportunities/<slug:slug>/",
        views.OpportunityDetailView.as_view(),
        name="opportunity_detail",
    ),
    path("contact/", views.ContactView.as_view(), name="contact"),
    path("about/", views.AboutView.as_view(), name="about"),
]
