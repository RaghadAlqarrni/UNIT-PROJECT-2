from django.contrib import messages
from django.urls import reverse_lazy
from django.utils.translation import gettext_lazy as _
from django.views.generic import CreateView, DetailView, ListView, TemplateView

from .forms import ContactMessageForm
from .models import Opportunity


class HomeView(TemplateView):
    template_name = "app_main/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # select_related pulls the category in the same query, so rendering
        # {{ opportunity.category }} in the loop does not fire one query per row.
        context["featured"] = (
            Opportunity.objects.filter(status=Opportunity.Status.OPEN)
            .select_related("category")
            .order_by("-created_at")[:3]
        )
        return context


class OpportunityListView(ListView):
    template_name = "app_main/opportunity_list.html"
    context_object_name = "opportunities"
    paginate_by = 12

    def get_queryset(self):
        return (
            Opportunity.objects.exclude(status=Opportunity.Status.DRAFT)
            .select_related("category")
            .order_by("-created_at")
        )


class OpportunityDetailView(DetailView):
    template_name = "app_main/opportunity_detail.html"
    context_object_name = "opportunity"

    def get_queryset(self):
        return Opportunity.objects.exclude(status=Opportunity.Status.DRAFT).select_related(
            "category"
        )


class ContactView(CreateView):
    form_class = ContactMessageForm
    template_name = "app_main/contact.html"
    success_url = reverse_lazy("app_main:contact")

    def form_valid(self, form):
        messages.success(self.request, _("Thanks -- we'll get back to you shortly."))
        return super().form_valid(form)


class AboutView(TemplateView):
    template_name = "app_main/about.html"
