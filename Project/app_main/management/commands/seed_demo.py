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
from datetime import date
from decimal import Decimal
from pathlib import Path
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
from ai_analyst.models import ProjectAnalysis
from ai_analyst.services import ai_enabled
from wallet.models import Payment


PROJECTS = [
    {
        "username": "qahwa_lab",
        "project_name": "Qahwa Lab",
        "company_name": "Qahwa Lab Trading Co.",
        "founder_name": "Sara Alharbi",
        "sector": "Tech",
        "location": "Riyadh",
        "start_date": date(2024, 3, 1),
        "description": (
            "Specialty coffee subscriptions for offices. Each client gets a connected grinder that tracks how much "
            "is used and reorders beans before they run out, so the office never falls back to capsules."
        ),
        "revenue_model": "Monthly subscription per office (from 1,450 SAR) plus a machine lease.",
        "projected_revenue": "380,000 SAR in year one, 1.2M SAR in year two.",
        "funding_required": Decimal("250000"),
        "amount_raised": Decimal("187500"),
        "equity_offered": 12,
        "expected_roi": 22,
        "status": "open",
        "color": (122, 74, 46), "motif": "beans",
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
        "company_name": "Green Roots Agritech",
        "founder_name": "Faisal Alotaibi",
        "sector": "Agr",
        "location": "Buraydah",
        "start_date": date(2023, 9, 1),
        "description": (
            "Container farms that grow herbs and leafy greens next to the restaurants that buy them. Harvest reaches "
            "the kitchen in under 24 hours and uses about 90% less water than field farming."
        ),
        "revenue_model": "Weekly supply contracts with restaurants and cloud kitchens.",
        "projected_revenue": "800,000 SAR in year one once four containers are running.",
        "funding_required": Decimal("400000"),
        "amount_raised": Decimal("310000"),
        "equity_offered": 15,
        "expected_roi": 18,
        "status": "open",
        "color": (36, 92, 58), "motif": "rows",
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
        "company_name": "Darsak Learning Est.",
        "founder_name": "Noura Alqahtani",
        "sector": "Edu",
        "location": "Jeddah",
        "start_date": date(2025, 1, 15),
        "description": (
            "A tutoring marketplace for the Saudi national curriculum. Teachers are checked against their teaching "
            "licence, and every subject has short recorded lessons so students can revise before a live session."
        ),
        "revenue_model": "20% commission on each live session.",
        "projected_revenue": "",
        "funding_required": Decimal("150000"),
        "amount_raised": Decimal("21000"),
        "equity_offered": 10,
        "expected_roi": 30,
        "status": "open",
        "color": (44, 70, 120), "motif": "grid",
        "plan": [],
    },
    {
        "username": "raseed",
        "project_name": "Raseed",
        "company_name": "Raseed Financial Technology",
        "founder_name": "Abdullah Alshehri",
        "sector": "Fin",
        "location": "Dammam",
        "start_date": date(2023, 5, 1),
        "description": (
            "Bookkeeping for small shops that runs on a phone. Owners photograph a receipt, Raseed reads it and files "
            "the VAT line, and the monthly ZATCA-ready report is one tap."
        ),
        "revenue_model": "49 SAR per shop per month, billed yearly.",
        "projected_revenue": "1,900 paying shops by the end of year two.",
        "funding_required": Decimal("300000"),
        "amount_raised": Decimal("300000"),
        "equity_offered": 8,
        "expected_roi": 25,
        "status": "funded",
        "color": (23, 36, 31), "motif": "bars",
        "plan": [
            ("Problem", "Most small shops keep paper receipts and pay an accountant to rebuild the books each quarter."),
            ("Traction", "740 paying shops in the Eastern Province. Churn is 3.1% a month."),
            ("Funding ask", "300,000 SAR for 8% equity to open Riyadh and hire two sales staff."),
        ],
    },
    {
        "username": "masar_physio",
        "project_name": "Masar Physio",
        "company_name": "Masar Home Care Co.",
        "founder_name": "Reem Alzahrani",
        "sector": "Med",
        "location": "Al Khobar",
        "start_date": date(2024, 10, 1),
        "description": (
            "Licensed physiotherapists who visit patients at home after surgery or an injury. Families book and "
            "track sessions in one app, and the therapist's notes go to the referring doctor."
        ),
        "revenue_model": "Per-visit fee (280 SAR) and 10-session packages.",
        "projected_revenue": "540,000 SAR in year one with 12 therapists.",
        "funding_required": Decimal("200000"),
        "amount_raised": Decimal("64000"),
        "equity_offered": 14,
        "expected_roi": 20,
        "status": "open",
        "color": (20, 104, 112), "motif": "arcs",
        "plan": [
            ("Problem", "Patients often skip physiotherapy after discharge because travelling to a clinic is hard."),
            ("Traction", "1,120 visits completed since October 2024. 62% of patients book a second package."),
            ("Funding ask", "200,000 SAR for 14% equity to hire six therapists and add a second city."),
            ("Risks we see", "Therapist supply in the Eastern Province and slow insurance approvals."),
        ],
    },
    {
        "username": "tamra_box",
        "project_name": "Tamra Box",
        "company_name": "Tamra Box Est.",
        "founder_name": "Hessa Almulhim",
        "sector": "Agr",
        "location": "Al Ahsa",
        "start_date": date(2024, 1, 10),
        "description": (
            "Date gift boxes packed at family farms in Al Ahsa and shipped across the Gulf. Each box names the farm "
            "and the harvest week, and corporate clients can add their own sleeve for Ramadan and Eid."
        ),
        "revenue_model": "Direct sales online and corporate gifting orders.",
        "projected_revenue": "Corporate orders are 70% of revenue, so Ramadan and Eid carry most of the year.",
        "funding_required": Decimal("180000"),
        "amount_raised": Decimal("117000"),
        "equity_offered": 11,
        "expected_roi": 16,
        "status": "open",
        "color": (150, 104, 34), "motif": "dots",
        "plan": [
            ("Problem", "Small date farms sell to wholesalers at low prices and never reach gift buyers."),
            ("Traction", "Worked with 9 farms. 4,300 boxes sold in Ramadan 2025, 38 corporate clients."),
            ("Funding ask", "180,000 SAR for 11% equity for a cold room and packing line."),
        ],
    },
]

