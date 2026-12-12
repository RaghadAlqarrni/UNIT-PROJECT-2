from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import PasswordResetView
from django.urls import reverse_lazy
from django.contrib.auth import update_session_auth_hash
from django.conf import settings
from django.contrib.auth.models import User
from django.views.decorators.http import require_POST
import logging

from app_main.security import client_ip, hit, is_limited, reset
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import BusinessProfile, Investment, InvestorProfile, Notification
from .forms import InvestmentForm, ProjectEditForm, SignUpForm
from .services import InvestmentError, make_investment, remaining_funding
from wallet.services import available_balance

logger = logging.getLogger('namaa.auth')



def sign_in(request):
    """Sign in with a lockout after repeated failures.

    Failures are counted per username and per IP address, so an attacker can
    neither guess one account's password nor spray many accounts from one IP.
    The error message is the same whether the username exists or not.
    """
    if request.method == 'POST':
        username = (request.POST.get('username') or '').strip()
        password = request.POST.get('password') or ''
        ip = client_ip(request)
        limit, window = settings.LOGIN_FAILURE_LIMIT, settings.LOGIN_LOCKOUT_SECONDS
        if is_limited('login-user', username.lower(), limit=limit) or is_limited('login-ip', ip, limit=limit * 4):
            messages.error(request, 'Too many failed attempts. Please wait 15 minutes and try again.')
            return render(request, 'accounts/signin.html', {'username': username}, status=429)

        user = authenticate(request, username=username, password=password) if username and password else None
        if user:
            reset('login-user', username.lower())
            login(request, user)
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                return redirect(next_url)
            return redirect('app_main:main_view')

        hit('login-user', username.lower(), window=window)
        hit('login-ip', ip, window=window)
        logger.warning('failed sign-in for username=%r from ip=%s', username[:150], ip)
        messages.error(request, 'Invalid username or password.')
        return render(request, 'accounts/signin.html', {'username': username})
    return render(request, 'accounts/signin.html')


@login_required
def change_password(request):
    if request.method == 'POST':
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, 'Your password was successfully updated!')
            return redirect('accounts:profile')
        else:
            messages.error(request, 'Please correct the error below.')
    else:
        form = PasswordChangeForm(request.user)

    return render(request, 'accounts/change_password.html', {'form': form})


@require_POST
def sign_out(request):
    logout(request)
    messages.success(request, 'You have signed out.')
    return redirect('app_main:main_view')


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('accounts:profile')
    initial = {'user_type': request.GET.get('type')} if request.GET.get('type') in ('investor', 'business') else None
    form = SignUpForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user = User.objects.create_user(
                username=data['username'], email=data['email'], password=data['password1'],
                first_name=data['first_name'], last_name=data['last_name'],
            )
            if data['user_type'] == 'investor':
                InvestorProfile.objects.create(
                    user=user,
                    employment_status=data['employment_status'] or 'unemployed',
                    preferred_investment_type=data['preferred_investment_type'] or 'equity',
                    investment_duration=data['investment_duration'] or 'mid',
                    industries_of_interest=data['industries_of_interest'],
                    investment_size=data['investment_size'],
                )
            else:
                BusinessProfile.objects.create(
                    user=user,
                    project_name=data['project_name'],
                    company_name=data['company_name'],
                    founder_name=data['founder_name'] or user.get_full_name(),
                    registration_number=data['registration_number'],
                    business_location=data['business_location'],
                    start_date=data['start_date'] or timezone.localdate(),
                    description=data['description'],
                    sector=data['sector'] or 'Other',
                    funding_required=data['funding_required'],
                    equity_offered=data['equity_offered'] or 0,
                    expected_roi=data['expected_roi'] or 0,
                    revenue_model=data['revenue_model'],
                    projected_revenue=data['projected_revenue'],
                    business_plan=data['business_plan'],
                    pitch_deck=data['pitch_deck'],
                    registration_document=data['registration_document'],
                    project_image=data['project_image'] or 'default.jpg',
                )
        login(request, user)
        if data['user_type'] == 'business':
            messages.success(request, "Welcome to Namaa. Your project was sent to our team for review; it will be listed once approved.")
            return redirect('accounts:business_dashboard')
        messages.success(request, "Welcome to Namaa. Add money to your wallet to start investing.")
        return redirect('app_business:business_detail_view')
    if request.method == 'POST':
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, 'accounts/signup.html', {'form': form})


