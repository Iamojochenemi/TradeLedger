"""Views for trading account management."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, ListView, UpdateView

from apps.accounts.forms import COMMON_BROKER_TIMEZONES, TradingAccountForm
from apps.accounts.models import TradingAccount


class TimezoneOptionsMixin:
    """Offer time zone suggestions without restricting the field to them."""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["timezone_options"] = COMMON_BROKER_TIMEZONES
        return context


class AccountListView(ListView):
    """All accounts, active first.

    Inactive accounts stay listed: their history remains part of the journal and
    they can be reactivated, so hiding them would only make data look missing.
    """

    model = TradingAccount
    template_name = "accounts/account_list.html"
    context_object_name = "accounts"

    def get_queryset(self):
        return TradingAccount.objects.order_by("-is_active", "name")


class AccountCreateView(TimezoneOptionsMixin, CreateView):
    model = TradingAccount
    form_class = TradingAccountForm
    template_name = "accounts/account_form.html"
    success_url = reverse_lazy("accounts:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Account "{self.object.name}" created.')
        return response


class AccountUpdateView(TimezoneOptionsMixin, UpdateView):
    model = TradingAccount
    form_class = TradingAccountForm
    template_name = "accounts/account_form.html"
    success_url = reverse_lazy("accounts:list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f'Account "{self.object.name}" saved.')
        return response


@require_POST
def toggle_account(request, pk):
    """Activate or deactivate an account.

    Accounts are never deleted: trades, executions and imports reference them
    with PROTECT, so deactivation is the supported way to retire one.
    """
    account = get_object_or_404(TradingAccount, pk=pk)
    account.is_active = not account.is_active
    account.save(update_fields=["is_active", "updated_at"])
    state = "activated" if account.is_active else "deactivated"
    messages.success(request, f'Account "{account.name}" {state}.')
    return redirect("accounts:list")
