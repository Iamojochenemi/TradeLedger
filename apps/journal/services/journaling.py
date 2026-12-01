"""Manual journaling services.

These compose the Stage 2 services into the operations the manual journal uses,
and add one safeguard the lower layer cannot provide on its own: after every
execution write the derived lifecycle is checked, and a sequence that would
become INVALID is rolled back. A user cannot save a trade ledger the lifecycle
engine would then flag as contradictory.

Correction rules (Stage 0/1 policy, enforced here):

* manual executions may be edited and deleted;
* imported executions may not — broker-imported values are append-only and are
  corrected through the import correction workflow in a later stage.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.journal.models import TradeExecution
from apps.journal.services.executions import create_execution
from apps.journal.services.lifecycle import TradeState, derive_lifecycle
from apps.journal.services.trades import create_trade, update_trade

# Fields a manual execution edit may change. Trade, account, source, import
# provenance and raw broker data are deliberately absent.
EXECUTION_WRITE_FIELDS = frozenset(
    {
        "deal_direction",
        "entry_classification",
        "price",
        "volume",
        "commission",
        "swap",
        "fee",
        "executed_at",
        "external_deal_ticket",
        "external_order_ticket",
        "external_position_id",
    }
)

REVIEW_WRITE_FIELDS = frozenset(
    {"exit_reason", "plan_followed", "reflection", "lessons_learned"}
)

IMPORTED_EXECUTION_ERROR = (
    "Imported executions cannot be changed here; they are corrected through the "
    "import workflow."
)


def _reject_unknown_fields(names, allowed, label):
    unknown = sorted(set(names) - allowed)
    if unknown:
        raise ValueError(f"Unsupported {label} field(s): {', '.join(unknown)}")


def _ensure_valid_lifecycle(trade):
    """Raise when the trade's execution sequence cannot be reconciled.

    Executions are read from the database rather than through
    ``trade.executions``: a caller may hold an instance fetched with
    ``prefetch_related``, whose cache predates the write that just happened and
    would make an invalid sequence look valid.
    """
    lifecycle = derive_lifecycle(
        trade, TradeExecution.objects.filter(trade_id=trade.pk)
    )
    if lifecycle.state is TradeState.INVALID:
        raise ValidationError(lifecycle.reason)


def log_executed_trade(*, trade_fields, execution_fields):
    """Create a trade that was already executed, plus its first entry.

    Both rows commit together: a rejected execution must not leave an empty
    trade behind.
    """
    with transaction.atomic():
        trade = create_trade(**trade_fields)
        execution_fields = dict(execution_fields)
        execution_fields.setdefault("deal_direction", trade.direction)
        execution_fields.setdefault(
            "entry_classification", TradeExecution.EntryClassification.IN
        )
        create_execution(trade=trade, **execution_fields)
        _ensure_valid_lifecycle(trade)
    return trade


def add_manual_execution(trade, **fields):
    """Record one manual execution and keep the lifecycle reconcilable."""
    _reject_unknown_fields(fields, EXECUTION_WRITE_FIELDS, "execution")
    with transaction.atomic():
        execution = create_execution(trade=trade, **fields)
        _ensure_valid_lifecycle(trade)
    return execution


def update_manual_execution(execution, **changes):
    """Edit a manual execution, refusing imported rows and invalid sequences."""
    if execution.source != TradeExecution.Source.MANUAL:
        raise ValidationError({"__all__": IMPORTED_EXECUTION_ERROR})
    _reject_unknown_fields(changes, EXECUTION_WRITE_FIELDS, "execution")

    with transaction.atomic():
        for name, value in changes.items():
            setattr(execution, name, value)
        execution.full_clean()
        execution.save()
        _ensure_valid_lifecycle(execution.trade)
    return execution


def delete_manual_execution(execution):
    """Delete a manual execution, rolling back if the sequence breaks."""
    if execution.source != TradeExecution.Source.MANUAL:
        raise ValidationError({"__all__": IMPORTED_EXECUTION_ERROR})

    trade = execution.trade
    with transaction.atomic():
        execution.delete()
        _ensure_valid_lifecycle(trade)
    return trade


def update_trade_review(trade, **fields):
    """Write the post-trade review fields only."""
    _reject_unknown_fields(fields, REVIEW_WRITE_FIELDS, "review")
    return update_trade(trade, **fields)
