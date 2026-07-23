from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class Category(models.Model):
    """Grouping for investment opportunities, e.g. Agriculture or Real Estate."""

    name = models.CharField(_("name"), max_length=100, unique=True)
    slug = models.SlugField(_("slug"), max_length=120, unique=True)

    class Meta:
        verbose_name = _("category")
        verbose_name_plural = _("categories")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Opportunity(models.Model):
    """A single investment listing shown on the opportunities page."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        OPEN = "open", _("Open for investment")
        FUNDED = "funded", _("Fully funded")
        CLOSED = "closed", _("Closed")

    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(_("slug"), max_length=220, unique=True)
    category = models.ForeignKey(
        Category,
        verbose_name=_("category"),
        related_name="opportunities",
        on_delete=models.PROTECT,
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=Status,
        default=Status.DRAFT,
        db_index=True,
    )
    description = models.TextField(_("description"))
    amount = models.DecimalField(
        _("target amount"),
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_("Target capital in SAR."),
    )
    image = models.ImageField(_("image"), upload_to="opportunities/%Y/%m/", blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("opportunity")
        verbose_name_plural = _("opportunities")
        ordering = ["-created_at"]
        indexes = [
            # Backs the public listing query: filter on status, order by date.
            models.Index(fields=["status", "-created_at"], name="opp_status_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="opportunity_amount_positive",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("app_main:opportunity_detail", kwargs={"slug": self.slug})

    @property
    def is_open(self):
        return self.status == self.Status.OPEN


class ContactMessage(models.Model):
    """An inquiry submitted through the Contact Us form."""

    name = models.CharField(_("name"), max_length=120)
    email = models.EmailField(_("email"))
    subject = models.CharField(_("subject"), max_length=200)
    message = models.TextField(_("message"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    is_handled = models.BooleanField(_("handled"), default=False)

    class Meta:
        verbose_name = _("contact message")
        verbose_name_plural = _("contact messages")
        ordering = ["-created_at"]
        indexes = [
            # Backs the admin's default "unhandled, newest first" triage view.
            models.Index(fields=["is_handled", "-created_at"], name="msg_handled_created_idx"),
        ]

    def __str__(self):
        return f"{self.subject} ({self.email})"
