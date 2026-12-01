"""Forms for the trade journal and trading setups."""

from decimal import Decimal

from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import TradingAccount
from apps.journal.models import (
    MAX_ATTACHMENT_BYTES,
    Trade,
    TradeAttachment,
    TradeEvent,
    TradeExecution,
    TradingSetup,
)
from apps.journal.services.events import expected_value_unit
from apps.journal.services.lifecycle import TradeState

DATETIME_INPUT_FORMAT = "%Y-%m-%dT%H:%M"
ZERO = Decimal("0")

TRADE_PLAN_FIELDS = [
    "account",
    "setup",
    "symbol",
    "direction",
    "timeframe",
    "planned_entry",
    "planned_stop_loss",
    "planned_take_profit",
    "planned_risk_percentage",
    "planned_risk_amount",
    "planned_volume",
    "market_direction",
    "liquidity_context",
    "market_structure",
    "entry_reason",
    "entry_emotion",
    "confidence",
]

EXECUTION_FIELDS = [
    "price",
    "volume",
    "executed_at",
    "commission",
    "swap",
    "fee",
    "external_deal_ticket",
]

REVIEW_FIELDS = ["exit_reason", "plan_followed", "reflection", "lessons_learned"]


def add_form_errors(form, error):
    """Copy a ``ValidationError`` onto a form, mapping unknown fields to non-field.

    Model and service validators can report fields the form does not render
    (``account`` on an execution form, for example). Those become non-field
    errors instead of raising out of the view.
    """
    if hasattr(error, "message_dict"):
        for field, messages in error.message_dict.items():
            target = field if field in form.fields else None
            for message in messages:
                form.add_error(target, message)
        return
    for message in error.messages:
        form.add_error(None, message)


def split_trade_fields(cleaned_data, execution_names=()):
    """Separate a combined trade+execution form into two service payloads."""
    data = dict(cleaned_data)
    trade_fields = {
        "account": data.pop("account"),
        "symbol": data.pop("symbol"),
        "direction": data.pop("direction"),
        "timeframe": data.pop("timeframe"),
    }
    execution_fields = {name: data.pop(name) for name in execution_names}
    trade_fields.update(data)
    return trade_fields, execution_fields


class TradingSetupForm(forms.ModelForm):
    """Create or edit a user-defined setup.

    Setups are free text on purpose: the methodology belongs to the user, so no
    strategy is hardcoded into the application.
    """

    class Meta:
        model = TradingSetup
        fields = [
            "name",
            "description",
            "entry_rules",
            "confirmation_requirements",
            "invalidation_rules",
            "is_active",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "entry_rules": forms.Textarea(attrs={"rows": 4}),
            "confirmation_requirements": forms.Textarea(attrs={"rows": 4}),
            "invalidation_rules": forms.Textarea(attrs={"rows": 4}),
        }
        help_texts = {
            "description": "What the setup is, in one or two sentences.",
            "entry_rules": "The conditions that must hold before entering.",
            "confirmation_requirements": "Extra confirmation the setup requires.",
            "invalidation_rules": "What cancels the idea before or after entry.",
            "is_active": "Inactive setups stay attached to their historical trades.",
        }

    def clean_name(self):
        name = (self.cleaned_data["name"] or "").strip()
        if not name:
            return name
        duplicates = TradingSetup.objects.filter(name__iexact=name)
        if self.instance and self.instance.pk:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise forms.ValidationError(
                "A setup with this name already exists (names are case-insensitive)."
            )
        return name


