from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render

from accounts.models import Investment
from .forms import DepositForm
from .models import Payment
from .services import available_balance, total_deposits, total_invested


@login_required
def wallet_view(request):
    user = request.user
    context = {
        "wallet_owner": user.get_full_name() or user.username,
        "wallet_balance": available_balance(user),
        "total_deposits": total_deposits(user),
        "total_invested": total_invested(user),
        "payments": Payment.objects.filter(user=user, is_successful=True)[:10],
        "investments": Investment.objects.filter(investor__user=user).select_related("project")[:10],
    }
    return render(request, "wallet/wallet.html", context)


@login_required
def diposit(request):
    form = DepositForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            Payment.objects.create(
                user=request.user,
                card_last4=form.cleaned_data["card_number"][-4:],
                amount=form.cleaned_data["amount"],
                is_successful=True,
            )
            messages.success(request, f"{form.cleaned_data['amount']} SAR was added to your wallet.")
            return redirect("wallet:wallet_view")
        messages.error(request, "Please fix the highlighted fields.")
    return render(request, "wallet/diposit.html", {"form": form})
