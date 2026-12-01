"""Views for trading setup management."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, ListView, UpdateView

from apps.journal.forms import TradingSetupForm
from apps.journal.models import TradingSetup


class SetupListView(ListView):
    model = TradingSetup
    template_name = "journal/setup_list.html"
    context_object_name = "setups"

    def get_queryset(self):
        return TradingSetup.objects.order_by("-is_active", "name")


class SetupCreateView(CreateView):
    model = TradingSetup
    form_class = TradingSetupForm
    template_name = "journal/setup_form.html"
    success_url = reverse_lazy("journal:setup_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Setup "{self.object.name}" created.')
        return response


class SetupUpdateView(UpdateView):
    model = TradingSetup
    form_class = TradingSetupForm
    template_name = "journal/setup_form.html"
    success_url = reverse_lazy("journal:setup_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Setup "{self.object.name}" saved.')
        return response


@require_POST
def toggle_setup(request, pk):
    """Activate or deactivate a setup.

    Setups referenced by trades cannot be deleted (PROTECT), and inactive setups
    stay usable for historical reporting, so deactivation is the supported
    retirement path.
    """
    setup = get_object_or_404(TradingSetup, pk=pk)
    setup.is_active = not setup.is_active
    setup.save(update_fields=["is_active", "updated_at"])
    state = "activated" if setup.is_active else "deactivated"
    messages.success(request, f'Setup "{setup.name}" {state}.')
    return redirect("journal:setup_list")
