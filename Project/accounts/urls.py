from django.urls import path
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

from . import views

app_name = 'accounts'

urlpatterns = [
    path('signup/', views.signup_view, name='sign_up'),
    path('signin/', views.sign_in, name='sign_in'),
    path('logout/', views.sign_out, name='logout'),
    path('password/change/', views.change_password, name='change_password'),
    path('password/reset/', views.ThrottledPasswordResetView.as_view(), name='password_reset'),
    path('password/reset/sent/', auth_views.PasswordResetDoneView.as_view(
        template_name='accounts/password_reset_done.html'), name='password_reset_done'),
    path('password/reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='accounts/password_reset_confirm.html',
        success_url=reverse_lazy('accounts:password_reset_complete')), name='password_reset_confirm'),
    path('password/reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='accounts/password_reset_complete.html'), name='password_reset_complete'),

  
    path('profile/', views.profile, name='profile'),


 
    path('investor/dashboard/', views.investor_dashboard, name='investor_dashboard'),
    path('business/dashboard/', views.business_profile_view, name='business_dashboard'),
    path('business/project/edit/', views.edit_project_view, name='edit_project'),

  
    path('invest/<int:project_id>/', views.invest_in_project, name='invest_in_project'),
]
