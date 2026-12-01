"""Import preview: duplicates, manual overlap, unsupported groups and exclusions.

The preview is derived deterministically from the retained file plus the current
database, so nothing is persisted between preview and commit. Excluded groups are
supplied by key and re-checked at commit time; the client's counts are never
trusted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Sequence

from apps.imports.services.grouping import PositionGroup, group_deals
from apps.imports.services.import_rows import ParsedDeals, load_deals
from apps.journal.models import Trade, TradeExecution

WARNING_LIMIT = 100


@dataclass
class GroupPreview:
    group: PositionGroup
    excluded: bool
    overlapping_trade_ids: List[int] = field(default_factory=list)

    @property
    def executable(self) -> bool:
        return self.group.is_executable and not self.excluded

    @property
    def status_label(self) -> str:
        if self.excluded:
            return "Excluded"
        if not self.group.is_executable:
            return "Unsupported"
        if self.overlapping_trade_ids:
            return "Overlap"
        return "Ready"


@dataclass
class Preview:
    batch: object
    parsed: ParsedDeals = field(default_factory=ParsedDeals)
    groups: List[GroupPreview] = field(default_factory=list)
    excluded_keys: FrozenSet[str] = frozenset()
    duplicate_tickets: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    error: str = ""

    @property
    def records_detected(self) -> int:
        return self.parsed.total_rows

    @property
    def invalid_records(self) -> int:
        return len(self.parsed.invalid_rows)

    @property
    def valid_records(self) -> int:
        return len(self.parsed.deals)

    @property
    def duplicate_records(self) -> int:
        return len(self.duplicate_tickets)

    @property
    def executable_groups(self) -> List[GroupPreview]:
        return [group for group in self.groups if group.executable]

    @property
    def unsupported_groups(self) -> List[GroupPreview]:
        return [group for group in self.groups if not group.group.is_executable]

    @property
    def excluded_groups(self) -> List[GroupPreview]:
        return [group for group in self.groups if group.excluded]

    @property
    def overlapping_groups(self) -> List[GroupPreview]:
        return [group for group in self.groups if group.overlapping_trade_ids]

    @property
    def trades_expected(self) -> int:
        return len(self.executable_groups)

    @property
    def executions_expected(self) -> int:
        return sum(group.group.deal_count for group in self.executable_groups)

    @property
    def nothing_selected(self) -> bool:
        return not self.executable_groups


def build_preview(
    batch,
    excluded_keys: Sequence[str] = (),
) -> Preview:
    """Build the reconciliation preview for a parsed deals batch."""
    excluded = frozenset(excluded_keys)
    parsed = load_deals(batch)
    preview = Preview(batch=batch, parsed=parsed, excluded_keys=excluded)

    if parsed.error:
        preview.error = parsed.error
        return preview

    existing_tickets = _existing_tickets(
        batch, [deal.ticket for deal in parsed.deals]
    )

    fresh_deals = []
    seen_tickets = set()
    repeated_tickets = []
    for deal in parsed.deals:
        if deal.ticket in existing_tickets:
            preview.duplicate_tickets.append(deal.ticket)
            continue
        if deal.ticket in seen_tickets:
            preview.duplicate_tickets.append(deal.ticket)
            if deal.ticket not in repeated_tickets:
                repeated_tickets.append(deal.ticket)
            continue
        seen_tickets.add(deal.ticket)
        fresh_deals.append(deal)

    if repeated_tickets:
        preview.warnings.append(
            "Deal ticket(s) repeated in this file; only the first row was used: "
            + ", ".join(repeated_tickets[:10])
            + (" …" if len(repeated_tickets) > 10 else "")
        )

    groups = group_deals(fresh_deals)
    manual_spans = _manual_spans(batch.account, {group.symbol for group in groups})

    for group in groups:
        overlaps = _overlapping_trade_ids(group, manual_spans)
        preview.groups.append(
            GroupPreview(
                group=group,
                excluded=group.key in excluded,
                overlapping_trade_ids=overlaps,
            )
        )

    for group in preview.unsupported_groups:
        preview.warnings.append(
            f"{group.group.symbol} ({group.group.key}): {group.group.unsupported_reason}"
        )
    for group in preview.overlapping_groups:
        preview.warnings.append(
            f"{group.group.symbol} ({group.group.key}) overlaps manual trade(s): "
            + ", ".join(f"#{trade_id}" for trade_id in group.overlapping_trade_ids)
            + "."
        )
    preview.warnings.extend(parsed.warnings)
    preview.warnings = preview.warnings[:WARNING_LIMIT]

    return preview


def _existing_tickets(batch, tickets: Sequence[str]) -> set:
    """Existing tickets for the account, queried in bounded chunks.

    A 2 MiB export can hold far more deals than one SQLite ``IN`` list should
    carry, so the lookup is split into stable-sized batches.
    """
    unique_tickets = list(dict.fromkeys(tickets))
    if not unique_tickets:
        return set()

    found = set()
    chunk_size = 900
    for start in range(0, len(unique_tickets), chunk_size):
        found.update(
            TradeExecution.objects.filter(
                account=batch.account,
                external_deal_ticket__in=unique_tickets[start : start + chunk_size],
            ).values_list("external_deal_ticket", flat=True)
        )
    return found


def _manual_spans(account, symbols: set) -> Dict[int, tuple]:
    """Span of each manual trade's executions, keyed by trade id."""
    if not symbols:
        return {}

    rows = (
        TradeExecution.objects.filter(
            account=account,
            trade__source=Trade.Source.MANUAL,
            trade__symbol__in=symbols,
        )
        .select_related("trade")
        .order_by("executed_at", "id")
    )

    spans: Dict[int, tuple] = {}
    for execution in rows:
        symbol = execution.trade.symbol
        key = execution.trade_id
        current = spans.get(key)
        if current is None:
            spans[key] = (symbol, execution.executed_at, execution.executed_at)
        else:
            spans[key] = (
                symbol,
                min(current[1], execution.executed_at),
                max(current[2], execution.executed_at),
            )
    return spans


def _overlapping_trade_ids(group: PositionGroup, spans: Dict[int, tuple]) -> List[int]:
    overlapping = []
    for trade_id, (symbol, start, end) in spans.items():
        if symbol != group.symbol:
            continue
        if group.start <= end and group.end >= start:
            overlapping.append(trade_id)
    return sorted(overlapping)
