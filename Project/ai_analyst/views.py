from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import BusinessProfile, InvestorProfile
from .models import ProjectAnalysis
from .services import AnalysisError, ai_enabled, analyze_project, can_request_analysis


@login_required
@require_POST
def analyze_view(request, project_id):
    project = get_object_or_404(BusinessProfile, id=project_id, is_approved=True)
    back = reverse("app_business:project_opp", args=[project.id]) + "#ai-analysis"

    if not (request.user.is_staff or InvestorProfile.objects.filter(user=request.user).exists()):
        messages.error(request, "The AI analyst is available to investors only.")
        return redirect(back)
    if not ai_enabled():
        messages.error(request, "The AI analyst is not configured on this server.")
        return redirect(back)

    existing = ProjectAnalysis.objects.filter(project=project, status=ProjectAnalysis.Status.DONE).first()
    if existing and not existing.is_stale() and not request.user.is_staff:
        return redirect(back)

    if not can_request_analysis(request.user):
        messages.error(request, "You reached today's limit for AI reviews. Please try again tomorrow.")
        return redirect(back)

    try:
        analyze_project(project, request.user)
    except AnalysisError as error:
        messages.error(request, str(error))
    return redirect(back)
