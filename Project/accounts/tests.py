from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from wallet.models import Payment
from .models import BusinessProfile, Investment, InvestorProfile, Notification


def make_project(owner_name="founder", user=None, **overrides):
    owner = user or User.objects.create_user(owner_name, f"{owner_name}@ex.com", "pass-12345-ok")
    data = dict(
        user=owner,
        project_name="Test Project",
        description="A test project",
        funding_required=Decimal("10000"),
        amount_raised=Decimal("0"),
        status="open",
        is_approved=True,
    )
    data.update(overrides)
    return BusinessProfile.objects.create(**data)


class InvestFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("inv", "inv@ex.com", "pass-12345-ok")
        self.investor = InvestorProfile.objects.create(user=self.user)
        self.project = make_project()
        self.client.login(username="inv", password="pass-12345-ok")
        self.url = reverse("accounts:invest_in_project", args=[self.project.id])

    def deposit(self, amount):
        Payment.objects.create(user=self.user, card_last4="1111", amount=Decimal(amount), is_successful=True)

    def test_successful_investment_updates_project_wallet_and_sends_contract(self):
        self.deposit("5000")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(self.url, {"amount": "2000"})
        self.assertRedirects(response, reverse("accounts:investor_dashboard"))
        self.project.refresh_from_db()
        self.assertEqual(self.project.amount_raised, Decimal("2000"))
        self.assertEqual(Investment.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].attachments[0][0], "investment_contract.pdf")
        self.assertTrue(Notification.objects.filter(user=self.project.user).exists())

    def test_balance_counts_previous_investments(self):
        """The old code compared against total deposits only, so money could be spent twice."""
        self.deposit("3000")
        self.client.post(self.url, {"amount": "3000"})
        self.client.post(self.url, {"amount": "3000"})
        self.assertEqual(Investment.objects.count(), 1)
        self.project.refresh_from_db()
        self.assertEqual(self.project.amount_raised, Decimal("3000"))

    def test_cannot_overfund_project(self):
        self.deposit("50000")
        self.client.post(self.url, {"amount": "12000"})
        self.assertEqual(Investment.objects.count(), 0)

    def test_project_marked_funded_when_goal_reached(self):
        self.deposit("10000")
        self.client.post(self.url, {"amount": "10000"})
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, "funded")

    def test_rejects_amounts_below_minimum(self):
        self.deposit("5000")
        for amount in ("-500", "0", "50"):
            self.client.post(self.url, {"amount": amount})
        self.assertEqual(Investment.objects.count(), 0)

    def test_unapproved_project_is_hidden(self):
        hidden = make_project("other", is_approved=False)
        response = self.client.get(reverse("accounts:invest_in_project", args=[hidden.id]))
        self.assertEqual(response.status_code, 404)

    def test_email_failure_does_not_break_investment(self):
        self.deposit("5000")
        with self.settings(EMAIL_BACKEND="accounts.tests.BrokenEmailBackend"):
            with self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(self.url, {"amount": "1000"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Investment.objects.count(), 1)


class BrokenEmailBackend:
    def __init__(self, *args, **kwargs):
        pass

    def send_messages(self, messages):
        raise ConnectionError("SMTP is down")


class SignupTests(TestCase):
    def test_weak_password_is_rejected(self):
        self.client.post(reverse("accounts:sign_up"), {
            "user_type": "investor", "username": "weak", "email": "w@ex.com",
            "password1": "123", "password2": "123",
        })
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_business_signup_validates_numbers(self):
        self.client.post(reverse("accounts:sign_up"), {
            "user_type": "business", "username": "biz", "email": "b@ex.com",
            "password1": "Strong-pass-2026", "password2": "Strong-pass-2026",
            "project_name": "X", "description": "Y", "funding_required": "-10", "sector": "Tech",
        })
        self.assertFalse(User.objects.filter(username="biz").exists())


class SignInRedirectTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        User.objects.create_user("u", "u@ex.com", "pass-12345-ok")

    def test_next_is_followed_when_safe(self):
        response = self.client.post(reverse("accounts:sign_in") + "?next=/payment/wallet/", {"username": "u", "password": "pass-12345-ok"})
        self.assertRedirects(response, "/payment/wallet/", fetch_redirect_response=False)

    def test_external_next_is_ignored(self):
        response = self.client.post(reverse("accounts:sign_in") + "?next=https://evil.example/", {"username": "u", "password": "pass-12345-ok"})
        self.assertRedirects(response, reverse("app_main:main_view"), fetch_redirect_response=False)


class EditProjectTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("own", "own@ex.com", "pass-12345-ok")
        self.project = make_project("founderx", user=self.owner)
        self.client.login(username="own", password="pass-12345-ok")

    def post(self, **changes):
        data = {"project_name": "Renamed", "company_name": "", "sector": "Tech", "business_location": "Jeddah",
                "description": "New text", "revenue_model": "", "projected_revenue": "", "start_date": "2026-01-01",
                "funding_required": "99999999", "equity_offered": "50", "expected_roi": "300"}
        data.update(changes)
        return self.client.post(reverse("accounts:edit_project"), data)

    def test_financial_terms_are_locked_after_approval(self):
        self.post()
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_name, "Renamed")
        self.assertEqual(self.project.funding_required, Decimal("10000"))

    def test_pending_project_can_change_terms(self):
        self.project.is_approved = False
        self.project.save()
        self.post(funding_required="20000")
        self.project.refresh_from_db()
        self.assertEqual(self.project.funding_required, Decimal("20000"))

    def test_investors_have_no_edit_page(self):
        investor = User.objects.create_user("i2", "i2@ex.com", "pass-12345-ok")
        InvestorProfile.objects.create(user=investor)
        self.client.login(username="i2", password="pass-12345-ok")
        self.assertEqual(self.client.get(reverse("accounts:edit_project")).status_code, 302)
