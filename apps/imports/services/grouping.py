"""Group broker deals into trade episodes.

A TradeLedger trade is an episode, not one deal. Grouping prefers MT5 position
identifiers. Files without them fall back to a running signed-volume episode per
symbol. A netting reversal keeps one episode even when MT5 starts a new position
identifier at the exact moment the previous position flattens (decision D2).

Only the deals export is grouped. Orders are intent and never become executions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Dict, Iterable, List

from apps.imports.services.import_rows import Deal

ZERO = Decimal("0")
ENTRY_CLASSIFICATIONS = ("IN", "INOUT")
EXIT_CLASSIFICATIONS = ("OUT", "INOUT", "OUT_BY")


@dataclass
class PositionGroup:
    key: str
    symbol: str
    direction: str
    deals: List[Deal] = field(default_factory=list)
    position_ids: List[str] = field(default_factory=list)
    start: datetime | None = None
    end: datetime | None = None
    entry_volume: Decimal = ZERO
    exit_volume: Decimal = ZERO
    net_volume: Decimal = ZERO
    is_reversal: bool = False
    unsupported_reason: str = ""

    @property
    def deal_count(self) -> int:
        return len(self.deals)

    @property
    def is_closed(self) -> bool:
        return self.net_volume == ZERO

    @property
    def is_executable(self) -> bool:
        return not self.unsupported_reason

    @property
    def tickets(self) -> List[str]:
        return [deal.ticket for deal in self.deals]

    @property
    def row_numbers(self) -> List[int]:
        return [deal.row_number for deal in self.deals]


def group_deals(deals: Iterable[Deal]) -> List[PositionGroup]:
    """Return deterministic position groups in chronological order."""
    ordered = sorted(deals, key=lambda deal: (deal.executed_at, deal.ticket))
    if not ordered:
        return []

    if all(deal.position_id for deal in ordered):
        groups = _group_by_position(ordered)
        groups = _merge_immediate_reversals(groups)
    else:
        groups = _group_by_episode(ordered)

    return groups


def _group_by_position(deals: List[Deal]) -> List[PositionGroup]:
    buckets: Dict[str, List[Deal]] = {}
    for deal in deals:
        buckets.setdefault(deal.position_id, []).append(deal)

    groups = [
        _make_group(f"position:{position_id}", bucket)
        for position_id, bucket in buckets.items()
    ]
    return sorted(groups, key=lambda group: (group.start, group.key))


def _group_by_episode(deals: List[Deal]) -> List[PositionGroup]:
    """Running signed-volume episodes per symbol, used when IDs are absent."""
    by_symbol: Dict[str, List[Deal]] = {}
    for deal in deals:
        by_symbol.setdefault(deal.symbol, []).append(deal)

    groups: List[PositionGroup] = []
    for symbol, symbol_deals in by_symbol.items():
        current: List[Deal] = []
        net = ZERO
        episode_index = 0
        for deal in symbol_deals:
            if current and net == ZERO:
                groups.append(
                    _make_group(f"episode:{symbol}:{episode_index}", current)
                )
                episode_index += 1
                current = []
                net = ZERO
            current.append(deal)
            net += _contribution(deal)
        if current:
            groups.append(_make_group(f"episode:{symbol}:{episode_index}", current))

    return sorted(groups, key=lambda group: (group.start, group.key))


def _merge_immediate_reversals(groups: List[PositionGroup]) -> List[PositionGroup]:
    """Keep one episode when a position flips at the instant it flattens."""
    merged: List[PositionGroup] = []
    for group in groups:
        if merged:
            previous = merged[-1]
            if (
                previous.symbol == group.symbol
                and previous.is_closed
                and previous.end == group.start
                and previous.direction != group.direction
                and set(previous.position_ids).isdisjoint(group.position_ids)
            ):
                merged[-1] = _make_group(previous.key, previous.deals + group.deals)
                continue
        merged.append(group)
    return merged


def _make_group(key: str, deals: List[Deal]) -> PositionGroup:
    ordered = sorted(deals, key=lambda deal: (deal.executed_at, deal.ticket))
    first = ordered[0]

    entry_deals = [
        deal for deal in ordered if deal.classification in ENTRY_CLASSIFICATIONS
    ]
    direction = entry_deals[0].direction if entry_deals else first.direction

    entry_volume = sum(
        (deal.volume for deal in ordered if deal.classification in ENTRY_CLASSIFICATIONS),
        ZERO,
    )
    exit_volume = sum(
        (deal.volume for deal in ordered if deal.classification in EXIT_CLASSIFICATIONS),
        ZERO,
    )

    net = ZERO
    previous_sign = 0
    is_reversal = False
    for deal in ordered:
        net += _contribution(deal)
        sign = (net > ZERO) - (net < ZERO)
        if sign and previous_sign and sign != previous_sign:
            is_reversal = True
        if sign:
            previous_sign = sign

    group = PositionGroup(
        key=key,
        symbol=first.symbol,
        direction=direction,
        deals=ordered,
        position_ids=sorted(
            {deal.position_id for deal in ordered if deal.position_id}
        ),
        start=ordered[0].executed_at,
        end=ordered[-1].executed_at,
        entry_volume=entry_volume,
        exit_volume=exit_volume,
        net_volume=net,
        is_reversal=is_reversal,
    )

    if any(deal.classification == "OUT_BY" for deal in ordered):
        group.unsupported_reason = (
            "Contains an out-by deal. Cross-position out-by closes cannot be "
            "represented without duplicating deal rows; exclude this group or "
            "split the export."
        )
    elif not entry_deals:
        group.unsupported_reason = (
            "Starts with an exit deal and has no opening deal in this file."
        )
    elif exit_volume > entry_volume:
        group.unsupported_reason = (
            "Exit volume exceeds entry volume; the sequence cannot be reconciled."
        )

    return group


def _contribution(deal: Deal) -> Decimal:
    sign = Decimal("1") if deal.direction == "BUY" else Decimal("-1")
    if deal.classification in ("IN", "INOUT", "OUT"):
        return sign * deal.volume
    # OUT_BY groups are rejected; keep their net contribution out of the maths.
    return ZERO
