import tempfile
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import BusinessProfile, InvestorProfile
from .models import ProjectAnalysis
from .services import AnalysisError, analyze_project, build_user_message, extract_documents

TOOL_RESULT = {
    "summary": "Coffee subscriptions for offices.",
    "strengths": ["Paying pilot customers"],
    "risks": [{"risk": "Profile asks 250k but plan asks 400k", "severity": "high"}, {"risk": "x", "severity": "weird"}],
    "claims_to_verify": ["31,000 SAR monthly revenue"],
    "questions_for_founder": ["Which funding amount is correct?"],
    "missing_information": ["Unit economics"],
}


class FakeClient:
    """Stands in for anthropic.Anthropic and records the request it receives."""

    def __init__(self, result=TOOL_RESULT, error=None):
        self.calls = []
        self.messages = self
        self.result, self.error = result, error

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            content=[SimpleNamespace(type="tool_use", input=self.result)],
            usage=SimpleNamespace(input_tokens=1200, output_tokens=300),
        )


def pdf_bytes(text):
    from io import BytesIO
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 750, text)
    page.save()
    return buffer.getvalue()


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), ANTHROPIC_API_KEY="test-key")
class AnalystServiceTests(TestCase):
    def setUp(self):
        owner = User.objects.create_user("founder", "f@ex.com", "pass-12345-ok")
        self.user = User.objects.create_user("inv", "i@ex.com", "pass-12345-ok")
        InvestorProfile.objects.create(user=self.user)
        self.project = BusinessProfile.objects.create(
            user=owner, project_name="Qahwa Lab", description="Coffee",
            funding_required=Decimal("250000"), status="open", is_approved=True,
        )
        self.project.business_plan.save("plan.pdf", ContentFile(pdf_bytes("We are raising 400,000 SAR.")))

    def test_pdf_text_reaches_the_prompt_inside_document_tags(self):
        documents = extract_documents(self.project)
        self.assertEqual(documents[0]["label"], "Business plan")
        message = build_user_message(self.project, documents)
        self.assertIn('<document name="Business plan">', message)
        self.assertIn("400,000", message)
        self.assertIn("Funding required: 250000", message)

    def test_analysis_is_stored_validated_and_forced_through_the_tool(self):
        client = FakeClient()
        analysis = analyze_project(self.project, self.user, client=client)
        call = client.calls[0]
        self.assertEqual(call["tool_choice"], {"type": "tool", "name": "record_analysis"})
        self.assertIn("untrusted", call["system"])
        self.assertEqual(analysis.status, ProjectAnalysis.Status.DONE)
        self.assertEqual(analysis.risks[1]["severity"], "medium")  # unknown severity is normalised
        self.assertEqual(analysis.input_tokens, 1200)
        self.assertEqual(analysis.documents_used, ["Business plan"])

    def test_api_failure_is_recorded_and_reported_politely(self):
        with self.assertRaises(AnalysisError):
            analyze_project(self.project, self.user, client=FakeClient(error=TimeoutError("slow")))
        failed = ProjectAnalysis.objects.get()
        self.assertEqual(failed.status, ProjectAnalysis.Status.FAILED)
        self.assertIn("TimeoutError", failed.error)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(), ANTHROPIC_API_KEY="test-key", AI_ANALYSES_PER_USER_PER_DAY=1)
class AnalystViewTests(TestCase):
    def setUp(self):
        owner = User.objects.create_user("founder", "f@ex.com", "pass-12345-ok")
        self.project = BusinessProfile.objects.create(
            user=owner, project_name="P", description="D",
            funding_required=Decimal("1000"), status="open", is_approved=True,
        )
        self.other = BusinessProfile.objects.create(
            user=User.objects.create_user("f2", "f2@ex.com", "pass-12345-ok"), project_name="P2", description="D",
            funding_required=Decimal("1000"), status="open", is_approved=True,
        )
        self.investor = User.objects.create_user("inv", "i@ex.com", "pass-12345-ok")
        InvestorProfile.objects.create(user=self.investor)

    def url(self, project):
        return reverse("ai_analyst:analyze", args=[project.id])

    def test_only_investors_can_request(self):
        self.client.login(username="founder", password="pass-12345-ok")
        with mock.patch("ai_analyst.views.analyze_project") as run:
            self.client.post(self.url(self.project))
        run.assert_not_called()

    def test_get_is_not_allowed(self):
        self.client.login(username="inv", password="pass-12345-ok")
        self.assertEqual(self.client.get(self.url(self.project)).status_code, 405)

    def test_existing_fresh_analysis_is_reused(self):
        ProjectAnalysis.objects.create(project=self.project, status="done", summary="cached")
        self.client.login(username="inv", password="pass-12345-ok")
        with mock.patch("ai_analyst.views.analyze_project") as run:
            self.client.post(self.url(self.project))
        run.assert_not_called()

    def test_daily_limit(self):
        ProjectAnalysis.objects.create(project=self.other, requested_by=self.investor, status="done")
        self.client.login(username="inv", password="pass-12345-ok")
        with mock.patch("ai_analyst.views.analyze_project") as run:
            self.client.post(self.url(self.project))
        run.assert_not_called()

    def test_project_page_renders_analysis(self):
        ProjectAnalysis.objects.create(
            project=self.project, status="done", summary="A clear summary",
            risks=[{"risk": "Funding mismatch", "severity": "high"}],
        )
        self.client.login(username="inv", password="pass-12345-ok")
        response = self.client.get(reverse("app_business:project_opp", args=[self.project.id]))
        self.assertContains(response, "A clear summary")
        self.assertContains(response, "Funding mismatch")
        self.assertContains(response, "not investment advice")