COVER_VERSION = "v2"

# Shown when the AI analyst has no API key, so visitors can see what a brief looks like.
# It is labelled on the page as a sample written for the demo, not a live model run.
SAMPLE_BRIEF = {
    "username": "qahwa_lab",
    "summary": (
        "An early subscription business with real paying customers, but the funding ask in the business plan "
        "does not match the listing, and the growth plan leans on two new cities at once."
    ),
    "strengths": [
        "9 of 14 pilot offices became paying customers, which suggests the product solves a real problem.",
        "Recurring revenue (31,000 SAR a month) gives a clear base to measure growth against.",
    ],
    "risks": [
        {"severity": "high", "risk": "The plan asks for 400,000 SAR, but the listing asks for 250,000 SAR for the same 12% equity."},
        {"severity": "medium", "risk": "Expanding to Jeddah and Dammam together doubles delivery and machine servicing costs."},
        {"severity": "low", "risk": "Leased machines stay on the balance sheet if an office cancels early."},
    ],
    "claims_to_verify": [
        "Monthly recurring revenue of 31,000 SAR: ask for three months of bank statements.",
        "Break-even in month 14: ask for the cost model behind it.",
    ],
    "questions_for_founder": [
        "Which amount are you raising, 250,000 or 400,000 SAR, and what is the valuation behind it?",
        "How many pilot offices cancelled after the free period, and why?",
        "What does it cost to service one machine for a year?",
    ],
    "missing_information": ["No pitch deck uploaded.", "No customer contracts or churn figures."],
    "documents_used": ["Business plan"],
}


class Command(BaseCommand):
    help = "Create demo users, projects, documents and wallet activity."

    def add_arguments(self, parser):
        parser.add_argument("--public-demo", action="store_true",
                            help="Allow running with DEBUG off, for a public demo site.")

    def handle(self, *args, public_demo=False, **options):
        if not settings.DEBUG and not public_demo:
            raise CommandError("DEBUG is off. Pass --public-demo if this really is a demo site.")
        self.password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(9)
        # Uploads get random names, so a marker file records which cover design is on disk.
        marker = Path(settings.MEDIA_ROOT) / f".demo-covers-{COVER_VERSION}"
        self.refresh_covers = not marker.exists()
        for data in PROJECTS:
            self._project(data)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()

        self._sample_brief()

        investor_user = self._user("investor", "Demo Investor", "investor@namaa.local")
        investor, _ = InvestorProfile.objects.get_or_create(
            user=investor_user,
            defaults={"industries_of_interest": "Technology, Food", "investment_size": "10,000 - 50,000 SAR"},
        )
        if not Payment.objects.filter(user=investor_user).exists():
            Payment.objects.create(user=investor_user, card_last4="1111", amount=Decimal("20000"), is_successful=True)
            project = BusinessProfile.objects.get(user__username="qahwa_lab")
            Investment.objects.create(investor=investor, project=project, amount=Decimal("5000"))

        users = "investor, " + ", ".join(p["username"] for p in PROJECTS)
        if settings.DEBUG and not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@namaa.local", self.password)
            users += ", admin"
        self.stdout.write(self.style.SUCCESS(f"Demo data ready. Users: {users}. Password for new users: {self.password}"))

    def _sample_brief(self):
        project = BusinessProfile.objects.get(user__username=SAMPLE_BRIEF["username"])
        ProjectAnalysis.objects.filter(project=project, model_name="sample").delete()
        if ai_enabled():
            return  # the real analyst is on, so investors get a real brief instead
        if ProjectAnalysis.objects.filter(project=project, status=ProjectAnalysis.Status.DONE).exists():
            return  # a real brief already exists; keep it
        fields = {k: v for k, v in SAMPLE_BRIEF.items() if k != "username"}
        ProjectAnalysis.objects.create(project=project, status=ProjectAnalysis.Status.DONE, model_name="sample", **fields)

    def _user(self, username, full_name, email):
        user, created = User.objects.get_or_create(username=username, defaults={"email": email})
        if created:
            first, _, last = full_name.partition(" ")
            user.first_name, user.last_name = first, last
            user.set_password(self.password)
            user.save()
        return user

    def _project(self, data):
        """Create the demo project, or bring an existing demo project up to date."""
        user = self._user(data["username"], data["founder_name"], f"{data['username']}@namaa.local")
        project = BusinessProfile.objects.filter(user=user).first() or BusinessProfile(user=user)
        project.project_name = data["project_name"]
        project.company_name = data["company_name"]
        project.founder_name = data["founder_name"]
        project.business_location = data["location"]
        project.start_date = data["start_date"]
        project.description = data["description"]
        project.sector = data["sector"]
        project.revenue_model = data["revenue_model"]
        project.projected_revenue = data["projected_revenue"]
        project.funding_required = data["funding_required"]
        project.amount_raised = max(data["amount_raised"], project.amount_raised or 0)
        project.equity_offered = data["equity_offered"]
        project.expected_roi = data["expected_roi"]
        project.status = data["status"]
        project.is_approved = True
        slug = data["username"]
        if self.refresh_covers or project.project_image.name in ("", "default.jpg"):
            cover = _cover(data["project_name"], data["color"], data["motif"])
            old = project.project_image.name
            project.project_image.save(f"{slug}.png", ContentFile(cover), save=False)
            if old and old != "default.jpg" and old != project.project_image.name:
                project.project_image.storage.delete(old)
        if data["plan"] and not project.business_plan:
            plan = _plan_pdf(data["project_name"], data["plan"])
            project.business_plan.save(f"{slug}_plan.pdf", ContentFile(plan), save=False)
        project.save()


