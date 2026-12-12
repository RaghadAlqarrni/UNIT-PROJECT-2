import re
from datetime import date
from decimal import Decimal

from django import forms

from .services import luhn_valid


class DepositForm(forms.Form):
    """Validates a simulated card top-up. Nothing from this form is stored except
    the amount and the card's last four digits."""

    card_number = forms.CharField(max_length=23)
    card_name = forms.CharField(max_length=100)
    expiry_date = forms.CharField(max_length=5, help_text="MM/YY")
    cvv = forms.CharField(max_length=4)
    amount = forms.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("1"), max_value=Decimal("100000")
    )

    def clean_card_number(self):
        number = re.sub(r"[\s-]", "", self.cleaned_data["card_number"])
        if not number.isdigit() or not luhn_valid(number):
            raise forms.ValidationError("Enter a valid card number.")
        return number

    def clean_expiry_date(self):
        value = self.cleaned_data["expiry_date"].strip()
        match = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", value)
        if not match:
            raise forms.ValidationError("Use the format MM/YY.")
        month, year = int(match.group(1)), 2000 + int(match.group(2))
        today = date.today()
        if (year, month) < (today.year, today.month):
            raise forms.ValidationError("This card has expired.")
        return value

    def clean_cvv(self):
        cvv = self.cleaned_data["cvv"].strip()
        if not re.fullmatch(r"\d{3,4}", cvv):
            raise forms.ValidationError("CVV must be 3 or 4 digits.")
        return cvv
