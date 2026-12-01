"""Deterministic financial calculations for a trade.

This is the single home of P&L maths. It reads persisted executions and the
trade's planned risk; it never writes, caches or stores derived values.

Sign convention: broker/manual values are used exactly as recorded. MT5 reports
costs as negative numbers, so ``net = profit + commission + swap + fee`` is used
without any sign inversion.

Volumes follow the lifecycle service: an in/out deal closes what is open and
opens the remainder in the opposite direction. That decomposition is used for
volume-weighted prices and for attributing costs to closed volume; broker profit
is never split, re-allocated or duplicated.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from apps.journal.models import Trade, TradeExecution
from apps.journal.services.lifecycle import TradeState, derive_lifecycle

ZERO = Decimal("0")
CENT = Decimal("0.01")


class FinancialCalculationError(ValueError):
    """The calculation cannot be performed on the supplied data."""


class TradeOutcome(str, Enum):
    WIN = "WIN"
    LOSS = "LOSS"
    BREAKEVEN = "BREAKEVEN"


@dataclass(frozen=True)
class TradeFinancials:
    """All derived money and performance values for one trade.

    Optional values carry a ``*_reason`` explaining why they are absent; a
    caller never has to guess whether a missing value means zero or unknown.
    """

    trade_id: int
    account_id: int
    currency: str
    state: TradeState
    invalid_reason: Optional[str]
    execution_count: int
    entry_volume: Decimal
    exit_volume: Decimal
    open_volume: Decimal
    vwap_entry: Optional[Decimal]
    vwap_exit: Optional[Decimal]
    gross_profit: Decimal
    commission: Decimal
    swap: Decimal
    fee: Decimal
    net_pnl: Decimal
    realised_pnl: Optional[Decimal]
    realised_costs: Optional[Decimal]
    outcome: Optional[TradeOutcome]
    outcome_reason: Optional[str]
    r_multiple: Optional[Decimal]
    r_multiple_reason: Optional[str]
    planned_rr: Optional[Decimal]
    planned_rr_reason: Optional[str]
    duration: Optional[timedelta]
    is_reversal: bool
    is_closed: bool
    first_executed_at: Optional[datetime]
    last_executed_at: Optional[datetime]

    @property
    def is_valid(self) -> bool:
        return self.invalid_reason is None


@dataclass(frozen=True)
class FinancialSummary:
    """Totals for trades sharing one account currency.

    Financial totals include valid trades only; invalid sequences are counted
    separately so they are never silently mixed into reported performance.
    """

    currency: str
    trade_count: int
    state_counts: Dict[str, int]
    valid_count: int
    invalid_count: int
    gross_profit: Decimal
    commission: Decimal
    swap: Decimal
    fee: Decimal
    net_pnl: Decimal
    realised_pnl: Decimal
    reversal_count: int
    trades_with_r: int
    trades_without_r: int

    @property
    def closed_count(self) -> int:
        return self.state_counts.get(TradeState.CLOSED.value, 0)


@dataclass(frozen=True)
class _VolumeSplit:
    execution: TradeExecution
    close_volume: Decimal
    open_volume: Decimal


def calculate_execution_net(execution: TradeExecution) -> Decimal:
    """Net contribution of one execution, using recorded signs unchanged."""
    return execution.profit + execution.commission + execution.swap + execution.fee


def calculate_trade_financials(
    trade: Trade,
    executions: Optional[Sequence[TradeExecution]] = None,
) -> TradeFinancials:
    """Calculate financials for one trade from its executions.

    Passing ``executions`` avoids a query when a caller already has the rows;
    every row must belong to ``trade``.
    """
    if trade.pk is None:
        raise FinancialCalculationError("The trade must be saved before calculating.")

    rows = _execution_rows(trade, executions)
    lifecycle = derive_lifecycle(trade, rows)
    position = lifecycle.position

    gross_profit = sum((row.profit for row in rows), ZERO)
    commission = sum((row.commission for row in rows), ZERO)
    swap = sum((row.swap for row in rows), ZERO)
    fee = sum((row.fee for row in rows), ZERO)
    net_pnl = gross_profit + commission + swap + fee

    splits = _split_volumes(rows)
    entry_notional = sum(
        (split.execution.price * split.open_volume for split in splits), ZERO
    )
    exit_notional = sum(
        (split.execution.price * split.close_volume for split in splits), ZERO
    )

    entry_volume = position.entry_volume
    exit_volume = position.exit_volume
    open_volume = position.open_volume

    vwap_entry = entry_notional / entry_volume if entry_volume > ZERO else None
    vwap_exit = exit_notional / exit_volume if exit_volume > ZERO else None

    entry_cost, exit_cost = _split_costs(splits)

    realised_pnl: Optional[Decimal]
    realised_costs: Optional[Decimal]
    if lifecycle.state is TradeState.INVALID:
        realised_pnl = None
        realised_costs = None
    elif lifecycle.state is TradeState.CLOSED:
        # The authoritative total; closed volume carries every recorded cost.
        realised_pnl = net_pnl
        realised_costs = commission + swap + fee
    elif exit_volume == ZERO:
        realised_pnl = ZERO
        realised_costs = ZERO
    else:
        # Partial exit: broker profit is already realised, so only the share of
        # entry-side costs that belongs to closed volume is allocated.
        ratio = exit_volume / entry_volume if entry_volume > ZERO else ZERO
        realised_costs = exit_cost + entry_cost * ratio
        realised_pnl = gross_profit + realised_costs

    outcome, outcome_reason = _outcome(lifecycle.state, net_pnl)
    r_multiple, r_reason = _r_multiple(trade, lifecycle.state, net_pnl)
    planned_rr, planned_rr_reason = _planned_rr(trade)

    return TradeFinancials(
        trade_id=trade.pk,
        account_id=trade.account_id,
        currency=trade.account.account_currency,
        state=lifecycle.state,
        invalid_reason=lifecycle.reason or None,
        execution_count=len(rows),
        entry_volume=entry_volume,
        exit_volume=exit_volume,
        open_volume=open_volume,
        vwap_entry=vwap_entry,
        vwap_exit=vwap_exit,
        gross_profit=gross_profit,
        commission=commission,
        swap=swap,
        fee=fee,
        net_pnl=net_pnl,
        realised_pnl=realised_pnl,
        realised_costs=realised_costs,
        outcome=outcome,
        outcome_reason=outcome_reason,
        r_multiple=r_multiple,
        r_multiple_reason=r_reason,
        planned_rr=planned_rr,
        planned_rr_reason=planned_rr_reason,
        duration=(
            position.last_executed_at - position.first_executed_at
            if position.first_executed_at is not None
            and position.last_executed_at is not None
            else None
        ),
        is_reversal=position.is_reversal,
        is_closed=lifecycle.state is TradeState.CLOSED,
        first_executed_at=position.first_executed_at,
        last_executed_at=position.last_executed_at,
    )


def summarise_financials(
    financials: Iterable[TradeFinancials],
) -> Dict[str, FinancialSummary]:
    """Aggregate trade financials per account currency.

    Currencies are never blended; an empty input produces an empty mapping.
    """
    grouped: Dict[str, List[TradeFinancials]] = {}
    for row in financials:
        grouped.setdefault(row.currency, []).append(row)

    return {
        currency: _summarise(currency, grouped[currency])
        for currency in sorted(grouped)
    }


def _execution_rows(
    trade: Trade, executions: Optional[Sequence[TradeExecution]]
) -> List[TradeExecution]:
    source = trade.executions.all() if executions is None else executions
    rows = list(source)
    seen_ids = set()
    seen_objects = set()
    for row in rows:
        if row.trade_id != trade.pk:
            raise FinancialCalculationError(
                "An execution in the calculation belongs to another trade."
            )
        # Saved rows are duplicates when they share a primary key; unsaved rows
        # must be compared by object identity because they have no pk yet.
        if id(row) in seen_objects or (
            row.pk is not None and row.pk in seen_ids
        ):
            raise FinancialCalculationError(
                "An execution is included in the calculation more than once."
            )
        seen_objects.add(id(row))
        if row.pk is not None:
            seen_ids.add(row.pk)
    return sorted(rows, key=lambda row: (row.executed_at, row.pk or 0))


def _split_volumes(rows: Sequence[TradeExecution]) -> List[_VolumeSplit]:
    """Split each deal into closing and opening volume, lifecycle-style."""
    splits: List[_VolumeSplit] = []
    net = ZERO

    for execution in rows:
        volume = execution.volume
        sign = (
            Decimal("1")
            if execution.deal_direction == TradeExecution.DealDirection.BUY
            else Decimal("-1")
        )
        classification = execution.entry_classification

        if classification == TradeExecution.EntryClassification.IN:
            close_volume = ZERO
            open_volume = volume
            net += sign * volume
        elif classification == TradeExecution.EntryClassification.INOUT:
            close_volume = min(volume, abs(net))
            open_volume = volume - close_volume
            if open_volume > ZERO:
                net = sign * open_volume
            else:
                net += sign * volume
        else:  # OUT and OUT_BY
            close_volume = volume
            open_volume = ZERO
            net += sign * volume

        splits.append(
            _VolumeSplit(
                execution=execution,
                close_volume=close_volume,
                open_volume=open_volume,
            )
        )

    return splits


def _split_costs(splits: Sequence[_VolumeSplit]) -> Tuple[Decimal, Decimal]:
    """Attach each execution's costs to the volume it closes or opens."""
    entry_cost = ZERO
    exit_cost = ZERO

    for split in splits:
        volume = split.execution.volume
        cost = (
            split.execution.commission
            + split.execution.swap
            + split.execution.fee
        )
        if volume == ZERO:
            continue
        exit_cost += cost * split.close_volume / volume
        entry_cost += cost * split.open_volume / volume

    return entry_cost, exit_cost


