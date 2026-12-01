"""Write services for trades.

All writes go through the models' ``full_clean()`` inside a transaction so the
cross-table rules (account immutability, cancellation) are enforced rather than
skipped.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.journal.models import Trade

# Fields a caller may set when creating or updating a trade. Identity and
# timestamps are deliberately excluded.
TRADE_WRITE_FIELDS = frozenset(
    {
        "account",
        "setup",
        "symbol",
        "direction",
        "timeframe",
        "status",
        "source",
        "market_direction",
        "liquidity_context",
        "market_structure",
        "entry_reason",
        "entry_emotion",
        "confidence",
        "planned_entry",
        "planned_stop_loss",
        "planned_take_profit",
        "planned_risk_percentage",
        "planned_risk_amount",
        "planned_volume",
        "exit_reason",
        "plan_followed",
        "reflection",
        "lessons_learned",
    }
)


def _reject_unknown_fields(names):
    unknown = sorted(set(names) - TRADE_WRITE_FIELDS)
    if unknown:
        raise ValueError(f"Unsupported trade field(s): {', '.join(unknown)}")


def create_trade(*, account, symbol, direction, timeframe, **fields):
    """Create a trade. Defaults to a PLANNED, MANUAL trade."""
    _reject_unknown_fields(fields)
    trade = Trade(
        account=account,
        symbol=symbol,
        direction=direction,
        timeframe=timeframe,
        **fields,
    )
    with transaction.atomic():
        trade.full_clean()
        trade.save()
    return trade


def update_trade(trade, **changes):
    """Update journal fields on a trade.

    Raises ``ValueError`` for fields that are not writable and
    ``ValidationError`` when a rule is broken, including changing the account of
    a trade that already has executions.
    """
    _reject_unknown_fields(changes)
    with transaction.atomic():
        for name, value in changes.items():
            setattr(trade, name, value)
        trade.full_clean()
        trade.save()
    return trade


def cancel_trade(trade):
    """Cancel a planned trade.

    A trade that has executions cannot be cancelled: the broker has already
    recorded money on it, so it must be closed instead. Cancelling twice is a
    no-op.
    """
    with transaction.atomic():
        if trade.executions.exists():
            raise ValidationError(
                {"status": "A trade with executions cannot be cancelled; close it instead."}
            )
        if trade.status == Trade.Status.CANCELLED:
            return trade
        trade.status = Trade.Status.CANCELLED
        trade.full_clean()
        trade.save()
    return trade
