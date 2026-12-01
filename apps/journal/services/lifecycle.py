"""Derived trade lifecycle.

Lifecycle is derived from the trade's executions plus its stored
``PLANNED``/``CANCELLED`` intent. Nothing here is persisted: no lifecycle column
exists, so the derived state can never contradict the execution ledger.

This module aggregates volumes only. Prices, P&L, R-multiples and drawdown are
the Stage 8 financial engine's responsibility, so no financial maths is
duplicated here.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum

from apps.journal.models import Trade, TradeExecution

ZERO = Decimal("0")


class TradeState(str, Enum):
    """States the lifecycle service can report."""

    PLANNED = "PLANNED"
    OPEN = "OPEN"
    PARTIALLY_ENTERED = "PARTIALLY_ENTERED"
    FULLY_ENTERED = "FULLY_ENTERED"
    PARTIALLY_EXITED = "PARTIALLY_EXITED"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"
    INVALID = "INVALID"

    @property
    def label(self):
        return self.value.replace("_", " ").title()


@dataclass(frozen=True)
class PositionSummary:
    """Volume-level view of a trade's executions.

    ``entry_volume`` is the exposure opened, ``exit_volume`` the exposure closed,
    ``open_volume`` the absolute position still open and ``net_volume`` the signed
    position (positive long, negative short).
    """

    entry_volume: Decimal = ZERO
    exit_volume: Decimal = ZERO
    open_volume: Decimal = ZERO
    net_volume: Decimal = ZERO
    entry_count: int = 0
    exit_count: int = 0
    first_executed_at: datetime | None = None
    last_executed_at: datetime | None = None
    is_reversal: bool = False
    invalid_reason: str | None = None

    @property
    def has_entries(self):
        return self.entry_count > 0

    @property
    def has_exits(self):
        return self.exit_count > 0


@dataclass(frozen=True)
class Lifecycle:
    """The derived state of a trade and the position it was derived from."""

    state: TradeState
    position: PositionSummary
    reason: str = ""

    @property
    def is_closed(self):
        return self.state is TradeState.CLOSED

    @property
    def is_open(self):
        return self.state in {
            TradeState.OPEN,
            TradeState.PARTIALLY_ENTERED,
            TradeState.FULLY_ENTERED,
            TradeState.PARTIALLY_EXITED,
        }


def _signed(execution):
    return Decimal("1") if execution.deal_direction == TradeExecution.DealDirection.BUY else Decimal("-1")


def derive_position(executions):
    """Aggregate executions into a position summary.

    Entry classifications (``IN``) open exposure. Exit classifications (``OUT``,
    ``OUT_BY``) close exposure. ``INOUT`` closes what is open and opens the
    remainder in the opposite direction, which is how a netting reversal is
    represented without duplicating the broker deal.

    Sequences that cannot be reconciled are reported through
    ``invalid_reason`` rather than guessed at.
    """
    net = ZERO
    opened = ZERO
    closed = ZERO
    entry_count = 0
    exit_count = 0
    is_reversal = False
    invalid_reason = None
    first_executed_at = None
    last_executed_at = None

    # Chronological order is what makes a position meaningful; do not trust the
    # caller's ordering.
    executions = sorted(executions, key=lambda row: (row.executed_at, row.pk or 0))

    for execution in executions:
        timestamp = execution.executed_at
        if first_executed_at is None or timestamp < first_executed_at:
            first_executed_at = timestamp
        if last_executed_at is None or timestamp > last_executed_at:
            last_executed_at = timestamp

        volume = execution.volume
        sign = _signed(execution)
        classification = execution.entry_classification

        if invalid_reason:
            continue

        if classification == TradeExecution.EntryClassification.IN:
            if net != ZERO and (net > ZERO) != (sign > ZERO):
                invalid_reason = (
                    "An entry deal opposes the open position; a netting reversal "
                    "must be recorded as an in/out deal."
                )
                continue
            net += sign * volume
            opened += volume
            entry_count += 1

        elif classification in {
            TradeExecution.EntryClassification.OUT,
            TradeExecution.EntryClassification.OUT_BY,
        }:
            if net == ZERO:
                invalid_reason = "An exit deal has no open position to close."
                continue
            if (net > ZERO) == (sign > ZERO):
                invalid_reason = "An exit deal is in the same direction as the open position."
                continue
            if volume > abs(net):
                invalid_reason = (
                    "An exit deal is larger than the open position; the broker "
                    "should report a reversal as an in/out deal."
                )
                continue
            net += sign * volume
            closed += volume
            exit_count += 1

        elif classification == TradeExecution.EntryClassification.INOUT:
            if net == ZERO:
                invalid_reason = "An in/out deal has no open position to reverse."
                continue
            if (net > ZERO) == (sign > ZERO):
                invalid_reason = "An in/out deal is in the same direction as the open position."
                continue
            close_volume = min(volume, abs(net))
            open_volume = volume - close_volume
            closed += close_volume
            exit_count += 1
            if open_volume > ZERO:
                opened += open_volume
                entry_count += 1
                is_reversal = True
                net = sign * open_volume
            else:
                net += sign * volume

    if invalid_reason is None and abs(net) != opened - closed:
        invalid_reason = "Execution volumes do not reconcile with the open position."

    return PositionSummary(
        entry_volume=opened,
        exit_volume=closed,
        open_volume=abs(net),
        net_volume=net,
        entry_count=entry_count,
        exit_count=exit_count,
        first_executed_at=first_executed_at,
        last_executed_at=last_executed_at,
        is_reversal=is_reversal,
        invalid_reason=invalid_reason,
    )


def derive_lifecycle(trade, executions=None):
    """Derive a trade's lifecycle state.

    Rules, in order:

    1. A cancelled trade must hold no executions; if it somehow does, the trade
       is INVALID rather than silently reported as cancelled.
    2. Any irreconcilable execution sequence is INVALID, with the reason.
    3. A cancelled trade with no executions is CANCELLED.
    4. A trade with no executions is PLANNED.
    5. Once exits exist: CLOSED when nothing is left open, otherwise
       PARTIALLY_EXITED.
    6. With entries but no exits: FULLY_ENTERED when the opened volume reaches
       the recorded ``planned_volume``, PARTIALLY_ENTERED when it falls short,
       and OPEN when no planned volume was recorded (so completeness is unknown
       and is not guessed).
    """
    if executions is None:
        executions = list(trade.executions.all())
    else:
        executions = list(executions)

    position = derive_position(executions)

    if trade.status == Trade.Status.CANCELLED and executions:
        return Lifecycle(
            TradeState.INVALID,
            position,
            "A cancelled trade holds executions.",
        )
    if position.invalid_reason:
        return Lifecycle(TradeState.INVALID, position, position.invalid_reason)
    if trade.status == Trade.Status.CANCELLED:
        return Lifecycle(TradeState.CANCELLED, position)
    if not executions:
        return Lifecycle(TradeState.PLANNED, position)
    if position.exit_count:
        if position.open_volume == ZERO:
            return Lifecycle(TradeState.CLOSED, position)
        return Lifecycle(TradeState.PARTIALLY_EXITED, position)
    if trade.planned_volume is None:
        return Lifecycle(TradeState.OPEN, position)
    if position.entry_volume >= trade.planned_volume:
        return Lifecycle(TradeState.FULLY_ENTERED, position)
    return Lifecycle(TradeState.PARTIALLY_ENTERED, position)