class TradePlanForm(forms.ModelForm):
    """Plan and context fields for a trade.

    Used for planned trades, executing trades and edits. The account is offered
    from active accounts, plus the trade's own account when editing, so an
    inactive account never silently changes; the same rule applies to setups.
    """

    EXECUTION_FIELD_NAMES = ()

    class Meta:
        model = Trade
        fields = TRADE_PLAN_FIELDS
        widgets = {
            "symbol": forms.TextInput(attrs={"placeholder": "EURUSD"}),
            "planned_entry": forms.NumberInput(attrs={"step": "0.00001"}),
            "planned_stop_loss": forms.NumberInput(attrs={"step": "0.00001"}),
            "planned_take_profit": forms.NumberInput(attrs={"step": "0.00001"}),
            "planned_risk_percentage": forms.NumberInput(
                attrs={"step": "0.001", "min": "0"}
            ),
            "planned_risk_amount": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "planned_volume": forms.NumberInput(attrs={"step": "0.0001", "min": "0"}),
            "confidence": forms.NumberInput(attrs={"min": "1", "max": "5"}),
            "market_direction": forms.Textarea(attrs={"rows": 3}),
            "liquidity_context": forms.Textarea(attrs={"rows": 3}),
            "market_structure": forms.Textarea(attrs={"rows": 3}),
            "entry_reason": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "setup": "Optional. Inactive setups stay available for existing trades.",
            "symbol": "The traded instrument, for example EURUSD or XAUUSD.",
            "planned_entry": "The price you planned to enter at.",
            "planned_stop_loss": "The stop loss you planned, before execution.",
            "planned_take_profit": "The target you planned, before execution.",
            "planned_risk_percentage": "Planned risk as a percentage of the account.",
            "planned_risk_amount": "Planned risk in the account currency.",
            "planned_volume": "Planned position size; enables entry-completeness states.",
            "confidence": "1 to 5.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_executions = bool(
            self.instance and self.instance.pk and self.instance.executions.exists()
        )

        accounts = TradingAccount.objects.filter(is_active=True)
        setups = TradingSetup.objects.filter(is_active=True)
        if self.instance and self.instance.pk:
            if self.instance.account_id:
                accounts = TradingAccount.objects.filter(
                    Q(is_active=True) | Q(pk=self.instance.account_id)
                )
            if self.instance.setup_id:
                setups = TradingSetup.objects.filter(
                    Q(is_active=True) | Q(pk=self.instance.setup_id)
                )

        self.fields["account"].queryset = accounts.order_by("name")
        self.fields["setup"].queryset = setups.order_by("name")
        self.fields["setup"].empty_label = "No setup"
        self.fields["setup"].required = False

        if not accounts.exists() and not (self.instance and self.instance.pk):
            self.fields["account"].help_text = (
                "No active account exists yet; create one before journaling trades."
            )

        if self.has_executions:
            self.fields["account"].disabled = True
            self.fields["account"].help_text = (
                "Locked: this trade already has executions, so its account cannot change."
            )

    def plan_bound_fields(self):
        return [
            self[name] for name in self.Meta.fields if name not in self.EXECUTION_FIELD_NAMES
        ]

    def execution_bound_fields(self):
        return [
            self[name] for name in self.EXECUTION_FIELD_NAMES if name in self.fields
        ]


