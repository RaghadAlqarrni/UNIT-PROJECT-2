from django.contrib import admin

from accounts.admin import ReadOnlyAdmin
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(ReadOnlyAdmin):
    list_display = ("id", "user", "amount", "card_last4", "is_successful", "payment_date")
    list_filter = ("is_successful",)
    search_fields = ("user__username",)
