from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html

from .models import BusinessProfile, Investment, InvestorProfile, Notification


class ReadOnlyAdmin(admin.ModelAdmin):
    """Money records are written only by the application, never edited by hand."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BusinessProfile)
class BusinessProfileAdmin(admin.ModelAdmin):
    list_display = ("project_name", "user", "sector", "funding_required", "amount_raised", "status", "is_approved", "created_at")
    list_filter = ("is_approved", "status", "sector")
    search_fields = ("project_name", "company_name", "user__username", "user__email")
    readonly_fields = ("user", "amount_raised", "created_at", "updated_at", "documents")
    exclude = ("business_plan", "pitch_deck", "registration_document")
    actions = ("approve", "reject")

    @admin.display(description="Documents")
    def documents(self, obj):
        links = []
        for kind, label in (("business_plan", "Business plan"), ("pitch_deck", "Pitch deck"), ("registration_document", "Registration")):
            if getattr(obj, kind):
                url = reverse("app_business:project_document", args=[obj.id, kind])
                links.append(format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', url, label))
        return format_html(" &middot; ".join(["{}"] * len(links)), *links) if links else "None uploaded"

    @admin.action(description="Approve and open for investment")
    def approve(self, request, queryset):
        updated = queryset.filter(is_approved=False).update(is_approved=True, status="open")
        for project in queryset:
            Notification.objects.create(user=project.user, message=f"{project.project_name} was approved and is now visible to investors.")
        self.message_user(request, f"{updated} project(s) approved.", messages.SUCCESS)

    @admin.action(description="Reject (hide from investors)")
    def reject(self, request, queryset):
        updated = queryset.update(is_approved=False, status="closed")
        self.message_user(request, f"{updated} project(s) rejected.", messages.WARNING)


@admin.register(Investment)
class InvestmentAdmin(ReadOnlyAdmin):
    list_display = ("investor", "project", "amount", "created_at")
    search_fields = ("investor__user__username", "project__project_name")


@admin.register(InvestorProfile)
class InvestorProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "employment_status", "preferred_investment_type", "level")
    search_fields = ("user__username", "user__email")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "message", "timestamp", "read")
