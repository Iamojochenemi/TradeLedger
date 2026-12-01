"""Deterministic performance analytics over journal trades.

The service is read-only. It evaluates each trade through the financial engine,
then aggregates closed results. Reversal episodes are excluded from the
directional win-rate/R sample by default, while financial totals still include
their realised P&L, as required by the specification.

No dashboard or presentation logic lives here.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from django.db.models import OuterRef, Subquery
from django.db.models.functions import Coalesce

from apps.analytics.services.financial import (
    TradeFinancials,
    TradeOutcome,
    calculate_trade_financials,
)
from apps.analytics.services.metrics import Metric, rate
from apps.journal.models import Trade, TradeExecution
from apps.journal.services.lifecycle import TradeState

ZERO = Decimal("0")
PERIODS = ("day", "week", "month")


class MixedCurrencyError(ValueError):
    """Raised when a single report would have to blend currencies."""

    def __init__(self, currencies: Sequence[str]):
        self.currencies = tuple(sorted(set(currencies)))
        super().__init__(
            "A single performance figure cannot mix account currencies: "
            + ", ".join(self.currencies)
        )


@dataclass(frozen=True)
class EvaluatedTrade:
    trade: Trade
    financials: TradeFinancials

    @property
    def close_time(self) -> Optional[datetime]:
        return self.financials.last_executed_at

    @property
    def is_closed(self) -> bool:
        return (
            self.financials.is_valid
            and self.financials.state is TradeState.CLOSED
        )


@dataclass(frozen=True)
class Sample:
    total_trades: int
    closed_trades: int
    open_trades: int
    planned_trades: int
    cancelled_trades: int
    invalid_trades: int
    closed_reversals: int


@dataclass(frozen=True)
class OverallMetrics:
    closed_trades: int
    wins: int
    losses: int
    breakevens: int
    net_pnl: Decimal
    gross_profit: Decimal
    gross_loss: Decimal
    profit_factor: Metric
    expectancy: Metric
    average_win: Metric
    average_loss: Metric
    largest_win: Metric
    largest_loss: Metric
    max_drawdown: Metric
    winning_streak: Metric
    losing_streak: Metric
    average_duration: Metric


@dataclass(frozen=True)
class DirectionalMetrics:
    """Metrics over non-reversal closed trades, by default."""

    sample_size: int
    wins: int
    losses: int
    breakevens: int
    excluded_reversals: int
    trades_with_r: int
    trades_without_r: int
    win_rate: Metric
    average_r: Metric
    total_r: Metric


@dataclass(frozen=True)
class PerformanceMetrics:
    overall: OverallMetrics
    directional: DirectionalMetrics


@dataclass(frozen=True)
class GroupPerformance:
    key: str
    label: str
    metrics: PerformanceMetrics


@dataclass(frozen=True)
class EquityPoint:
    """One closed trade's contribution to the cumulative equity curve."""

    trade_id: int
    close_time: Optional[datetime]
    net_pnl: Decimal
    cumulative: Decimal


@dataclass(frozen=True)
class Breakdown:
    dimension: str
    groups: Tuple[GroupPerformance, ...]
    excluded_reversals: int = 0


@dataclass(frozen=True)
class PerformanceReport:
    currency: Optional[str]
    period: str
    sample: Sample
    metrics: PerformanceMetrics
    by_symbol: Breakdown
    by_setup: Breakdown
    by_direction: Breakdown
    by_timeframe: Breakdown
    by_account: Breakdown
    by_period: Breakdown
    equity_curve: Tuple[EquityPoint, ...] = ()

    @property
    def overall(self) -> OverallMetrics:
        return self.metrics.overall

    @property
    def directional(self) -> DirectionalMetrics:
        return self.metrics.directional


DATE_BASES = ("journal", "activity")


