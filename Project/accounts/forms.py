from decimal import Decimal

from django import forms

from .models import Investment


class InvestmentForm(forms.ModelForm):
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("100"),
        widget=forms.NumberInput(attrs={"class": "form-control form-control-lg", "step": "100", "min": "100"}),
        help_text="Minimum investment is 100 SAR.",
    )

    class Meta:
        model = Investment
        fields = ["amount"]
