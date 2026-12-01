"""Journal persistence for TradeLedger: setups, trades, executions, events and
attachments.

Models own persistence, relationships and field-level validation only. Lifecycle
derivation, financial calculations, file handling and import reconciliation are
implemented by services in later stages.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.accounts.models import TradingAccount

MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
ATTACHMENT_CONTENT_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/gif", "image/webp"}
)
CHECKSUM_LENGTH = 64


class TradingSetup(models.Model):
    """A user-defined trading methodology.

    Setups referenced by trades cannot be deleted (PROTECT); deactivate instead.
    """

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    entry_rules = models.TextField(blank=True)
    confirmation_requirements = models.TextField(blank=True)
    invalidation_rules = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "trading setup"
        verbose_name_plural = "trading setups"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="uniq_tradingsetup_name_ci",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        self.name = (self.name or "").strip()
        if not self.name:
            raise ValidationError({"name": "Enter a setup name."})


class Trade(models.Model):
    """A trading episode, not a single broker deal.

    ``status`` stores intent only: PLANNED (not cancelled) or CANCELLED. Every
    other lifecycle state is derived from executions by the lifecycle service.
    ``account`` freezes once the trade has executions; other journal fields stay
    editable so review notes can be written during and after the trade.
    """

    class Direction(models.TextChoices):
        BUY = "BUY", "Buy"
        SELL = "SELL", "Sell"

    class Timeframe(models.TextChoices):
        M1 = "M1", "M1"
        M5 = "M5", "M5"
        M15 = "M15", "M15"
        M30 = "M30", "M30"
        H1 = "H1", "H1"
        H4 = "H4", "H4"
        D1 = "D1", "D1"
        W1 = "W1", "W1"
        MN = "MN", "MN"

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "Planned"
        CANCELLED = "CANCELLED", "Cancelled"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        IMPORTED = "IMPORTED", "Imported"

    class EntryEmotion(models.TextChoices):
        CALM = "CALM", "Calm"
        CONFIDENT = "CONFIDENT", "Confident"
        FEARFUL = "FEARFUL", "Fearful"
        GREEDY = "GREEDY", "Greedy"
        FOMO = "FOMO", "FOMO"
        REVENGE = "REVENGE", "Revenge"
        HESITANT = "HESITANT", "Hesitant"
        NEUTRAL = "NEUTRAL", "Neutral"
        OTHER = "OTHER", "Other"

    class ExitReason(models.TextChoices):
        TP_HIT = "TP_HIT", "Take profit hit"
        SL_HIT = "SL_HIT", "Stop loss hit"
        MANUAL = "MANUAL", "Manual exit"
        TRAILING_STOP = "TRAILING_STOP", "Trailing stop"
        TIME_BASED = "TIME_BASED", "Time based"
        NEWS = "NEWS", "News"
        OTHER = "OTHER", "Other"

    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.PROTECT,
        related_name="trades",
    )
    setup = models.ForeignKey(
        TradingSetup,
        on_delete=models.PROTECT,
        related_name="trades",
        null=True,
        blank=True,
    )
    symbol = models.CharField(max_length=20)
    direction = models.CharField(max_length=4, choices=Direction.choices)
    timeframe = models.CharField(max_length=3, choices=Timeframe.choices)
    status = models.CharField(
        max_length=9,
        choices=Status.choices,
        default=Status.PLANNED,
    )
    source = models.CharField(
        max_length=8,
        choices=Source.choices,
        default=Source.MANUAL,
    )
    market_direction = models.TextField(blank=True)
    liquidity_context = models.TextField(blank=True)
    market_structure = models.TextField(blank=True)
    entry_reason = models.TextField(blank=True)
    entry_emotion = models.CharField(
        max_length=12,
        choices=EntryEmotion.choices,
        null=True,
        blank=True,
    )
    confidence = models.PositiveSmallIntegerField(null=True, blank=True)
    planned_entry = models.DecimalField(max_digits=18, decimal_places=5, null=True, blank=True)
    planned_stop_loss = models.DecimalField(max_digits=18, decimal_places=5, null=True, blank=True)
    planned_take_profit = models.DecimalField(max_digits=18, decimal_places=5, null=True, blank=True)
    planned_risk_percentage = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True)
    planned_risk_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True, blank=True)
    planned_volume = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    exit_reason = models.CharField(
        max_length=13,
        choices=ExitReason.choices,
        null=True,
        blank=True,
    )
    plan_followed = models.BooleanField(null=True, blank=True)
    reflection = models.TextField(blank=True)
    lessons_learned = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "trade"
        verbose_name_plural = "trades"
        constraints = [
            models.CheckConstraint(
                condition=Q(direction__in=["BUY", "SELL"]),
                name="trade_direction_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=["PLANNED", "CANCELLED"]),
                name="trade_status_stored_values",
            ),
            models.CheckConstraint(
                condition=Q(source__in=["MANUAL", "IMPORTED"]),
                name="trade_source_valid",
            ),
            models.CheckConstraint(
                condition=Q(confidence__isnull=True)
                | (Q(confidence__gte=1) & Q(confidence__lte=5)),
                name="trade_confidence_between_1_and_5",
            ),
            models.CheckConstraint(
                condition=Q(planned_entry__isnull=True) | Q(planned_entry__gt=0),
                name="trade_planned_entry_positive",
            ),
            models.CheckConstraint(
                condition=Q(planned_stop_loss__isnull=True) | Q(planned_stop_loss__gt=0),
                name="trade_planned_stop_positive",
            ),
            models.CheckConstraint(
                condition=Q(planned_take_profit__isnull=True) | Q(planned_take_profit__gt=0),
                name="trade_planned_target_positive",
            ),
            models.CheckConstraint(
                condition=Q(planned_risk_percentage__isnull=True)
                | (
                    Q(planned_risk_percentage__gt=0)
                    & Q(planned_risk_percentage__lte=100)
                ),
                name="trade_planned_risk_pct_range",
            ),
            models.CheckConstraint(
                condition=Q(planned_risk_amount__isnull=True) | Q(planned_risk_amount__gt=0),
                name="trade_planned_risk_amount_positive",
            ),
            models.CheckConstraint(
                condition=Q(planned_volume__isnull=True) | Q(planned_volume__gt=0),
                name="trade_planned_volume_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["account", "created_at"]),
            models.Index(fields=["account", "symbol"]),
            models.Index(fields=["status", "source"]),
            models.Index(fields=["setup"]),
        ]

    def __str__(self):
        return f"{self.symbol} {self.direction} #{self.pk}"

    @property
    def is_cancelled(self):
        return self.status == self.Status.CANCELLED

    def clean(self):
        super().clean()
        self.symbol = (self.symbol or "").strip().upper()

        errors = {}
        if not self.symbol:
            errors["symbol"] = "Enter the traded symbol."
        if self.confidence is not None and not 1 <= self.confidence <= 5:
            errors["confidence"] = "Confidence must be between 1 and 5."
        for field_name in (
            "planned_entry",
            "planned_stop_loss",
            "planned_take_profit",
            "planned_risk_amount",
            "planned_volume",
        ):
            value = getattr(self, field_name)
            if value is not None and value <= 0:
                errors[field_name] = "Enter a value greater than zero."
        if self.planned_risk_percentage is not None and not (
            Decimal("0") < self.planned_risk_percentage <= Decimal("100")
        ):
            errors["planned_risk_percentage"] = (
                "Planned risk percentage must be above 0 and at most 100."
            )

        if self.pk:
            from apps.journal.models import TradeExecution

            executions = TradeExecution.objects.filter(trade_id=self.pk)
            stored_account_id = (
                type(self).objects.filter(pk=self.pk).values_list("account_id", flat=True).first()
            )
            if (
                stored_account_id
                and self.account_id
                and self.account_id != stored_account_id
                and executions.exists()
            ):
                errors["account"] = (
                    "The account cannot change once the trade has executions."
                )
            if self.status == self.Status.CANCELLED and executions.exists():
                errors["status"] = (
                    "A trade with executions cannot be cancelled; close it instead."
                )
            if not errors and self.source == self.Source.MANUAL:
                if executions.filter(source=TradeExecution.Source.IMPORTED).exists():
                    errors["source"] = (
                        "A trade with imported executions must be marked as imported."
                    )

        if errors:
            raise ValidationError(errors)


class TradeExecution(models.Model):
    """A single broker deal (or manually recorded fill).

    One row per deal ticket. Account consistency with the trade is enforced here
    and by the services that write executions, because SQLite cannot express a
    composite foreign key cleanly.
    """

    class DealDirection(models.TextChoices):
        BUY = "BUY", "Buy"
        SELL = "SELL", "Sell"

    class EntryClassification(models.TextChoices):
        IN = "IN", "In"
        OUT = "OUT", "Out"
        INOUT = "INOUT", "In/Out"
        OUT_BY = "OUT_BY", "Out by"

    class Source(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        IMPORTED = "IMPORTED", "Imported"

    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.PROTECT,
        related_name="executions",
    )
    trade = models.ForeignKey(
        Trade,
        on_delete=models.CASCADE,
        related_name="executions",
    )
    external_deal_ticket = models.CharField(max_length=64, blank=True)
    external_order_ticket = models.CharField(max_length=64, blank=True)
    external_position_id = models.CharField(max_length=64, blank=True)
    deal_direction = models.CharField(max_length=4, choices=DealDirection.choices)
    entry_classification = models.CharField(
        max_length=6,
        choices=EntryClassification.choices,
    )
    price = models.DecimalField(max_digits=18, decimal_places=5)
    volume = models.DecimalField(max_digits=12, decimal_places=4)
    commission = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    swap = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    fee = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    profit = models.DecimalField(max_digits=18, decimal_places=2, default=0)
    executed_at = models.DateTimeField()
    source = models.CharField(
        max_length=8,
        choices=Source.choices,
        default=Source.MANUAL,
    )
    import_batch = models.ForeignKey(
        "imports.ImportBatch",
        on_delete=models.PROTECT,
        related_name="executions",
        null=True,
        blank=True,
    )
    raw_source_data = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["executed_at", "id"]
        verbose_name = "trade execution"
        verbose_name_plural = "trade executions"
        constraints = [
            models.UniqueConstraint(
                fields=["account", "external_deal_ticket"],
                condition=~Q(external_deal_ticket=""),
                name="uniq_execution_account_deal_ticket",
            ),
            models.CheckConstraint(
                condition=Q(price__gt=0),
                name="execution_price_positive",
            ),
            models.CheckConstraint(
                condition=Q(volume__gt=0),
                name="execution_volume_positive",
            ),
            models.CheckConstraint(
                condition=Q(deal_direction__in=["BUY", "SELL"]),
                name="execution_deal_direction_valid",
            ),
            models.CheckConstraint(
                condition=Q(entry_classification__in=["IN", "OUT", "INOUT", "OUT_BY"]),
                name="execution_entry_classification_valid",
            ),
            models.CheckConstraint(
                condition=Q(source__in=["MANUAL", "IMPORTED"]),
                name="execution_source_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(source="MANUAL", import_batch__isnull=True)
                    | Q(source="IMPORTED", import_batch__isnull=False)
                ),
                name="execution_source_matches_import_batch",
            ),
        ]
        indexes = [
            models.Index(fields=["trade", "executed_at"]),
            models.Index(fields=["account", "executed_at"]),
            models.Index(fields=["import_batch"]),
        ]

    def __str__(self):
        return f"{self.entry_classification} {self.volume} @ {self.price}"

    def save(self, *args, **kwargs):
        # Account consistency is enforced on every write, not only in full_clean():
        # an execution belongs to the account of its trade, and a cancelled trade
        # cannot receive financial records. The account is derived when omitted.
        if self.trade_id:
            trade = (
                Trade.objects.filter(pk=self.trade_id)
                .values("account_id", "status")
                .first()
            )
            if trade:
                if not self.account_id:
                    self.account_id = trade["account_id"]
                elif self.account_id != trade["account_id"]:
                    raise ValidationError(
                        {
                            "account": (
                                "The execution account must match the account of its trade."
                            )
                        }
                    )
                if trade["status"] == Trade.Status.CANCELLED:
                    raise ValidationError(
                        {"trade": "A cancelled trade cannot receive executions."}
                    )
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        errors = {}
        self.external_deal_ticket = (self.external_deal_ticket or "").strip()
        self.external_order_ticket = (self.external_order_ticket or "").strip()
        self.external_position_id = (self.external_position_id or "").strip()

        if self.trade_id:
            trade = (
                Trade.objects.filter(pk=self.trade_id)
                .only("account_id", "status")
                .first()
            )
            if trade:
                if self.account_id and self.account_id != trade.account_id:
                    errors["account"] = (
                        "The execution account must match the account of its trade."
                    )
                if trade.status == Trade.Status.CANCELLED:
                    errors["trade"] = "A cancelled trade cannot receive executions."

        if self.price is not None and self.price <= 0:
            errors["price"] = "Price must be greater than zero."
        if self.volume is not None and self.volume <= 0:
            errors["volume"] = "Volume must be greater than zero."
        if self.source == self.Source.IMPORTED and not self.import_batch_id:
            errors["import_batch"] = "Imported executions must reference an import batch."
        if self.source == self.Source.MANUAL and self.import_batch_id:
            errors["import_batch"] = "Manual executions cannot reference an import batch."

        if errors:
            raise ValidationError(errors)


class TradeEvent(models.Model):
    """An intervention, mistake or note recorded against a trade.

    Events are append-only journal records; SL/TP changes are recorded manually
    and are never inferred from broker data.
    """

    class EventType(models.TextChoices):
        SL_CHANGE = "SL_CHANGE", "Stop loss change"
        TP_CHANGE = "TP_CHANGE", "Take profit change"
        POSITION_SIZE_CHANGE = "POSITION_SIZE_CHANGE", "Position size change"
        INTERVENTION = "INTERVENTION", "Manual intervention"
        MISTAKE = "MISTAKE", "Mistake"
        NOTE = "NOTE", "Note"

    class ValueUnit(models.TextChoices):
        PRICE = "PRICE", "Price"
        VOLUME = "VOLUME", "Volume"
        NONE = "NONE", "None"

    class MistakeType(models.TextChoices):
        OVERSIZED_RISK = "OVERSIZED_RISK", "Oversized risk"
        NO_STOP = "NO_STOP", "No stop loss"
        MOVED_STOP = "MOVED_STOP", "Moved stop loss"
        EARLY_EXIT = "EARLY_EXIT", "Early exit"
        PREMATURE_ENTRY = "PREMATURE_ENTRY", "Premature entry"
        CHASED_ENTRY = "CHASED_ENTRY", "Chased entry"
        REVENGE_TRADE = "REVENGE_TRADE", "Revenge trade"
        FOMO = "FOMO", "FOMO"
        OFF_PLAN = "OFF_PLAN", "Off plan"
        IGNORED_SETUP = "IGNORED_SETUP", "Ignored setup"
        POOR_RR = "POOR_RR", "Poor risk/reward"
        NEWS_TRADE = "NEWS_TRADE", "News trade"
        OTHER = "OTHER", "Other"

    trade = models.ForeignKey(
        Trade,
        on_delete=models.CASCADE,
        related_name="events",
    )
    event_type = models.CharField(max_length=24, choices=EventType.choices)
    value_unit = models.CharField(
        max_length=6,
        choices=ValueUnit.choices,
        default=ValueUnit.NONE,
    )
    previous_value = models.DecimalField(max_digits=18, decimal_places=5, null=True, blank=True)
    new_value = models.DecimalField(max_digits=18, decimal_places=5, null=True, blank=True)
    mistake_type = models.CharField(
        max_length=20,
        choices=MistakeType.choices,
        blank=True,
    )
    note = models.TextField(blank=True)
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["occurred_at", "id"]
        verbose_name = "trade event"
        verbose_name_plural = "trade events"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    event_type__in=[
                        "SL_CHANGE",
                        "TP_CHANGE",
                        "POSITION_SIZE_CHANGE",
                        "INTERVENTION",
                        "MISTAKE",
                        "NOTE",
                    ]
                ),
                name="tradeevent_event_type_valid",
            ),
            models.CheckConstraint(
                condition=Q(value_unit__in=["PRICE", "VOLUME", "NONE"]),
                name="tradeevent_value_unit_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(value_unit="NONE", previous_value__isnull=True, new_value__isnull=True)
                    | ~Q(value_unit="NONE")
                ),
                name="tradeevent_none_has_no_values",
            ),
        ]
        indexes = [
            models.Index(fields=["trade", "occurred_at"]),
            models.Index(fields=["event_type"]),
        ]

    def __str__(self):
        return f"{self.get_event_type_display()} @ {self.occurred_at:%Y-%m-%d %H:%M}"

    def clean(self):
        super().clean()
        self.mistake_type = (self.mistake_type or "").strip()
        errors = {}
        event_type = self.event_type

        price_events = {self.EventType.SL_CHANGE, self.EventType.TP_CHANGE}
        if event_type in price_events:
            if self.value_unit != self.ValueUnit.PRICE:
                errors["value_unit"] = "This event must be recorded in price units."
            if self.new_value is None:
                errors["new_value"] = "Enter the new value."
            elif self.new_value <= 0:
                errors["new_value"] = "Price must be greater than zero."
            if self.previous_value is not None and self.previous_value <= 0:
                errors["previous_value"] = "Price must be greater than zero."
            if self.mistake_type:
                errors["mistake_type"] = "This event type does not record a mistake."
        elif event_type == self.EventType.POSITION_SIZE_CHANGE:
            if self.value_unit != self.ValueUnit.VOLUME:
                errors["value_unit"] = "This event must be recorded in volume units."
            if self.new_value is None:
                errors["new_value"] = "Enter the new value."
            elif self.new_value <= 0:
                errors["new_value"] = "Volume must be greater than zero."
            if self.previous_value is not None and self.previous_value <= 0:
                errors["previous_value"] = "Volume must be greater than zero."
            if self.mistake_type:
                errors["mistake_type"] = "This event type does not record a mistake."
        elif event_type in {self.EventType.INTERVENTION, self.EventType.NOTE}:
            if self.value_unit != self.ValueUnit.NONE:
                errors["value_unit"] = "This event type does not carry values."
            if self.previous_value is not None or self.new_value is not None:
                errors["new_value"] = "This event type does not carry values."
            if self.mistake_type:
                errors["mistake_type"] = "Use a mistake event to record a mistake."
        elif event_type == self.EventType.MISTAKE:
            if self.value_unit != self.ValueUnit.NONE:
                errors["value_unit"] = "Mistakes do not carry numeric values."
            if self.previous_value is not None or self.new_value is not None:
                errors["new_value"] = "Mistakes do not carry numeric values."
            if not self.mistake_type:
                errors["mistake_type"] = "Choose the mistake type."
            elif self.mistake_type not in self.MistakeType.values:
                errors["mistake_type"] = "Choose a valid mistake type."
        else:
            errors["event_type"] = "Choose a valid event type."

        if errors:
            raise ValidationError(errors)


ATTACHMENT_EXTENSIONS = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
}


def attachment_upload_path(instance, filename):
    """Store attachments under a generated name, never a user-supplied path.

    The extension comes from the detected content type, not from the uploaded
    filename, so a file named ``chart.html`` can never be stored as HTML and
    served as active content from the media directory.
    """
    from uuid import uuid4

    content_type = getattr(instance, "content_type", "")
    extension = ATTACHMENT_EXTENSIONS.get(content_type, ".bin")
    return f"attachments/{uuid4().hex}{extension}"


class TradeAttachment(models.Model):
    """A screenshot or other permitted image attached to a trade."""

    class Stage(models.TextChoices):
        BEFORE = "BEFORE", "Before"
        DURING = "DURING", "During"
        AFTER = "AFTER", "After"

    trade = models.ForeignKey(
        Trade,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    stage = models.CharField(max_length=6, choices=Stage.choices)
    file = models.FileField(upload_to=attachment_upload_path, max_length=255)
    original_filename = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    file_size = models.BigIntegerField()
    checksum = models.CharField(max_length=CHECKSUM_LENGTH)
    caption = models.CharField(max_length=255, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # Stage grouping is applied by the review UI; alphabetical ordering of the
        # stage codes would put AFTER before BEFORE.
        ordering = ["created_at", "id"]
        verbose_name = "trade attachment"
        verbose_name_plural = "trade attachments"
        constraints = [
            models.CheckConstraint(
                condition=Q(stage__in=["BEFORE", "DURING", "AFTER"]),
                name="tradeattachment_stage_valid",
            ),
            models.CheckConstraint(
                condition=Q(file_size__gt=0) & Q(file_size__lte=MAX_ATTACHMENT_BYTES),
                name="tradeattachment_size_within_limit",
            ),
            models.CheckConstraint(
                condition=Q(
                    content_type__in=["image/png", "image/jpeg", "image/gif", "image/webp"]
                ),
                name="tradeattachment_content_type_allowed",
            ),
        ]
        indexes = [
            models.Index(fields=["trade", "stage", "sort_order"]),
        ]

    def __str__(self):
        return self.original_filename

    def clean(self):
        super().clean()
        errors = {}
        self.original_filename = (self.original_filename or "").strip()
        if not self.original_filename:
            errors["original_filename"] = "The original file name is required."
        if self.file_size is None:
            errors["file_size"] = "The file size is required."
        elif self.file_size <= 0:
            errors["file_size"] = "The file is empty."
        elif self.file_size > MAX_ATTACHMENT_BYTES:
            errors["file_size"] = "Images may not exceed 10 MiB."
        if self.content_type not in ATTACHMENT_CONTENT_TYPES:
            errors["content_type"] = "Only PNG, JPEG, GIF and WebP images are supported."
        if not self.checksum or len(self.checksum) != CHECKSUM_LENGTH:
            errors["checksum"] = "A SHA-256 checksum is required."
        if errors:
            raise ValidationError(errors)