def load_trades(
    *,
    account=None,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    by: str = "journal",
):
    """Reporting queryset with the relations the services need.

    ``start`` / ``end`` filter either the trade's journal ``created_at``
    (``by="journal"``, the default) or its **activity date**
    (``by="activity"``): the last execution time, falling back to
    ``created_at`` for trades that have no executions yet. The activity basis is
    what the dashboard uses, so a trade appears in the period it actually
    happened even if it was planned earlier.

    The period breakdown always uses each trade's last execution time as its
    close time.
    """
    if by not in DATE_BASES:
        raise ValueError(f"Unsupported date basis {by!r}; use one of {DATE_BASES}.")

    queryset = Trade.objects.select_related("account", "setup").prefetch_related(
        "executions", "events"
    )
    if account is not None:
        queryset = queryset.filter(account=account)

    if by == "activity" and (start is not None or end is not None):
        last_execution = (
            TradeExecution.objects.filter(trade=OuterRef("pk"))
            .order_by("-executed_at", "-pk")
            .values("executed_at")[:1]
        )
        queryset = queryset.annotate(
            activity_at=Coalesce(
                Subquery(last_execution),
                "created_at",
            )
        )
        if start is not None:
            queryset = queryset.filter(activity_at__gte=start)
        if end is not None:
            queryset = queryset.filter(activity_at__lte=end)
        return queryset

    if start is not None:
        queryset = queryset.filter(created_at__gte=start)
    if end is not None:
        queryset = queryset.filter(created_at__lte=end)
    return queryset


def analyse_performance(
    trades: Iterable[Trade],
    *,
    period: str = "month",
) -> PerformanceReport:
    """Build one report; mixed currencies are refused rather than blended."""
    if period not in PERIODS:
        raise ValueError(f"Unsupported period {period!r}; use one of {PERIODS}.")

    evaluated = evaluate_trades(trades)
    currencies = {row.financials.currency for row in evaluated}
    if len(currencies) > 1:
        raise MixedCurrencyError(currencies)

    currency = next(iter(currencies)) if currencies else None
    return _build_report(evaluated, currency, period)


def analyse_performance_by_currency(
    trades: Iterable[Trade],
    *,
    period: str = "month",
) -> Dict[str, PerformanceReport]:
    """Reports grouped by account currency; no cross-currency total is produced."""
    if period not in PERIODS:
        raise ValueError(f"Unsupported period {period!r}; use one of {PERIODS}.")

    evaluated = evaluate_trades(trades)
    grouped: Dict[str, List[EvaluatedTrade]] = defaultdict(list)
    for row in evaluated:
        grouped[row.financials.currency].append(row)

    return {
        currency: _build_report(grouped[currency], currency, period)
        for currency in sorted(grouped)
    }


def evaluate_trades(trades: Iterable[Trade]) -> List[EvaluatedTrade]:
    return [
        EvaluatedTrade(trade=trade, financials=calculate_trade_financials(trade))
        for trade in trades
    ]


def _build_report(
    evaluated: Sequence[EvaluatedTrade],
    currency: Optional[str],
    period: str,
) -> PerformanceReport:
    closed = [row for row in evaluated if row.is_closed]
    metrics = _metrics(closed)

    return PerformanceReport(
        currency=currency,
        period=period,
        sample=Sample(
            total_trades=len(evaluated),
            closed_trades=len(closed),
            open_trades=sum(
                1
                for row in evaluated
                if row.financials.is_valid
                and row.financials.state
                in {
                    TradeState.OPEN,
                    TradeState.PARTIALLY_ENTERED,
                    TradeState.FULLY_ENTERED,
                    TradeState.PARTIALLY_EXITED,
                }
            ),
            planned_trades=sum(
                1
                for row in evaluated
                if row.financials.state is TradeState.PLANNED
            ),
            cancelled_trades=sum(
                1
                for row in evaluated
                if row.financials.state is TradeState.CANCELLED
            ),
            invalid_trades=sum(
                1 for row in evaluated if not row.financials.is_valid
            ),
            closed_reversals=sum(
                1 for row in closed if row.financials.is_reversal
            ),
        ),
        metrics=metrics,
        by_symbol=_breakdown(
            "symbol",
            closed,
            key=lambda row: row.trade.symbol,
            label=lambda row: row.trade.symbol,
        ),
        by_setup=_breakdown(
            "setup",
            closed,
            key=lambda row: str(row.trade.setup_id or "none"),
            label=lambda row: row.trade.setup.name if row.trade.setup_id else "No setup",
        ),
        by_direction=_breakdown(
            "direction",
            closed,
            key=lambda row: row.trade.direction,
            label=lambda row: row.trade.get_direction_display(),
            exclude_reversals=True,
        ),
        by_timeframe=_breakdown(
            "timeframe",
            closed,
            key=lambda row: row.trade.timeframe,
            label=lambda row: row.trade.timeframe,
        ),
        by_account=_breakdown(
            "account",
            closed,
            key=lambda row: str(row.trade.account_id),
            label=lambda row: row.trade.account.name,
        ),
        by_period=_breakdown(
            "period",
            closed,
            key=lambda row: _period_key(row.close_time, period),
            label=lambda row: _period_key(row.close_time, period),
        ),
        equity_curve=_equity_curve(closed),
    )


