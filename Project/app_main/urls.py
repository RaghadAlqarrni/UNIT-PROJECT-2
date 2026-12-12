from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = "app_main"

urlpatterns = [

    path('', views.main_view , name='main_view'),
    path('contact/', views.contact , name='contact'),
    path('contect/page/', RedirectView.as_view(pattern_name='app_main:contact', permanent=True)),
    path('about/', views.about_view , name='about_view'),
    path('about/page/', RedirectView.as_view(pattern_name='app_main:about_view', permanent=True)),
    
]