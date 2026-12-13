from decimal import Decimal

from django import forms

from .models import Investment


class InvestmentForm(forms.ModelForm):
    amount = forms.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("100"),
        widget=forms.NumberInput(attrs={"class": "form-control form-control-lg", "step": "100", "min": "100"}),
        help_text="Minimum investment is 100 SAR.",
    )

    class Meta:
        model = Investment
        fields = ["amount"]


from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator

from app_main.security import validate_image, validate_pdf
from .models import BusinessProfile, InvestorProfile

BUSINESS_REQUIRED = ("project_name", "description", "funding_required")


class SignUpForm(forms.Form):
    """One form for both account types. Fields for the type that was not chosen are ignored."""

    user_type = forms.ChoiceField(label="I am joining as", choices=[("investor", "Investor"), ("business", "Founder")],
                                  widget=forms.RadioSelect)
    username = forms.CharField(max_length=150, validators=[UnicodeUsernameValidator()],
                               help_text="Letters, digits and @ . + - _ only.")
    email = forms.EmailField(max_length=254)
    first_name = forms.CharField(max_length=150, required=False)
    last_name = forms.CharField(max_length=150, required=False)
    password1 = forms.CharField(widget=forms.PasswordInput, label="Password")
    password2 = forms.CharField(widget=forms.PasswordInput, label="Confirm password")

    # Investor
    employment_status = forms.ChoiceField(choices=InvestorProfile.EMPLOYMENT_STATUS, required=False)
    preferred_investment_type = forms.ChoiceField(choices=InvestorProfile.INVESTMENT_TYPES, required=False)
    investment_duration = forms.ChoiceField(choices=InvestorProfile.INVESTMENT_DURATION_CHOICES, required=False)
    industries_of_interest = forms.CharField(max_length=500, required=False)
    investment_size = forms.CharField(max_length=100, required=False)

    # Business
    project_name = forms.CharField(max_length=255, required=False)
    company_name = forms.CharField(max_length=255, required=False)
    founder_name = forms.CharField(max_length=255, required=False)
    registration_number = forms.CharField(label="Commercial registration number", max_length=100, required=False)
    business_location = forms.CharField(max_length=255, required=False)
    start_date = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    description = forms.CharField(max_length=3000, required=False, widget=forms.Textarea(attrs={"rows": 4}))
    sector = forms.ChoiceField(choices=BusinessProfile.SECTOR_CHOICES, required=False)
    funding_required = forms.DecimalField(label="Funding required (SAR)", max_digits=15, decimal_places=2, min_value=Decimal("1000"),
                                          max_value=Decimal("100000000"), required=False)
    equity_offered = forms.FloatField(label="Equity offered (%)", min_value=0, max_value=100, required=False)
    expected_roi = forms.FloatField(label="Expected return (%)", min_value=0, max_value=1000, required=False)
    revenue_model = forms.CharField(max_length=255, required=False)
    projected_revenue = forms.CharField(max_length=2000, required=False, widget=forms.Textarea(attrs={"rows": 2}))
    business_plan = forms.FileField(required=False, validators=[validate_pdf], help_text="PDF, up to 10 MB.")
    pitch_deck = forms.FileField(required=False, validators=[validate_pdf], help_text="PDF, up to 10 MB.")
    registration_document = forms.FileField(required=False, validators=[validate_pdf],
                                            help_text="PDF, up to 10 MB. Visible only to you and the Namaa team.")
    project_image = forms.FileField(required=False, validators=[validate_image], help_text="JPG, PNG or WebP, up to 5 MB.")

    def clean_username(self):
        username = self.cleaned_data["username"]
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("This username is taken.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try signing in.")
        return email

    def clean(self):
        data = super().clean()
        if data.get("password1") and data.get("password1") != data.get("password2"):
            self.add_error("password2", "The passwords do not match.")
        elif data.get("password1"):
            candidate = User(username=data.get("username", ""), email=data.get("email", ""),
                             first_name=data.get("first_name", ""), last_name=data.get("last_name", ""))
            try:
                validate_password(data["password1"], user=candidate)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        if data.get("user_type") == "business":
            for name in BUSINESS_REQUIRED:
                if data.get(name) in (None, ""):
                    self.add_error(name, "This field is required for business accounts.")
        return data

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.RadioSelect):
                continue
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            if self.is_bound and name in self.errors:
                css += " is-invalid"
            field.widget.attrs.setdefault("class", css)
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["email"].widget.attrs["autocomplete"] = "email"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"
        for name in ("business_plan", "pitch_deck", "registration_document"):
            self.fields[name].widget.attrs["accept"] = "application/pdf,.pdf"
        self.fields["project_image"].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"


LOCKED_AFTER_APPROVAL = ("funding_required", "equity_offered", "expected_roi")


class ProjectEditForm(forms.ModelForm):
    """Lets a founder update their project. The financial terms are locked once
    the project is approved, so investors are never surprised by changed terms."""

    business_plan = forms.FileField(required=False, validators=[validate_pdf], help_text="PDF, up to 10 MB. Leave empty to keep the current file.")
    pitch_deck = forms.FileField(required=False, validators=[validate_pdf], help_text="PDF, up to 10 MB. Leave empty to keep the current file.")
    registration_document = forms.FileField(required=False, validators=[validate_pdf], help_text="PDF, up to 10 MB. Visible only to you and the Namaa team.")
    project_image = forms.FileField(required=False, validators=[validate_image], help_text="JPG, PNG or WebP, up to 5 MB.")
    funding_required = forms.DecimalField(label="Funding required (SAR)", max_digits=15, decimal_places=2,
                                          min_value=Decimal("1000"), max_value=Decimal("100000000"))
    equity_offered = forms.FloatField(label="Equity offered (%)", min_value=0, max_value=100)
    expected_roi = forms.FloatField(label="Expected return (%)", min_value=0, max_value=1000)

    class Meta:
        model = BusinessProfile
        fields = ["project_name", "company_name", "sector", "business_location", "description", "revenue_model",
                  "projected_revenue", "start_date", "funding_required", "equity_offered", "expected_roi"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "projected_revenue": forms.Textarea(attrs={"rows": 2}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("description",):
            self.fields[name].max_length = 3000
        if self.instance.is_approved:
            for name in LOCKED_AFTER_APPROVAL:
                self.fields[name].disabled = True
                self.fields[name].help_text = "Locked after approval. Contact the Namaa team to change it."
        for name, field in self.fields.items():
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            if self.is_bound and name in self.errors:
                css += " is-invalid"
            field.widget.attrs.setdefault("class", css)
        for name in ("business_plan", "pitch_deck", "registration_document"):
            self.fields[name].widget.attrs["accept"] = "application/pdf,.pdf"
        self.fields["project_image"].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"

    def clean_description(self):
        value = self.cleaned_data["description"]
        if len(value) > 3000:
            raise forms.ValidationError("Keep the description under 3,000 characters.")
        return value

    def save(self, commit=True):
        project = super().save(commit=False)
        for name in ("business_plan", "pitch_deck", "registration_document", "project_image"):
            upload = self.cleaned_data.get(name)
            if upload:
                setattr(project, name, upload)
        if commit:
            project.save()
        return project