@login_required
def investor_dashboard(request):
    try:
        investor = InvestorProfile.objects.get(user=request.user)
    except InvestorProfile.DoesNotExist:
        messages.error(request, "You are not registered as an investor.")
        return redirect('app_main:main_view')

    investments = Investment.objects.filter(investor=investor).select_related('project')
    notifications = Notification.objects.filter(user=request.user).order_by('-timestamp')[:5]

    return render(request, 'accounts/Investor_dashboard.html', {
        'investor': investor,
        'investments': investments,
        'notifications': notifications,
        'wallet_balance': available_balance(request.user),
    })


def send_notification(user, message):
    Notification.objects.create(user=user, message=message)

@login_required
def business_profile_view(request):
    profile = BusinessProfile.objects.filter(user=request.user).first()
    if profile is None:
        messages.error(request, "This page is for business accounts.")
        return redirect('app_main:main_view')
    investments = Investment.objects.filter(project=profile).order_by('-created_at')
    return render(request, 'accounts/business_owner_profile.html', {
        'profile': profile,
        'investments': investments[:20],
        'investor_count': investments.values('investor').distinct().count(),
        'notifications': Notification.objects.filter(user=request.user).order_by('-timestamp')[:5],
    })


@login_required
def edit_project_view(request):
    profile = BusinessProfile.objects.filter(user=request.user).first()
    if profile is None:
        messages.error(request, "This page is for business accounts.")
        return redirect('app_main:main_view')
    form = ProjectEditForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == 'POST':
        if form.is_valid():
            form.save()
            messages.success(request, "Your project was updated.")
            return redirect('accounts:business_dashboard')
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, 'accounts/edit_project.html', {'form': form, 'profile': profile})


@login_required
def invest_in_project(request, project_id):
    project = get_object_or_404(BusinessProfile, id=project_id, is_approved=True)

    if not InvestorProfile.objects.filter(user=request.user).exists():
        messages.error(request, "This action is only available for investors.")
        return redirect('accounts:profile')

    form = InvestmentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        try:
            make_investment(request.user, project.id, form.cleaned_data['amount'])
        except InvestmentError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Investment completed successfully. A confirmation was sent to your email.")
            return redirect('accounts:investor_dashboard')

    return render(request, 'accounts/invest.html', {
        'form': form,
        'project': project,
        'remaining': remaining_funding(project),
        'wallet_balance': available_balance(request.user),
        'max_amount': max(min(remaining_funding(project), available_balance(request.user)), 0),
    })


@login_required
def profile(request):
    if hasattr(request.user, 'businessprofile'):
        return redirect('accounts:business_dashboard')
    elif hasattr(request.user, 'investorprofile'):
        return redirect('accounts:investor_dashboard')
    else:
        messages.warning(request, "No profile associated with this user.")
        return redirect('accounts:sign_up')

class ThrottledPasswordResetView(PasswordResetView):
    """Django's password reset, limited to 5 requests per IP per hour so it
    cannot be used to flood someone's inbox. The page never reveals whether
    the email belongs to an account."""

    template_name = 'accounts/password_reset_form.html'
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')

    def post(self, request, *args, **kwargs):
        ip = client_ip(request)
        if is_limited('password-reset', ip, limit=5):
            messages.error(request, 'Too many reset requests. Please try again later.')
            return redirect('accounts:password_reset')
        hit('password-reset', ip, window=3600)
        return super().post(request, *args, **kwargs)
