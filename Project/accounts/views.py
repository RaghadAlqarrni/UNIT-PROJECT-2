from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.utils.http import url_has_allowed_host_and_scheme
from django.core.exceptions import ValidationError
from decimal import Decimal, InvalidOperation

from .models import BusinessProfile, Investment, InvestorProfile, Notification
from .forms import InvestmentForm
from .services import InvestmentError, make_investment, remaining_funding
from wallet.services import available_balance



def sign_in(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        user = authenticate(username=username, password=password)
        if user:
            login(request, user)
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect('app_main:main_view')
        else:
            messages.error(request, 'Invalid username or password')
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


def sign_out(request):
    logout(request)
    return redirect('app_main:main_view')


def signup_view(request):
    if request.method == 'POST':
        user_type = request.POST.get('user_type')
        username = request.POST.get('username')
        email = request.POST.get('email')
        password1 = request.POST.get('password1')
        password2 = request.POST.get('password2')

        if password1 != password2:
            messages.error(request, "Passwords do not match.")
            return redirect('accounts:sign_up')

        if user_type not in ('investor', 'business'):
            messages.error(request, "Please choose whether you are an investor or a business owner.")
            return redirect('accounts:sign_up')

        if not username or User.objects.filter(username=username).exists():
            messages.error(request, "Username already taken.")
            return redirect('accounts:sign_up')

        try:
            validate_password(password1)
        except ValidationError as error:
            for problem in error.messages:
                messages.error(request, problem)
            return redirect('accounts:sign_up')

        if user_type == 'business':
            try:
                funding_required = Decimal(request.POST.get('funding_required') or '0')
                equity_offered = float(request.POST.get('equity_offered') or 0)
                expected_roi = float(request.POST.get('expected_roi') or 0)
            except (InvalidOperation, ValueError):
                messages.error(request, "Funding, equity and ROI must be numbers.")
                return redirect('accounts:sign_up')
            if funding_required <= 0 or not (0 <= equity_offered <= 100) or expected_roi < 0:
                messages.error(request, "Funding must be above zero and equity between 0 and 100%.")
                return redirect('accounts:sign_up')

        user = User.objects.create_user(username=username, email=email, password=password1)
        user.save()

        if user_type == 'investor':
            profile = InvestorProfile.objects.create(
                user=user,
                roi=0.0,
                level='Newbie',
                employment_status=request.POST.get('employment_status'),
                preferred_investment_type=request.POST.get('preferred_investment_type'),
                investment_duration=request.POST.get('investment_duration'),
                industries_of_interest=request.POST.get('industries_of_interest'),
                investment_size=request.POST.get('investment_size'),
            )
            profile.save()
        elif user_type == 'business':
            profile = BusinessProfile.objects.create(
                user=user,
                project_name=request.POST.get('project_name'),
                company_name=request.POST.get('company_name'),
                founder_name=request.POST.get('founder_name'),
                registration_number=request.POST.get('registration_number'),
                business_location=request.POST.get('business_location'),
                start_date=request.POST.get('start_date') or None,
                description=request.POST.get('description'),
                sector=request.POST.get('sector_business'),
                funding_required=funding_required,
                equity_offered=equity_offered,
                expected_roi=expected_roi,
                revenue_model=request.POST.get('revenue_model'),
                projected_revenue=request.POST.get('projected_revenue'),
                business_plan=request.FILES.get('business_plan'),
                project_image=request.FILES.get('project_image') or 'default.jpg',
                registration_document=request.FILES.get('registration_document'),
                pitch_deck=request.FILES.get('pitch_deck'),
            )
            profile.save()

        login(request, user)
        return redirect('app_main:main_view')

    return render(request, 'accounts/signup.html')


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
   
    profile = get_object_or_404(BusinessProfile, user=request.user)

    
    funding_percentage = profile.funding_percentage()

    
    return render(request, 'accounts/business_owner_profile.html', {
        'profile': profile,
        'funding_percentage': funding_percentage,
    })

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