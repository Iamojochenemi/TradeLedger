"""Deterministic behavioural and process-quality analytics.

These metrics describe how a trade was planned and executed, never how
profitable it was. They are kept separate from performance metrics so a losing
trade with good process is not treated as a bad decision.

The service is read-only and reports sample sizes/reasons like the performance
engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List

from apps.analytics.services.metrics import Metric, rate
from apps.journal.models import Trade, TradeEvent

PLANNED_FIELDS = (
    "planned_entry",
    "planned_stop_loss",
    "planned_take_profit",
    "planned_volume",
    "planned_risk_amount",
    "planned_risk_percentage",
)

INTERVENTION_TYPES = (
    TradeEvent.EventType.SL_CHANGE,
    TradeEvent.EventType.TP_CHANGE,
    TradeEvent.EventType.POSITION_SIZE_CHANGE,
    TradeEvent.EventType.INTERVENTION,
)


@dataclass(frozen=True)
class BehaviourReport:
    total_trades: int
    planned_trades: int
    unplanned_trades: int
    plan_recorded: int
    plan_followed: int
    plan_not_followed: int
    plan_adherence: Metric
    with_setup: int
    without_setup: int
    setup_usage: Metric
    setup_plan_sample: int
    setup_plan_followed: int
    setup_adherence: Metric
    entry_reason_recorded: int
    entry_emotion_counts: Dict[str, int]
    confidence_counts: Dict[int, int]
    exit_reason_counts: Dict[str, int]
    mistake_counts: Dict[str, int]
    other_mistake_notes: int
    intervention_counts: Dict[str, int]
    stop_loss_interventions: int
    take_profit_interventions: int
    position_size_interventions: int
    premature_entries: int
    early_exits: int
    moved_stops: int
    oversized_risk: int
    off_plan_mistakes: int


def analyse_behaviour(trades: Iterable[Trade]) -> BehaviourReport:
    rows: List[Trade] = list(trades)

    planned = [trade for trade in rows if _is_planned(trade)]
    with_setup = [trade for trade in rows if trade.setup_id]

    followed = [trade for trade in rows if trade.plan_followed is True]
    not_followed = [trade for trade in rows if trade.plan_followed is False]

    setup_recorded = [
        trade
        for trade in with_setup
        if trade.plan_followed is not None
    ]
    setup_followed = [
        trade for trade in setup_recorded if trade.plan_followed is True
    ]

    emotions: Dict[str, int] = {}
    confidence: Dict[int, int] = {}
    exit_reasons: Dict[str, int] = {}
    for trade in rows:
        if trade.entry_emotion:
            emotions[trade.entry_emotion] = emotions.get(trade.entry_emotion, 0) + 1
        if trade.confidence is not None:
            confidence[trade.confidence] = confidence.get(trade.confidence, 0) + 1
        if trade.exit_reason:
            exit_reasons[trade.exit_reason] = exit_reasons.get(trade.exit_reason, 0) + 1

    mistakes: Dict[str, int] = {}
    interventions: Dict[str, int] = {}
    other_mistake_notes = 0

    for trade in rows:
        for event in trade.events.all():
            if event.event_type == TradeEvent.EventType.MISTAKE:
                category = event.mistake_type or "UNSPECIFIED"
                mistakes[category] = mistakes.get(category, 0) + 1
                if (
                    event.mistake_type == TradeEvent.MistakeType.OTHER
                    and (event.note or "").strip()
                ):
                    other_mistake_notes += 1
            if event.event_type in INTERVENTION_TYPES:
                interventions[event.event_type] = (
                    interventions.get(event.event_type, 0) + 1
                )

    return BehaviourReport(
        total_trades=len(rows),
        planned_trades=len(planned),
        unplanned_trades=len(rows) - len(planned),
        plan_recorded=len(followed) + len(not_followed),
        plan_followed=len(followed),
        plan_not_followed=len(not_followed),
        plan_adherence=rate(
            len(followed),
            len(followed) + len(not_followed),
            reason="No trades have a recorded plan-followed value.",
        ),
        with_setup=len(with_setup),
        without_setup=len(rows) - len(with_setup),
        setup_usage=rate(
            len(with_setup),
            len(rows),
            reason="No trades to analyse.",
        ),
        setup_plan_sample=len(setup_recorded),
        setup_plan_followed=len(setup_followed),
        setup_adherence=rate(
            len(setup_followed),
            len(setup_recorded),
            reason="No setup-linked trades have a recorded plan-followed value.",
        ),
        entry_reason_recorded=sum(
            1 for trade in rows if (trade.entry_reason or "").strip()
        ),
        entry_emotion_counts=dict(sorted(emotions.items())),
        confidence_counts=dict(sorted(confidence.items())),
        exit_reason_counts=dict(sorted(exit_reasons.items())),
        mistake_counts=dict(sorted(mistakes.items())),
        other_mistake_notes=other_mistake_notes,
        intervention_counts=dict(sorted(interventions.items())),
        stop_loss_interventions=interventions.get(
            TradeEvent.EventType.SL_CHANGE, 0
        ),
        take_profit_interventions=interventions.get(
            TradeEvent.EventType.TP_CHANGE, 0
        ),
        position_size_interventions=interventions.get(
            TradeEvent.EventType.POSITION_SIZE_CHANGE, 0
        ),
        premature_entries=mistakes.get(
            TradeEvent.MistakeType.PREMATURE_ENTRY, 0
        ),
        early_exits=mistakes.get(TradeEvent.MistakeType.EARLY_EXIT, 0),
        moved_stops=mistakes.get(TradeEvent.MistakeType.MOVED_STOP, 0),
        oversized_risk=mistakes.get(TradeEvent.MistakeType.OVERSIZED_RISK, 0),
        off_plan_mistakes=mistakes.get(TradeEvent.MistakeType.OFF_PLAN, 0),
    )


def _is_planned(trade: Trade) -> bool:
    return any(getattr(trade, field) is not None for field in PLANNED_FIELDS)
