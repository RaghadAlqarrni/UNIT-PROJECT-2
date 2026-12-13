import logging

from django.conf import settings
from django.contrib import messages
from django.core.mail import EmailMessage
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.http import HttpRequest
from django.shortcuts import redirect, render
from django.template.loader import render_to_string

from django.db.models import Sum

from accounts.models import BusinessProfile
from ai_analyst.models import ProjectAnalysis
from .models import Contact
from .security import client_ip, hit, is_limited

logger = logging.getLogger("namaa.contact")


def main_view(request):
    open_projects = list(
        BusinessProfile.objects.filter(is_approved=True, status="open").order_by("-amount_raised")[:6]
    )
    featured = max(open_projects, key=lambda p: p.funding_percentage(), default=None)
    featured_brief = None
    if featured is not None:
        featured_brief = ProjectAnalysis.objects.filter(project=featured, status=ProjectAnalysis.Status.DONE).first()
    approved = BusinessProfile.objects.filter(is_approved=True)
    stats = {
        "open_count": approved.filter(status="open").count(),
        "raised": approved.aggregate(total=Sum("amount_raised"))["total"] or 0,
    }
    return render(request, "app_main/index.html", {
        "featured": featured,
        "featured_brief": featured_brief,
        "projects": [p for p in open_projects if p != featured][:4],
        "stats": stats,
    })


def contact(request: HttpRequest):
    if request.method == "POST":
        data = {key: request.POST.get(key, "").strip() for key in ("full_name", "email", "subject", "message")}
        ip = client_ip(request)
        if is_limited("contact", ip, limit=5):
            messages.error(request, "You have sent several messages already. Please try again in an hour.")
            return render(request, "app_main/contact.html", {"data": data}, status=429)
        limits = {"full_name": 200, "email": 254, "subject": 200, "message": 5000}
        if any(len(data[key]) > size for key, size in limits.items()):
            messages.error(request, "One of the fields is too long.")
            return render(request, "app_main/contact.html", {"data": data})
        try:
            validate_email(data["email"])
        except ValidationError:
            messages.error(request, "Please enter a valid email address.")
            return render(request, "app_main/contact.html", {"data": data})
        if not all(data.values()):
            messages.error(request, "Please fill in every field.")
            return render(request, "app_main/contact.html", {"data": data})

        hit("contact", ip, window=3600)
        contact_message = Contact.objects.create(**data)
        try:
            email_message = EmailMessage(
                "We received your message - Namaa",
                render_to_string("app_main/mail/confirmation.html"),
                settings.DEFAULT_FROM_EMAIL,
                [contact_message.email],
            )
            email_message.content_subtype = "html"
            email_message.send()
        except Exception:
            # The message is already saved; a mail outage should not lose it or crash the page.
            logger.exception("could not send contact confirmation id=%s", contact_message.id)

        messages.success(request, "Thank you, we received your message.")
        return redirect("app_main:main_view")

    return render(request, "app_main/contact.html")


def about_view(request):
    return render(request, "app_main/about.html")


def custom_404_view(request, exception):
    return render(request, "app_main/404.html", status=404)
