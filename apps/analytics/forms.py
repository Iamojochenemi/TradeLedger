"""Filters shared by the dashboard and analytics pages."""

from datetime import datetime, time

from django import forms
from django.utils import timezone

from apps.accounts.models import TradingAccount

GRANULARITIES = (
    ("month", "Monthly"),
    ("week", "Weekly"),
    ("day", "Daily"),
)


class AnalyticsFilterForm(forms.Form):
    """Account, date range and period granularity.

    The form is bound to ``request.GET`` so a filtered view is a real URL that
    can be bookmarked and shared with itself, and invalid input is reported
    instead of being silently ignored.
    """

    account = forms.ModelChoiceField(
        queryset=TradingAccount.objects.order_by("-is_active", "name"),
        required=False,
        empty_label="All accounts",
        label="Account",
    )
    start = forms.DateField(
        required=False,
        label="From",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end = forms.DateField(
        required=False,
        label="To",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    granularity = forms.ChoiceField(
        choices=GRANULARITIES,
        required=False,
        initial="month",
        label="Group by",
    )

    def clean_granularity(self):
        return self.cleaned_data.get("granularity") or "month"

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get("start")
        end = cleaned.get("end")
        if start and end and start > end:
            raise forms.ValidationError(
                "The start date must be on or before the end date."
            )
        return cleaned

    def date_bounds(self):
        """Inclusive aware datetime bounds in the project time zone."""
        current = timezone.get_current_timezone()
        start = self.cleaned_data.get("start")
        end = self.cleaned_data.get("end")
        start_at = (
            timezone.make_aware(datetime.combine(start, time.min), current)
            if start
            else None
        )
        end_at = (
            timezone.make_aware(datetime.combine(end, time.max), current)
            if end
            else None
        )
        return start_at, end_at

    def selected_values(self):
        """The effective values, for re-rendering inputs and filter links."""
        return {
            "account": self.cleaned_data.get("account"),
            "start": self.cleaned_data.get("start"),
            "end": self.cleaned_data.get("end"),
            "granularity": self.cleaned_data.get("granularity") or "month",
        }