def _equity_curve(closed: Sequence[EvaluatedTrade]) -> Tuple[EquityPoint, ...]:
    """Cumulative net P&L in the same chronological order as drawdown.

    The curve starts at zero, so it shows the shape of the realised equity
    change rather than an account balance (no starting equity is assumed).
    """
    cumulative = ZERO
    points = []
    for row in sorted(
        closed, key=lambda item: (item.close_time, item.trade.pk or 0)
    ):
        cumulative += row.financials.net_pnl
        points.append(
            EquityPoint(
                trade_id=row.trade.pk,
                close_time=row.close_time,
                net_pnl=row.financials.net_pnl,
                cumulative=cumulative,
            )
        )
    return tuple(points)


def _metrics(closed: Sequence[EvaluatedTrade]) -> PerformanceMetrics:
    ordered = sorted(closed, key=lambda row: (row.close_time, row.trade.pk or 0))
    return PerformanceMetrics(
        overall=_overall_metrics(ordered),
        directional=_directional_metrics(ordered),
    )


def _overall_metrics(closed: Sequence[EvaluatedTrade]) -> OverallMetrics:
    wins = [row for row in closed if row.financials.outcome is TradeOutcome.WIN]
    losses = [row for row in closed if row.financials.outcome is TradeOutcome.LOSS]
    breakevens = [
        row for row in closed if row.financials.outcome is TradeOutcome.BREAKEVEN
    ]

    net_pnl = sum((row.financials.net_pnl for row in closed), ZERO)
    gross_profit = sum((row.financials.net_pnl for row in wins), ZERO)
    gross_loss = sum((row.financials.net_pnl for row in losses), ZERO)

    return OverallMetrics(
        closed_trades=len(closed),
        wins=len(wins),
        losses=len(losses),
        breakevens=len(breakevens),
        net_pnl=net_pnl,
        gross_profit=gross_profit,
        gross_loss=gross_loss,
        profit_factor=(
            Metric(gross_profit / abs(gross_loss), len(closed))
            if gross_loss < ZERO
            else Metric(None, len(closed), "No losing closed trades.")
        ),
        expectancy=_expectancy(net_pnl, len(closed)),
        average_win=_average(
            gross_profit, len(wins), "No winning closed trades."
        ),
        average_loss=_average(
            gross_loss, len(losses), "No losing closed trades."
        ),
        largest_win=_largest(
            [row.financials.net_pnl for row in wins],
            max,
            "No winning closed trades.",
        ),
        largest_loss=_largest(
            [row.financials.net_pnl for row in losses],
            min,
            "No losing closed trades.",
        ),
        max_drawdown=_max_drawdown(closed),
        winning_streak=_streak(closed, TradeOutcome.WIN),
        losing_streak=_streak(closed, TradeOutcome.LOSS),
        average_duration=_average_duration(closed),
    )


