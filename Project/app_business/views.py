from django.shortcuts import get_object_or_404, render

from accounts.models import BusinessProfile
from ai_analyst.models import ProjectAnalysis
from ai_analyst.services import ai_enabled


def projects_view(request):
    projects = BusinessProfile.objects.filter(is_approved=True).exclude(status="closed").order_by("-created_at")
    return render(request, "app_business/business_detail.html", {"projects": projects})


def business_detail_view(request, project_id):
    project = get_object_or_404(BusinessProfile, id=project_id, is_approved=True)
    analysis = ProjectAnalysis.objects.filter(project=project, status=ProjectAnalysis.Status.DONE).first()
    return render(
        request,
        "app_business/business_opp.html",
        {"project": project, "analysis": analysis, "ai_enabled": ai_enabled()},
    )
