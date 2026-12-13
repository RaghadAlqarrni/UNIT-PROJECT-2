from django.db.models import Case, IntegerField, Value, When
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify

from accounts.models import BusinessProfile, InvestorProfile
from ai_analyst.models import ProjectAnalysis
from ai_analyst.services import ai_enabled


SORTS = {
    "funded": ("Most funded", "-amount_raised"),
    "newest": ("Newest", "-created_at"),
    "target": ("Smallest target", "funding_required"),
}


def projects_view(request):
    """Public list of approved projects. Details need an investor account."""
    projects = BusinessProfile.objects.filter(is_approved=True).exclude(status="closed")
    sector = request.GET.get("sector", "")
    if sector in dict(BusinessProfile.SECTOR_CHOICES):
        projects = projects.filter(sector=sector)
    else:
        sector = ""
    sort = request.GET.get("sort", "funded")
    if sort not in SORTS:
        sort = "funded"
    projects = projects.annotate(
        open_first=Case(When(status="open", then=Value(0)), default=Value(1), output_field=IntegerField())
    ).order_by("open_first", SORTS[sort][1])
    used_sectors = set(BusinessProfile.objects.filter(is_approved=True).values_list("sector", flat=True))
    return render(request, "app_business/business_detail.html", {
        "projects": projects,
        "sectors": [(key, label) for key, label in BusinessProfile.SECTOR_CHOICES if key in used_sectors],
        "current_sector": sector,
        "sorts": [(key, label) for key, (label, _) in SORTS.items()],
        "current_sort": sort,
    })


def business_detail_view(request, project_id):
    project = get_object_or_404(BusinessProfile, id=project_id, is_approved=True)
    analysis = ProjectAnalysis.objects.filter(project=project, status=ProjectAnalysis.Status.DONE).first()
    return render(
        request,
        "app_business/business_opp.html",
        {
            "project": project,
            "analysis": analysis,
            "ai_enabled": ai_enabled(),
            "can_see": request.user.is_staff
            or InvestorProfile.objects.filter(user_id=request.user.id).exists(),
        },
    )


DOCUMENT_FIELDS = {
    "business_plan": "Business plan",
    "pitch_deck": "Pitch deck",
    "registration_document": "Registration document",
}


@login_required
def project_document(request, project_id, kind):
    """Stream a private project document after checking who is asking.

    - The founder and staff can open every document.
    - Investors can open the business plan and pitch deck of approved projects.
    - The commercial registration document is never shown to investors.
    """
    if kind not in DOCUMENT_FIELDS:
        raise Http404
    project = get_object_or_404(BusinessProfile, id=project_id)
    is_owner = project.user_id == request.user.id
    is_investor = InvestorProfile.objects.filter(user=request.user).exists()
    allowed = (
        request.user.is_staff
        or is_owner
        or (is_investor and project.is_approved and kind != "registration_document")
    )
    if not allowed:
        raise Http404
    document = getattr(project, kind)
    if not document or not document.storage.exists(document.name):
        raise Http404
    response = FileResponse(
        document.open("rb"),
        content_type="application/pdf",
        as_attachment=False,
        filename=f"{slugify(project.project_name) or 'project'}-{kind.replace('_', '-')}.pdf",
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response