class ExecutedTradeForm(TradePlanForm):
    """A trade that was already executed, recorded with its first entry.

    The execution fields are declared on the form rather than in ``Meta.fields``
    because they belong to ``TradeExecution``, not to the ``Trade`` model this
    ModelForm validates. The execution is validated by the execution service and
    any error is mapped back onto these fields.
    """

    EXECUTION_FIELD_NAMES = tuple(EXECUTION_FIELDS)

    price = forms.DecimalField(
        max_digits=18,
        decimal_places=5,
        min_value=Decimal("0.00001"),
        widget=forms.NumberInput(attrs={"step": "0.00001"}),
        help_text="The price this entry was filled at.",
    )
    volume = forms.DecimalField(
        max_digits=12,
        decimal_places=4,
        min_value=Decimal("0.0001"),
        widget=forms.NumberInput(attrs={"step": "0.0001", "min": "0"}),
        help_text="The volume of this entry. Smaller than planned gives a partial entry.",
    )
    executed_at = forms.DateTimeField(
        input_formats=[DATETIME_INPUT_FORMAT],
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"}, format=DATETIME_INPUT_FORMAT
        ),
        help_text="When the broker filled this entry, in your local time.",
    )
    commission = forms.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        initial=ZERO,
        widget=forms.NumberInput(attrs={"step": "0.01"}),
        help_text="Commission charged on this deal.",
    )
    swap = forms.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        initial=ZERO,
        widget=forms.NumberInput(attrs={"step": "0.01"}),
        help_text="Swap charged on this deal.",
    )
    fee = forms.DecimalField(
        max_digits=18,
        decimal_places=2,
        required=False,
        initial=ZERO,
        widget=forms.NumberInput(attrs={"step": "0.01"}),
        help_text="Any other fee charged on this deal.",
    )
    external_deal_ticket = forms.CharField(
        max_length=64,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Optional broker deal ticket"}),
        help_text="Optional. Leave blank for manual records.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["executed_at"].initial = timezone.now()

    def clean(self):
        cleaned_data = super().clean()
        for name in ("commission", "swap", "fee"):
            if cleaned_data.get(name) in (None, ""):
                cleaned_data[name] = ZERO
        return cleaned_data


class ManualExecutionForm(forms.ModelForm):
    """One manual execution: entries, partial entries, exits and corrections."""

    class Meta:
        model = TradeExecution
        fields = [
            "entry_classification",
            "deal_direction",
            "price",
            "volume",
            "executed_at",
            "commission",
            "swap",
            "fee",
            "external_deal_ticket",
        ]
        widgets = {
            "price": forms.NumberInput(attrs={"step": "0.00001"}),
            "volume": forms.NumberInput(attrs={"step": "0.0001", "min": "0"}),
            "executed_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format=DATETIME_INPUT_FORMAT
            ),
            "commission": forms.NumberInput(attrs={"step": "0.01"}),
            "swap": forms.NumberInput(attrs={"step": "0.01"}),
            "fee": forms.NumberInput(attrs={"step": "0.01"}),
            "external_deal_ticket": forms.TextInput(
                attrs={"placeholder": "Optional broker deal ticket"}
            ),
        }
        help_texts = {
            "entry_classification": (
                "In opens volume, Out closes volume, In/Out closes and reopens the "
                "remainder, Out by closes a deal reported by the broker."
            ),
            "deal_direction": "Buy or Sell for this deal, not the trade's plan.",
            "price": "The fill price of this deal.",
            "volume": "The volume of this deal.",
            "executed_at": "When the broker filled this deal, in your local time.",
            "commission": "Commission charged on this deal.",
            "swap": "Swap charged on this deal.",
            "fee": "Any other fee charged on this deal.",
            "external_deal_ticket": "Optional. Leave blank for manual records.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("commission", "swap", "fee"):
            self.fields[name].required = False
            if not self.is_bound:
                self.fields[name].initial = (
                    getattr(self.instance, name, ZERO) if self.instance.pk else ZERO
                )

    def clean(self):
        cleaned_data = super().clean()
        for name in ("commission", "swap", "fee"):
            if cleaned_data.get(name) in (None, ""):
                cleaned_data[name] = ZERO
        return cleaned_data


class TradeReviewForm(forms.ModelForm):
    """The post-trade review, separate from the plan."""

    class Meta:
        model = Trade
        fields = REVIEW_FIELDS
        widgets = {
            "reflection": forms.Textarea(attrs={"rows": 5}),
            "lessons_learned": forms.Textarea(attrs={"rows": 5}),
        }
        labels = {
            "exit_reason": "Why the trade ended",
            "plan_followed": "Did you follow the plan?",
            "reflection": "Post-trade reflection",
            "lessons_learned": "Lessons learned",
        }
        help_texts = {
            "plan_followed": "Recorded separately from the outcome; a win can break the plan.",
        }


class TradeEventForm(forms.ModelForm):
    """Record one intervention, change, mistake or note on a trade.

    The value unit is not a user choice: it follows the event type, and the
    model's validation refuses numeric values on types that do not carry them.
    """

    class Meta:
        model = TradeEvent
        fields = [
            "event_type",
            "occurred_at",
            "previous_value",
            "new_value",
            "mistake_type",
            "note",
        ]
        widgets = {
            "occurred_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format=DATETIME_INPUT_FORMAT
            ),
            "previous_value": forms.NumberInput(attrs={"step": "0.00001"}),
            "new_value": forms.NumberInput(attrs={"step": "0.00001"}),
            "note": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {
            "previous_value": "Previous value",
            "new_value": "New value",
            "mistake_type": "Mistake",
            "note": "Note",
        }
        help_texts = {
            "event_type": (
                "Stop loss and take profit use prices, position size changes use "
                "volume, and interventions, mistakes and notes carry no numbers."
            ),
            "occurred_at": "When the change happened, in your local time.",
            "previous_value": "Optional for price and volume changes.",
            "new_value": (
                "Required for stop loss, take profit and position size changes."
            ),
            "mistake_type": "Only used by mistake events.",
            "note": (
                "What happened and why. Notes explain the event; they never change "
                "the execution ledger."
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["previous_value"].required = False
        self.fields["new_value"].required = False
        self.fields["mistake_type"].required = False
        if not self.is_bound:
            self.fields["occurred_at"].initial = timezone.now()

    def clean(self):
        cleaned_data = super().clean()
        event_type = cleaned_data.get("event_type")
        unit = expected_value_unit(event_type)
        if unit is not None:
            # The unit is derived, never posted; the model still validates the
            # rest of the event matrix against it.
            cleaned_data["value_unit"] = unit
            self.instance.value_unit = unit
        return cleaned_data


TRADE_SORT_CHOICES = [
    ("-created_at", "Newest first"),
    ("created_at", "Oldest first"),
    ("symbol", "Symbol A–Z"),
    ("-symbol", "Symbol Z–A"),
    ("account__name", "Account A–Z"),
    ("-account__name", "Account Z–A"),
]
DEFAULT_TRADE_SORT = "-created_at"


class TradeFilterForm(forms.Form):
    """Search, filter and sort controls for the journal listing.

    Lifecycle state is derived from executions, so it is applied after loading;
    every other criterion filters in SQL. An empty value means "no restriction"
    in each case.
    """

    q = forms.CharField(
        required=False,
        label="Search",
        help_text="Symbol, account, setup, entry rationale, reflection or deal ticket.",
    )
    account = forms.ModelChoiceField(
        queryset=TradingAccount.objects.none(),
        required=False,
        empty_label="All accounts",
    )
    setup = forms.ModelChoiceField(
        queryset=TradingSetup.objects.none(),
        required=False,
        empty_label="All setups",
    )
    direction = forms.ChoiceField(
        choices=[("", "Both directions")] + Trade.Direction.choices,
        required=False,
        label="Direction",
    )
    state = forms.ChoiceField(
        choices=[("", "Any state")] + [(state.value, state.label) for state in TradeState],
        required=False,
        label="State",
    )
    start = forms.DateField(
        required=False,
        label="Journal date from",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end = forms.DateField(
        required=False,
        label="Journal date to",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    sort = forms.ChoiceField(
        choices=TRADE_SORT_CHOICES,
        required=False,
        initial=DEFAULT_TRADE_SORT,
        label="Sort",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["account"].queryset = TradingAccount.objects.order_by("name")
        self.fields["setup"].queryset = TradingSetup.objects.order_by("name")

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start")
        end = cleaned_data.get("end")
        if start and end and start > end:
            raise forms.ValidationError(
                "The start date must be on or before the end date."
            )
        return cleaned_data

    @property
    def is_filtered(self):
        """True when the user narrowed the list, so the empty state can differ."""
        if not self.is_bound:
            return False
        return any(
            self.data.get(name)
            for name in ("q", "account", "setup", "direction", "state", "start", "end")
        )

    @property
    def sort_value(self):
        if self.is_bound and self.is_valid():
            return self.cleaned_data.get("sort") or DEFAULT_TRADE_SORT
        return DEFAULT_TRADE_SORT

    def selected_values(self):
        """Values to re-render in the controls, including an invalid submission."""
        data = {} if not self.is_bound else self.data
        values = {}
        for name in ("q", "account", "setup", "direction", "state", "start", "end"):
            values[name] = data.get(name) or ""
        return values


class TradeAttachmentForm(forms.Form):
    """Upload one screenshot or chart image for a trade."""

    stage = forms.ChoiceField(
        choices=TradeAttachment.Stage.choices,
        initial=TradeAttachment.Stage.BEFORE,
        help_text="Before, during or after the trade.",
    )
    file = forms.FileField(
        label="Image",
        help_text="PNG, JPEG, GIF or WebP, up to 10 MiB. The file signature is checked.",
    )
    caption = forms.CharField(
        max_length=255,
        required=False,
        help_text="Optional. Describe what the image shows.",
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]
        size = getattr(uploaded_file, "size", None)
        if size is not None and size > MAX_ATTACHMENT_BYTES:
            raise forms.ValidationError("Images may not exceed 10 MiB.")
        return uploaded_file
