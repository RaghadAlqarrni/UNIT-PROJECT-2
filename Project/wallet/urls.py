from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = 'wallet'

urlpatterns = [
    path('wallet/', views.wallet_view , name='wallet_view'), 
    path('deposit/', views.diposit, name='diposit'),
    path('diposit/', RedirectView.as_view(pattern_name='wallet:diposit', permanent=True)),
   

]