def _outcome(
    state: TradeState, net_pnl: Decimal
) -> Tuple[Optional[TradeOutcome], Optional[str]]:
    if state is TradeState.INVALID:
        return None, "The execution sequence is invalid."
    if state is not TradeState.CLOSED:
        return None, "Outcome is only defined for closed trades."

    quantized = net_pnl.quantize(CENT)
    if quantized > ZERO:
        return TradeOutcome.WIN, None
    if quantized < ZERO:
        return TradeOutcome.LOSS, None
    return TradeOutcome.BREAKEVEN, None


def _r_multiple(
    trade: Trade, state: TradeState, net_pnl: Decimal
) -> Tuple[Optional[Decimal], Optional[str]]:
    if state is TradeState.INVALID:
        return None, "The execution sequence is invalid."
    if state is not TradeState.CLOSED:
        return None, "R-multiple is only defined for closed trades."

    risk = trade.planned_risk_amount
    if risk is None:
        return None, "No planned monetary risk was recorded."
    if risk <= ZERO:
        return None, "Planned monetary risk must be greater than zero."

    return net_pnl / risk, None


def _planned_rr(trade: Trade) -> Tuple[Optional[Decimal], Optional[str]]:
    entry = trade.planned_entry
    stop = trade.planned_stop_loss
    target = trade.planned_take_profit

    if entry is None or stop is None or target is None:
        return None, "Planned entry, stop loss and take profit are required."
    if entry == stop:
        return None, "Planned entry and stop loss must differ."

    return abs(target - entry) / abs(entry - stop), None


def _summarise(currency: str, rows: Sequence[TradeFinancials]) -> FinancialSummary:
    valid = [row for row in rows if row.is_valid]
    counts: Dict[str, int] = {}
    for row in rows:
        counts[row.state.value] = counts.get(row.state.value, 0) + 1

    return FinancialSummary(
        currency=currency,
        trade_count=len(rows),
        state_counts=dict(sorted(counts.items())),
        valid_count=len(valid),
        invalid_count=len(rows) - len(valid),
        gross_profit=sum((row.gross_profit for row in valid), ZERO),
        commission=sum((row.commission for row in valid), ZERO),
        swap=sum((row.swap for row in valid), ZERO),
        fee=sum((row.fee for row in valid), ZERO),
        net_pnl=sum((row.net_pnl for row in valid), ZERO),
        realised_pnl=sum(
            (row.realised_pnl for row in valid if row.realised_pnl is not None),
            ZERO,
        ),
        reversal_count=sum(1 for row in rows if row.is_reversal),
        trades_with_r=sum(1 for row in valid if row.r_multiple is not None),
        trades_without_r=sum(1 for row in valid if row.r_multiple is None),
    )
