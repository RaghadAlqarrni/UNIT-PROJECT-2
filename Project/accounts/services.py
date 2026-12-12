import logging
from decimal import Decimal
from io import BytesIO

from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import F
from django.template.loader import render_to_string
from django.utils import timezone
from xhtml2pdf import pisa

from wallet.services import available_balance
from .models import BusinessProfile, Investment, InvestorProfile, Notification

logger = logging.getLogger("namaa.investments")


class InvestmentError(Exception):
    """A rule stopped the investment. The message is safe to show to the user."""


def remaining_funding(project: BusinessProfile) -> Decimal:
    return max(project.funding_required - project.amount_raised, Decimal("0"))


@transaction.atomic
def make_investment(user, project_id: int, amount: Decimal) -> Investment:
    """Move money from the investor's wallet into a project.

    The project and investor rows are locked for the duration of the
    transaction so two simultaneous requests cannot spend the same balance
    or over-fund the project.
    """
    project = BusinessProfile.objects.select_for_update().get(pk=project_id)
    investor = InvestorProfile.objects.select_for_update().get(user=user)

    if not project.is_approved or project.status != "open":
        raise InvestmentError("This project is not open for investment.")
    if project.user_id == user.id:
        raise InvestmentError("You cannot invest in your own project.")
    if amount <= 0:
        raise InvestmentError("The amount must be greater than zero.")

    remaining = remaining_funding(project)
    if amount > remaining:
        raise InvestmentError(f"This project only needs {remaining:,.2f} SAR more.")

    balance = available_balance(user)
    if amount > balance:
        raise InvestmentError(f"Your wallet balance is {balance:,.2f} SAR. Please top up first.")

    investment = Investment.objects.create(investor=investor, project=project, amount=amount)

    BusinessProfile.objects.filter(pk=project.pk).update(amount_raised=F("amount_raised") + amount)
    project.refresh_from_db(fields=["amount_raised"])
    if project.amount_raised >= project.funding_required:
        project.status = "funded"
        project.save(update_fields=["status"])

    Notification.objects.create(
        user=user,
        message=f"Your investment of {amount:,.2f} SAR in {project.project_name} is confirmed.",
    )
    Notification.objects.create(
        user=project.user,
        message=f"{project.project_name} received a new investment of {amount:,.2f} SAR.",
    )

    transaction.on_commit(lambda: send_investment_contract(user, project, amount))
    logger.info("investment created id=%s user=%s project=%s amount=%s", investment.id, user.id, project.id, amount)
    return investment


def send_investment_contract(user, project, amount) -> bool:
    """Email a PDF confirmation. A failure is logged and never breaks the investment."""
    if not user.email:
        return False
    try:
        html = render_to_string(
            "app_main/mail/investment_contract.html",
            {
                "user": user,
                "project": project,
                "amount": amount,
                "date": timezone.localdate(),
            },
        )
        pdf = BytesIO()
        pisa.CreatePDF(html, dest=pdf)
        email = EmailMessage(
            subject="Investment Confirmation - Namaa",
            body="Thank you for your investment. Your confirmation document is attached.",
            to=[user.email],
        )
        email.attach("investment_contract.pdf", pdf.getvalue(), "application/pdf")
        email.send()
        return True
    except Exception:
        logger.exception("could not send investment contract to user=%s", user.id)
        return False
