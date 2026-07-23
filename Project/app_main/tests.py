from decimal import Decimal

from django.db.utils import IntegrityError
from django.test import TestCase
from django.urls import reverse

from .models import Category, ContactMessage, Opportunity


class PageRenderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Agriculture", slug="agriculture")
        cls.opportunity = Opportunity.objects.create(
            title="Date Palm Farm",
            slug="date-palm-farm",
            category=cls.category,
            status=Opportunity.Status.OPEN,
            description="A date palm farm in Al-Qassim.",
            amount=Decimal("250000.00"),
        )

    def test_home_renders(self):
        response = self.client.get(reverse("app_main:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Date Palm Farm")

    def test_list_renders(self):
        response = self.client.get(reverse("app_main:opportunity_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Date Palm Farm")

    def test_detail_renders(self):
        response = self.client.get(self.opportunity.get_absolute_url())
        self.assertEqual(response.status_code, 200)

    def test_draft_opportunity_is_not_public(self):
        draft = Opportunity.objects.create(
            title="Secret Deal",
            slug="secret-deal",
            category=self.category,
            status=Opportunity.Status.DRAFT,
            description="Not ready.",
            amount=Decimal("1000.00"),
        )
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("app_main:opportunity_list")), "Secret Deal")

    def test_about_renders(self):
        self.assertEqual(self.client.get(reverse("app_main:about")).status_code, 200)


class ListQueryCountTests(TestCase):
    def test_list_view_does_not_issue_a_query_per_row(self):
        category = Category.objects.create(name="Real Estate", slug="real-estate")
        for i in range(10):
            Opportunity.objects.create(
                title=f"Deal {i}",
                slug=f"deal-{i}",
                category=category,
                status=Opportunity.Status.OPEN,
                description="x",
                amount=Decimal("500.00"),
            )
        # Without select_related this would grow with the number of rows.
        with self.assertNumQueries(2):  # COUNT for pagination + the page itself
            self.client.get(reverse("app_main:opportunity_list"))


class ContactFormTests(TestCase):
    def test_valid_submission_is_saved(self):
        response = self.client.post(
            reverse("app_main:contact"),
            {
                "name": "Raghad",
                "email": "raghad@example.com",
                "subject": "Question",
                "message": "How do I invest?",
            },
        )
        self.assertRedirects(response, reverse("app_main:contact"))
        self.assertEqual(ContactMessage.objects.count(), 1)

    def test_invalid_submission_is_rejected(self):
        response = self.client.post(reverse("app_main:contact"), {"name": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ContactMessage.objects.count(), 0)


class ConstraintTests(TestCase):
    def test_amount_must_be_positive(self):
        category = Category.objects.create(name="Retail", slug="retail")
        with self.assertRaises(IntegrityError):
            Opportunity.objects.create(
                title="Bad",
                slug="bad",
                category=category,
                description="x",
                amount=Decimal("0.00"),
            )
