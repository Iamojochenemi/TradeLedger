"""Trade event services.

Events are append-only journal records: they are created, never edited or
deleted, so the history of a trade's interventions and mistakes cannot be
rewritten after the outcome is known. SL/TP changes are recorded manually; no
code infers them from broker executions (Stage 0 decision D12).

The event type decides the value unit, so the pairing can never drift:

* ``SL_CHANGE`` / ``TP_CHANGE`` are price events,
* ``POSITION_SIZE_CHANGE`` is a volume event,
* ``INTERVENTION`` / ``MISTAKE`` / ``NOTE`` carry no numeric values.

The model's ``clean()`` remains the authority on the full matrix (required
values, mistake taxonomy, stray fields); this service supplies the derived unit
and refuses a caller that contradicts it.
"""

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.journal.models import TradeEvent

EVENT_TYPE_UNITS = {
    TradeEvent.EventType.SL_CHANGE: TradeEvent.ValueUnit.PRICE,
    TradeEvent.EventType.TP_CHANGE: TradeEvent.ValueUnit.PRICE,
    TradeEvent.EventType.POSITION_SIZE_CHANGE: TradeEvent.ValueUnit.VOLUME,
    TradeEvent.EventType.INTERVENTION: TradeEvent.ValueUnit.NONE,
    TradeEvent.EventType.MISTAKE: TradeEvent.ValueUnit.NONE,
    TradeEvent.EventType.NOTE: TradeEvent.ValueUnit.NONE,
}

# Fields a caller may supply. ``value_unit`` may be supplied only to agree with
# the event type, never to override it.
EVENT_WRITE_FIELDS = frozenset(
    {
        "event_type",
        "occurred_at",
        "previous_value",
        "new_value",
        "mistake_type",
        "note",
        "value_unit",
    }
)


def expected_value_unit(event_type):
    """Return the unit an event type requires, or ``None`` for an unknown type."""
    return EVENT_TYPE_UNITS.get(event_type)


def create_trade_event(
    trade,
    *,
    event_type,
    occurred_at,
    previous_value=None,
    new_value=None,
    mistake_type="",
    note="",
    value_unit=None,
):
    """Create one append-only event on a trade."""
    unit = expected_value_unit(event_type)
    if unit is None:
        raise ValidationError({"event_type": "Choose a valid event type."})
    if value_unit is not None and value_unit != unit:
        raise ValidationError(
            {"value_unit": "The value unit is determined by the event type."}
        )

    event = TradeEvent(
        trade=trade,
        event_type=event_type,
        value_unit=unit,
        previous_value=previous_value,
        new_value=new_value,
        mistake_type=(mistake_type or "").strip(),
        note=(note or "").strip(),
        occurred_at=occurred_at,
    )
    with transaction.atomic():
        event.full_clean()
        event.save()
    return event