def _directional_metrics(closed: Sequence[EvaluatedTrade]) -> DirectionalMetrics:
    directional = [
        row for row in closed if not row.financials.is_reversal
    ]
    wins = [
        row for row in directional if row.financials.outcome is TradeOutcome.WIN
    ]
    losses = [
        row for row in directional if row.financials.outcome is TradeOutcome.LOSS
    ]
    breakevens = [
        row
        for row in directional
        if row.financials.outcome is TradeOutcome.BREAKEVEN
    ]
    r_values = [
        row.financials.r_multiple
        for row in directional
        if row.financials.r_multiple is not None
    ]

    return DirectionalMetrics(
        sample_size=len(directional),
        wins=len(wins),
        losses=len(losses),
        breakevens=len(breakevens),
        excluded_reversals=len(closed) - len(directional),
        trades_with_r=len(r_values),
        trades_without_r=len(directional) - len(r_values),
        win_rate=rate(
            len(wins),
            len(wins) + len(losses),
            reason="No decided non-reversal trades.",
        ),
        average_r=_average(
            sum(r_values, ZERO),
            len(r_values),
            "No non-reversal closed trades with a defined R.",
        ),
        total_r=Metric(
            sum(r_values, ZERO),
            len(r_values),
            "" if r_values else "No non-reversal closed trades with a defined R.",
        ),
    )


def _expectancy(net_pnl: Decimal, closed_count: int) -> Metric:
    if closed_count <= 0:
        return Metric(None, 0, "No closed trades.")
    return Metric(net_pnl / closed_count, closed_count)


def _average(
    total: Decimal,
    count: int,
    reason: str,
) -> Metric:
    if count <= 0:
        return Metric(None, 0, reason)
    return Metric(total / count, count)


def _largest(
    values: Sequence[Decimal],
    chooser: Callable[[Sequence[Decimal]], Decimal],
    reason: str,
) -> Metric:
    if not values:
        return Metric(None, 0, reason)
    return Metric(chooser(values), len(values))


def _max_drawdown(closed: Sequence[EvaluatedTrade]) -> Metric:
    if not closed:
        return Metric(None, 0, "No closed trades.")

    cumulative = ZERO
    peak = ZERO
    maximum = ZERO
    for row in closed:
        cumulative += row.financials.net_pnl
        peak = max(peak, cumulative)
        maximum = max(maximum, peak - cumulative)
    return Metric(maximum, len(closed))


def _streak(
    closed: Sequence[EvaluatedTrade], outcome: TradeOutcome
) -> Metric:
    if not closed:
        return Metric(None, 0, "No closed trades.")

    best = 0
    current = 0
    for row in closed:
        if row.financials.outcome is outcome:
            current += 1
            best = max(best, current)
        else:
            current = 0
    return Metric(best, len(closed))


def _average_duration(closed: Sequence[EvaluatedTrade]) -> Metric:
    durations = [
        row.financials.duration
        for row in closed
        if row.financials.duration is not None
    ]
    if not durations:
        return Metric(None, 0, "No closed trades with a duration.")
    total = sum(durations, timedelta(0))
    return Metric(total / len(durations), len(durations))


def _breakdown(
    dimension: str,
    closed: Sequence[EvaluatedTrade],
    *,
    key: Callable[[EvaluatedTrade], str],
    label: Callable[[EvaluatedTrade], str],
    exclude_reversals: bool = False,
) -> Breakdown:
    rows = (
        [row for row in closed if not row.financials.is_reversal]
        if exclude_reversals
        else list(closed)
    )
    grouped: Dict[str, List[EvaluatedTrade]] = defaultdict(list)
    labels: Dict[str, str] = {}
    for row in rows:
        group_key = key(row)
        grouped[group_key].append(row)
        labels.setdefault(group_key, label(row))

    groups = tuple(
        GroupPerformance(
            key=group_key,
            label=labels[group_key],
            metrics=_metrics(grouped[group_key]),
        )
        for group_key in sorted(grouped, key=lambda item: labels[item].lower())
    )
    return Breakdown(
        dimension=dimension,
        groups=groups,
        excluded_reversals=len(closed) - len(rows),
    )


def _period_key(value: Optional[datetime], period: str) -> str:
    if value is None:
        return "unknown"
    if period == "day":
        return value.date().isoformat()
    if period == "week":
        iso = value.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    return f"{value.year:04d}-{value.month:02d}"
