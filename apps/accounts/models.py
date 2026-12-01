"""Trading account persistence for TradeLedger."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

# Currencies accepted for an account. Deliberately a fixed list: the account
# currency is the reporting currency for every trade in the account, so a typo
# (e.g. "USDT") must fail loudly instead of producing a second currency bucket.
ISO_CURRENCIES = frozenset(
    {
        "AED", "ARS", "AUD", "BDT", "BRL", "CAD", "CHF", "CLP", "CNY", "COP",
        "CZK", "DKK", "EGP", "EUR", "GBP", "GHS", "HKD", "HUF", "IDR", "ILS",
        "INR", "JPY", "KES", "KRW", "MXN", "MYR", "NGN", "NOK", "NZD", "PEN",
        "PHP", "PKR", "PLN", "RUB", "SAR", "SEK", "SGD", "THB", "TRY", "TWD",
        "USD", "VND", "ZAR",
    }
)

MIN_UTC_OFFSET_MINUTES = -840
MAX_UTC_OFFSET_MINUTES = 840


def validate_broker_timezone(value):
    """Reject time zone names the standard library cannot resolve."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValidationError(
            "Unknown time zone name.",
            code="invalid_timezone",
        ) from exc


class TradingAccount(models.Model):
    """A trading account that owns trades, executions and imports.

    Accounts are never hard-deleted while they own financial history: the
    relations on Trade, TradeExecution and ImportBatch use PROTECT. Deactivate
    an account instead of deleting it.
    """

    class AccountType(models.TextChoices):
        DEMO = "DEMO", "Demo"
        LIVE = "LIVE", "Live"
        FUNDED = "FUNDED", "Funded"

    name = models.CharField(max_length=100)
    broker = models.CharField(max_length=100)
    account_identifier = models.CharField(max_length=64)
    account_currency = models.CharField(max_length=3)
    account_type = models.CharField(
        max_length=8,
        choices=AccountType.choices,
        default=AccountType.DEMO,
    )
    initial_balance = models.DecimalField(max_digits=18, decimal_places=2)
    broker_timezone = models.CharField(
        max_length=64,
        default="Etc/GMT+2",
        validators=[validate_broker_timezone],
        help_text=(
            "IANA time zone name used to interpret broker timestamps when no "
            "fixed offset is configured."
        ),
    )
    broker_utc_offset_minutes = models.SmallIntegerField(
        null=True,
        blank=True,
        help_text=(
            "Fixed broker offset in minutes east of UTC. When set, it overrides "
            "the time zone name."
        ),
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "trading account"
        verbose_name_plural = "trading accounts"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="uniq_tradingaccount_name_ci",
            ),
            models.CheckConstraint(
                condition=Q(initial_balance__gte=0),
                name="tradingaccount_initial_balance_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(broker_utc_offset_minutes__isnull=True)
                | (
                    Q(broker_utc_offset_minutes__gte=MIN_UTC_OFFSET_MINUTES)
                    & Q(broker_utc_offset_minutes__lte=MAX_UTC_OFFSET_MINUTES)
                ),
                name="tradingaccount_broker_offset_in_range",
            ),
        ]
        indexes = [
            models.Index(fields=["is_active", "name"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.account_currency})"

    def clean(self):
        super().clean()
        self.name = (self.name or "").strip()
        self.broker = (self.broker or "").strip()
        self.account_identifier = (self.account_identifier or "").strip()
        self.account_currency = (self.account_currency or "").strip().upper()

        errors = {}
        if not self.name:
            errors["name"] = "Enter an account name."
        if not self.broker:
            errors["broker"] = "Enter the broker name."
        if not self.account_identifier:
            errors["account_identifier"] = "Enter the broker account number."
        if len(self.account_currency) != 3 or self.account_currency not in ISO_CURRENCIES:
            errors["account_currency"] = (
                "Enter a three-letter ISO currency code the account is denominated in."
            )
        if self.initial_balance is None:
            errors["initial_balance"] = "Enter the account's initial balance."
        elif self.initial_balance < 0:
            errors["initial_balance"] = "The initial balance cannot be negative."
        if self.broker_utc_offset_minutes is not None and not (
            MIN_UTC_OFFSET_MINUTES <= self.broker_utc_offset_minutes <= MAX_UTC_OFFSET_MINUTES
        ):
            errors["broker_utc_offset_minutes"] = (
                "The broker offset must be between -840 and 840 minutes."
            )
        if not self.broker_timezone:
            errors["broker_timezone"] = "Enter the broker's time zone."

        if self.pk and "account_currency" not in errors:
            stored_currency = (
                type(self)
                .objects.filter(pk=self.pk)
                .values_list("account_currency", flat=True)
                .first()
            )
            if stored_currency and stored_currency != self.account_currency:
                from apps.journal.models import TradeExecution

                if TradeExecution.objects.filter(account_id=self.pk).exists():
                    errors["account_currency"] = (
                        "The account currency cannot change once executions exist."
                    )

        if errors:
            raise ValidationError(errors)
