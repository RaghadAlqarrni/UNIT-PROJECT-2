from django.contrib import admin

from .models import ProjectAnalysis


@admin.register(ProjectAnalysis)
class ProjectAnalysisAdmin(admin.ModelAdmin):
    list_display = ("project", "status", "requested_by", "model_name", "input_tokens", "output_tokens", "created_at")
    list_filter = ("status", "model_name")
    search_fields = ("project__project_name",)
    readonly_fields = [field.name for field in ProjectAnalysis._meta.fields]