FONT_DIR = Path(__file__).resolve().parent.parent / "fonts"


def _font(size):
    try:
        return ImageFont.truetype(str(FONT_DIR / "SchibstedGrotesk-ExtraBold.ttf"), size)
    except OSError:
        return ImageFont.load_default(size)


def _mix(color, other, amount):
    return tuple(round(c + (o - c) * amount) for c, o in zip(color, other))


def _cover(title: str, color, motif: str) -> bytes:
    """A flat brand tile: company colour, a quiet pattern and the company's mark in the middle.

    The mark sits in the centre so the image still reads when it is cropped to a square thumbnail.
    """
    width, height, scale = 1200, 630, 2
    image = Image.new("RGB", (width * scale, height * scale), color)
    draw = ImageDraw.Draw(image)
    line = _mix(color, (255, 255, 255), 0.12)
    s = scale
    if motif == "beans":
        for y in range(-40, height + 80, 90):
            for x in range((y // 90) % 2 * 60, width + 80, 120):
                draw.ellipse([(x - 26) * s, (y - 18) * s, (x + 26) * s, (y + 18) * s], outline=line, width=3 * s)
                draw.arc([(x - 12) * s, (y - 18) * s, (x + 12) * s, (y + 18) * s], 280, 80, fill=line, width=3 * s)
    elif motif == "rows":
        for y in range(30, height, 54):
            for x in range(20, width, 46):
                draw.ellipse([(x - 7) * s, (y - 7) * s, (x + 7) * s, (y + 7) * s], fill=line)
    elif motif == "grid":
        for x in range(0, width, 60):
            draw.line([(x * s, 0), (x * s, height * s)], fill=line, width=2 * s)
        for y in range(0, height, 60):
            draw.line([(0, y * s), (width * s, y * s)], fill=line, width=2 * s)
    elif motif == "bars":
        for i, x in enumerate(range(40, width, 70)):
            bar = 80 + (i * 53) % 260
            draw.rectangle([x * s, (height - bar) * s, (x + 36) * s, height * s], fill=line)
    elif motif == "arcs":
        for r in range(80, 1400, 70):
            draw.arc([(-r + 1100) * s, (-r + 520) * s, (r + 1100) * s, (r + 520) * s], 0, 360, fill=line, width=3 * s)
    else:
        for y in range(25, height, 50):
            for x in range(25 + (y // 50) % 2 * 25, width, 50):
                draw.ellipse([(x - 5) * s, (y - 5) * s, (x + 5) * s, (y + 5) * s], fill=line)

    # Centre mark: a light tile with the company initial.
    tile = 260
    cx, cy = width // 2, height // 2
    paper = _mix(color, (255, 255, 255), 0.93)
    draw.rounded_rectangle([(cx - tile // 2) * s, (cy - tile // 2) * s, (cx + tile // 2) * s, (cy + tile // 2) * s],
                           radius=44 * s, fill=paper)
    font = _font(170 * s)
    letter = title[:1].upper()
    box = draw.textbbox((0, 0), letter, font=font)
    draw.text(((cx * s) - (box[0] + box[2]) / 2, (cy * s) - (box[1] + box[3]) / 2), letter, fill=color, font=font)

    image = image.resize((width, height), Image.LANCZOS)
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
