import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import BusinessProfile, InvestorProfile

PASSWORD = "pass-12345-ok"
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


def png_bytes():
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "green").save(buffer, "PNG")
    return buffer.getvalue()


class TempMediaMixin:
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.private = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media, PRIVATE_MEDIA_ROOT=self.private)
        self.override.enable()
        cache.clear()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)
        shutil.rmtree(self.private, ignore_errors=True)
        super().tearDown()


def business_post(**overrides):
    data = {
        "user_type": "business", "username": "founder1", "email": "f1@ex.com",
        "password1": "Strong-pass-2026", "password2": "Strong-pass-2026",
        "project_name": "Qahwa", "description": "Coffee", "funding_required": "50000",
        "sector": "Tech",
    }
    data.update(overrides)
    return data


class UploadSecurityTests(TempMediaMixin, TestCase):
    def test_html_renamed_to_pdf_is_rejected(self):
        evil = SimpleUploadedFile("plan.pdf", b"<script>alert(1)</script>", content_type="application/pdf")
        response = self.client.post(reverse("accounts:sign_up"), business_post(business_plan=evil))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="founder1").exists())
        self.assertContains(response, "not a valid PDF")

    def test_non_image_project_image_is_rejected(self):
        fake = SimpleUploadedFile("cover.png", b"<svg onload=alert(1)>", content_type="image/png")
        self.client.post(reverse("accounts:sign_up"), business_post(project_image=fake))
        self.assertFalse(User.objects.filter(username="founder1").exists())

    def test_valid_uploads_are_stored_privately_with_random_names(self):
        plan = SimpleUploadedFile("My Plan.pdf", PDF, content_type="application/pdf")
        cover = SimpleUploadedFile("cover.png", png_bytes(), content_type="image/png")
        self.client.post(reverse("accounts:sign_up"), business_post(business_plan=plan, project_image=cover))
        project = BusinessProfile.objects.get()
        self.assertNotIn("My Plan", project.business_plan.name)
        self.assertTrue(project.business_plan.path.startswith(self.private))
        self.assertTrue(project.project_image.path.startswith(self.media))
        self.assertFalse(project.is_approved)


class DocumentAccessTests(TempMediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user("owner", "o@ex.com", PASSWORD)
        self.project = BusinessProfile.objects.create(
            user=self.owner, project_name="P", description="D", funding_required=Decimal("1000"),
            status="open", is_approved=True,
        )
        for field in ("business_plan", "registration_document"):
            getattr(self.project, field).save("doc.pdf", SimpleUploadedFile("doc.pdf", PDF), save=False)
        self.project.save()
        self.investor = User.objects.create_user("inv", "i@ex.com", PASSWORD)
        InvestorProfile.objects.create(user=self.investor)
        User.objects.create_user("stranger", "s@ex.com", PASSWORD)

    def get(self, kind, username=None):
        self.client.logout()
        if username:
            self.client.login(username=username, password=PASSWORD)
        return self.client.get(reverse("app_business:project_document", args=[self.project.id, kind]))

    def test_access_matrix(self):
        self.assertEqual(self.get("business_plan").status_code, 302)  # signed out -> login
        self.assertEqual(self.get("business_plan", "stranger").status_code, 404)
        self.assertEqual(self.get("business_plan", "inv").status_code, 200)
        self.assertEqual(self.get("registration_document", "inv").status_code, 404)
        self.assertEqual(self.get("registration_document", "owner").status_code, 200)
        self.assertEqual(self.get("settings", "owner").status_code, 404)

    def test_response_is_a_pdf_that_browsers_will_not_sniff(self):
        response = self.get("business_plan", "inv")
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", response["Cache-Control"])

    def test_unapproved_project_documents_hidden_from_investors(self):
        self.project.is_approved = False
        self.project.save()
        self.assertEqual(self.get("business_plan", "inv").status_code, 404)

    def test_private_files_have_no_public_media_url(self):
        response = self.client.get("/media/" + self.project.business_plan.name)
        self.assertEqual(response.status_code, 404)


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("victim", "v@ex.com", PASSWORD)

    def test_lockout_after_five_failures_even_with_right_password(self):
        url = reverse("accounts:sign_in")
        for _ in range(5):
            self.client.post(url, {"username": "victim", "password": "wrong"})
        response = self.client.post(url, {"username": "victim", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_same_message_for_unknown_user(self):
        response = self.client.post(reverse("accounts:sign_in"), {"username": "nobody", "password": "x"})
        self.assertContains(response, "Invalid username or password.")

    def test_logout_requires_post(self):
        self.client.login(username="victim", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()
        User.objects.create_user("forgetful", "me@ex.com", PASSWORD)

    def test_reset_email_is_sent_and_link_works(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "me@ex.com"})
        self.assertEqual(len(mail.outbox), 1)
        link = next(line for line in mail.outbox[0].body.splitlines() if "/password/reset/" in line)
        path = link.split("testserver", 1)[1]
        response = self.client.get(path, follow=True)
        self.assertContains(response, "Choose a new password")

    def test_unknown_email_looks_the_same(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "nobody@ex.com"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_requests_are_rate_limited(self):
        for _ in range(6):
            self.client.post(reverse("accounts:password_reset"), {"email": "me@ex.com"})
        self.assertEqual(len(mail.outbox), 5)


class HeadersAndContactTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_security_headers(self):
        response = self.client.get("/")
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertNotIn("'unsafe-inline'", response["Content-Security-Policy"].split("script-src")[1].split(";")[0])
        self.assertEqual(response["X-Frame-Options"], "DENY")

    def test_contact_form_is_rate_limited(self):
        data = {"full_name": "A", "email": "a@ex.com", "subject": "S", "message": "M"}
        for _ in range(5):
            self.client.post(reverse("app_main:contact"), data)
        self.assertEqual(self.client.post(reverse("app_main:contact"), data).status_code, 429)


class SeedDemoTests(TestCase):
    @override_settings(DEBUG=False)
    def test_refuses_on_production_without_flag(self):
        with self.assertRaises(CommandError):
            call_command("seed_demo")
