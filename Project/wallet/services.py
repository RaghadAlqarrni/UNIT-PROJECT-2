from decimal import Decimal

from django.db.models import Sum

from accounts.models import Investment
from .models import Payment


def total_deposits(user) -> Decimal:
    total = Payment.objects.filter(user=user, is_successful=True).aggregate(s=Sum("amount"))["s"]
    return total or Decimal("0")


def total_invested(user) -> Decimal:
    total = Investment.objects.filter(investor__user=user).aggregate(s=Sum("amount"))["s"]
    return total or Decimal("0")


def available_balance(user) -> Decimal:
    """Money the user can still invest: successful deposits minus past investments."""
    return total_deposits(user) - total_invested(user)


def luhn_valid(card_number: str) -> bool:
    digits = [int(d) for d in card_number if d.isdigit()]
    if len(digits) < 12 or len(digits) > 19:
        return False
    checksum = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0
