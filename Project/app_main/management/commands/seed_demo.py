"""Create demo accounts, projects and documents so the site can be tried end to end.

    python manage.py seed_demo

Every demo account uses the password printed at the end (set DEMO_PASSWORD to
choose it; otherwise a random one is generated). On a server with DEBUG off the
command refuses to run unless --public-demo is passed, and it never creates an
admin account there. The projects are
fictional. One business plan deliberately disagrees with its project profile
so the AI analyst has something real to catch.
"""

import os
import secrets
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.base import ContentFile
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from accounts.models import BusinessProfile, Investment, InvestorProfile
from wallet.models import Payment


PROJECTS = [
    {
        "username": "qahwa_lab",
        "project_name": "Qahwa Lab",
        "founder_name": "Sara Alharbi",
        "sector": "Tech",
        "location": "Riyadh",
        "description": "Specialty coffee subscriptions for offices, with a smart machine that reorders beans automatically.",
        "revenue_model": "Monthly subscription per office plus machine leasing.",
        "projected_revenue": "1.2M SAR in year two",
        "funding_required": Decimal("250000"),
        "amount_raised": Decimal("90000"),
        "equity_offered": 12,
        "expected_roi": 22,
        "color": (0, 108, 72),
        "plan": [
            ("Problem", "Offices in Riyadh spend heavily on capsule coffee and run out often."),
            ("Solution", "A subscription that installs a connected grinder and ships beans before they run out."),
            ("Traction", "14 pilot offices, 9 converted to paid plans. Monthly recurring revenue is 31,000 SAR."),
            ("Funding ask", "We are raising 400,000 SAR for 12% equity to expand to Jeddah and Dammam."),
            ("Use of funds", "45% machines, 30% marketing, 25% salaries."),
            ("Projections", "Year 1 revenue 380,000 SAR. Year 2 revenue 1,200,000 SAR. Break-even in month 14."),
        ],
    },
    {
        "username": "green_roots",
        "project_name": "Green Roots",
        "founder_name": "Faisal Alotaibi",
        "sector": "Agr",
        "location": "Qassim",
        "description": "Hydroponic farms that supply fresh herbs and leafy greens to restaurants within 24 hours of harvest.",
        "revenue_model": "Weekly supply contracts with restaurants and cloud kitchens.",
        "projected_revenue": "800K SAR in year one",
        "funding_required": Decimal("400000"),
        "amount_raised": Decimal("310000"),
        "equity_offered": 15,
        "expected_roi": 18,
        "color": (46, 125, 50),
        "plan": [
            ("Problem", "Restaurants import most leafy greens, which arrive after 4 to 6 days and spoil quickly."),
            ("Solution", "Container farms near customers. Harvest to kitchen in under 24 hours, 90% less water."),
            ("Traction", "Signed letters of intent with 6 restaurants. One container running since March."),
            ("Funding ask", "400,000 SAR for 15% equity to add three containers."),
            ("Risks we see", "Electricity costs in summer and dependence on a single seed supplier."),
        ],
    },
    {
        "username": "darsak",
        "project_name": "Darsak",
        "founder_name": "Noura Alqahtani",
        "sector": "Edu",
        "location": "Jeddah",
        "description": "A tutoring marketplace for the Saudi curriculum with verified teachers and short recorded lessons.",
        "revenue_model": "20% commission on each live session.",
        "projected_revenue": "",
        "funding_required": Decimal("150000"),
        "amount_raised": Decimal("20000"),
        "equity_offered": 10,
        "expected_roi": 30,
        "color": (191, 144, 0),
        "plan": [],
    },
]


class Command(BaseCommand):
    help = "Create demo users, projects, documents and wallet activity."

    def add_arguments(self, parser):
        parser.add_argument("--public-demo", action="store_true",
                            help="Allow running with DEBUG off, for a public demo site.")

    def handle(self, *args, public_demo=False, **options):
        if not settings.DEBUG and not public_demo:
            raise CommandError("DEBUG is off. Pass --public-demo if this really is a demo site.")
        self.password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        for data in PROJECTS:
            self._project(data)

        investor_user = self._user("investor", "Demo Investor", "investor@namaa.local")
        investor, _ = InvestorProfile.objects.get_or_create(
            user=investor_user,
            defaults={"industries_of_interest": "Technology, Food", "investment_size": "10,000 - 50,000 SAR"},
        )
        if not Payment.objects.filter(user=investor_user).exists():
            Payment.objects.create(user=investor_user, card_last4="1111", amount=Decimal("20000"), is_successful=True)
            project = BusinessProfile.objects.get(project_name="Qahwa Lab")
            Investment.objects.create(investor=investor, project=project, amount=Decimal("5000"))

        users = "investor, qahwa_lab, green_roots, darsak"
        if settings.DEBUG and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@namaa.local", self.password)
            users += ", admin"
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Users: {users}. Password for new users: {self.password}"))

    def _user(self, username, full_name, email):
        user, created = User.objects.get_or_create(username=username, defaults={"email": email})
        if created:
            first, _, last = full_name.partition(" ")
            user.first_name, user.last_name = first, last
            user.set_password(self.password)
            user.save()
        return user

    def _project(self, data):
        user = self._user(data["username"], data["founder_name"], f"{data['username']}@namaa.local")
        if BusinessProfile.objects.filter(user=user).exists():
            return
        project = BusinessProfile(
            user=user,
            project_name=data["project_name"],
            company_name=f"{data['project_name']} Co.",
            founder_name=data["founder_name"],
            business_location=data["location"],
            description=data["description"],
            sector=data["sector"],
            revenue_model=data["revenue_model"],
            projected_revenue=data["projected_revenue"],
            funding_required=data["funding_required"],
            amount_raised=data["amount_raised"],
            equity_offered=data["equity_offered"],
            expected_roi=data["expected_roi"],
            status="open",
            is_approved=True,
        )
        slug = data["username"]
        project.project_image.save(f"{slug}.png", ContentFile(_cover(data["project_name"], data["color"])), save=False)
        if data["plan"]:
            project.business_plan.save(f"{slug}_plan.pdf", ContentFile(_plan_pdf(data["project_name"], data["plan"])), save=False)
        project.save()


def _cover(title: str, color) -> bytes:
    image = Image.new("RGB", (1200, 630), color)
    draw = ImageDraw.Draw(image)
    for i in range(0, 1200, 60):
        draw.line([(i, 630), (i + 400, 0)], fill=tuple(min(c + 18, 255) for c in color), width=2)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 96)
    except OSError:
        font = ImageFont.load_default()
    box = draw.textbbox((0, 0), title, font=font)
    draw.text(((1200 - (box[2] - box[0])) / 2, (630 - (box[3] - box[1])) / 2), title, fill="white", font=font)
    buffer = BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _plan_pdf(title: str, sections) -> bytes:
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    story = [Paragraph(f"{title} - Business plan", styles["Title"]), Spacer(1, 12)]
    for heading, body in sections:
        story += [Paragraph(heading, styles["Heading2"]), Paragraph(body, styles["BodyText"]), Spacer(1, 8)]
    SimpleDocTemplate(buffer, pagesize=A4).build(story)
    return buffer.getvalue()
