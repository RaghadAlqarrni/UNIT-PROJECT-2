from django.urls import path
from . import views



app_name = "app_business"

urlpatterns = [
    path('detail/', views.projects_view, name='business_detail_view'),
    path('project/<int:project_id>/', views.business_detail_view, name='project_opp'),
    path('project/<int:project_id>/documents/<str:kind>/', views.project_document, name='project_document'),
      
]