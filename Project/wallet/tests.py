from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Payment
from .services import luhn_valid


class DepositTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("u", "u@ex.com", "pass-12345-ok")
        self.client.login(username="u", password="pass-12345-ok")
        self.url = reverse("wallet:diposit")
        self.valid = {"card_number": "4111 1111 1111 1111", "card_name": "Test", "expiry_date": "12/39", "cvv": "123", "amount": "500"}

    def test_valid_deposit_keeps_only_last_four_digits(self):
        self.client.post(self.url, self.valid)
        payment = Payment.objects.get()
        self.assertEqual(payment.card_last4, "1111")
        self.assertEqual(payment.amount, Decimal("500"))
        field_names = {f.name for f in Payment._meta.get_fields()}
        self.assertFalse({"card_number", "cvv", "expiry_date"} & field_names)

    def test_invalid_inputs_are_rejected(self):
        bad_cases = [
            {"card_number": "1234 5678 9012 3456"},
            {"expiry_date": "01/20"},
            {"expiry_date": "13/30"},
            {"cvv": "12"},
            {"amount": "-100"},
            {"amount": "0"},
        ]
        for change in bad_cases:
            self.client.post(self.url, {**self.valid, **change})
        self.assertEqual(Payment.objects.count(), 0)

    def test_wallet_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("wallet:wallet_view"))
        self.assertEqual(response.status_code, 302)


class LuhnTests(TestCase):
    def test_known_numbers(self):
        self.assertTrue(luhn_valid("4111111111111111"))
        self.assertTrue(luhn_valid("5555555555554444"))
        self.assertFalse(luhn_valid("4111111111111112"))
        self.assertFalse(luhn_valid("123"))
