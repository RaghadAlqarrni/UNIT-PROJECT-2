from django.conf import settings
from django.db import models

from accounts.models import BusinessProfile


class ProjectAnalysis(models.Model):
    """One AI review of a project's profile and uploaded documents.

    A finished analysis is shared by every investor who opens the project, so
    the API is called once per project instead of once per visitor. Token
    counts are kept for cost tracking.
    """

    class Status(models.TextChoices):
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    project = models.ForeignKey(BusinessProfile, on_delete=models.CASCADE, related_name="analyses")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    status = models.CharField(max_length=10, choices=Status.choices)

    summary = models.TextField(blank=True)
    strengths = models.JSONField(default=list, blank=True)
    risks = models.JSONField(default=list, blank=True)
    claims_to_verify = models.JSONField(default=list, blank=True)
    questions_for_founder = models.JSONField(default=list, blank=True)
    missing_information = models.JSONField(default=list, blank=True)
    documents_used = models.JSONField(default=list, blank=True)

    model_name = models.CharField(max_length=100, blank=True)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "project analyses"

    def __str__(self):
        return f"{self.project.project_name} ({self.status}, {self.created_at:%Y-%m-%d})"

    def is_stale(self) -> bool:
        """True when the founder edited the project after this analysis ran."""
        return self.project.updated_at > self.created_at
