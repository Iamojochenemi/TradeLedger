"""Forms for trading accounts.

The model owns the rules; the forms make them usable. Two rules deserve
specific handling here:

* the account currency is offered as a fixed ISO list (the reporting currency
  for every trade in the account, not free text);
* the currency field is disabled once the account has executions. The model
  refuses the change anyway; disabling it shows the rule instead of only
  reporting it after a submission.
"""

from django import forms

from apps.accounts.models import ISO_CURRENCIES, TradingAccount

# Suggestions for the broker's server time zone. The field still accepts any
# IANA name the model validator can resolve, because brokers move and new zones
# appear; this list is a convenience, not a restriction.
COMMON_BROKER_TIMEZONES = (
    "Etc/GMT+2",
    "Etc/GMT+1",
    "Etc/GMT",
    "Etc/GMT-1",
    "Etc/GMT-2",
    "Etc/GMT-3",
    "Europe/London",
    "Europe/Berlin",
    "Europe/Zurich",
    "Europe/Moscow",
    "America/New_York",
    "America/Chicago",
    "America/Los_Angeles",
    "Asia/Dubai",
    "Asia/Kolkata",
    "Asia/Singapore",
    "Asia/Tokyo",
    "Australia/Sydney",
    "Pacific/Auckland",
)


class TradingAccountForm(forms.ModelForm):
    """Create or edit a trading account, including its broker time configuration."""

    class Meta:
        model = TradingAccount
        fields = [
            "name",
            "broker",
            "account_identifier",
            "account_currency",
            "account_type",
            "initial_balance",
            "broker_timezone",
            "broker_utc_offset_minutes",
            "is_active",
        ]
        widgets = {
            "account_currency": forms.Select(),
            "initial_balance": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "broker_timezone": forms.TextInput(
                attrs={
                    "list": "broker-timezone-options",
                    "autocomplete": "off",
                    "placeholder": "Etc/GMT+2",
                }
            ),
            "broker_utc_offset_minutes": forms.NumberInput(
                attrs={"min": "-840", "max": "840", "step": "15"}
            ),
        }
        help_texts = {
            "account_identifier": "The broker's account number or login.",
            "initial_balance": "The account balance before the first recorded trade.",
            "broker_timezone": (
                "IANA time zone used for broker timestamps when no fixed offset is set."
            ),
            "broker_utc_offset_minutes": (
                "Optional. Minutes east of UTC; overrides the time zone name when set."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account_currency"].choices = [
            (code, code) for code in sorted(ISO_CURRENCIES)
        ]

        self.currency_locked = bool(
            self.instance and self.instance.pk and self.instance.executions.exists()
        )
        if self.currency_locked:
            self.fields["account_currency"].disabled = True
            self.fields["account_currency"].help_text = (
                "Locked: this account has recorded executions, and its currency "
                "must not change."
            )
        else:
            self.fields["account_currency"].help_text = (
                "The reporting currency for every trade in this account."
            )

    def clean_name(self):
        name = (self.cleaned_data["name"] or "").strip()
        if not name:
            return name
        duplicates = TradingAccount.objects.filter(name__iexact=name)
        if self.instance and self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError(
                "An account with this name already exists (names are case-insensitive)."
            )
        return name
