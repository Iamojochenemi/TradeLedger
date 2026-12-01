"""Typed deal rows read from a retained import file.

Stage 6 reports counts from the parse; Stage 7 needs the actual rows to group,
reconcile and commit. Rows are re-read from the retained file on every request,
so nothing depends on transient state.

Only the deals parser can be committed: orders describe intent, not financial
executions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from apps.imports.services.parsers import get_registry
from apps.imports.services.parsing import (
    EmptyFile,
    TruncatedFile,
    UnreadableFile,
)
from apps.imports.services.staging import read_batch
from apps.imports.services.timezones import BrokerTimezoneError, resolve_broker_timezone

COMMITTABLE_PARSER = "mt5_deals"


@dataclass(frozen=True)
class Deal:
    """One broker deal, typed for grouping and commit."""

    row_number: int
    executed_at: datetime
    ticket: str
    order_ticket: str
    position_id: str
    symbol: str
    direction: str
    classification: str
    price: Decimal
    volume: Decimal
    commission: Decimal
    swap: Decimal
    profit: Decimal
    comment: str
    broker_time: str

    @property
    def key(self) -> tuple:
        return (self.executed_at, self.ticket)

    def raw_data(self) -> Dict[str, Any]:
        """JSON-safe source values kept on the execution for audit."""
        return {
            "row": self.row_number,
            "broker_time": self.broker_time,
            "executed_at": self.executed_at.isoformat(),
            "deal": self.ticket,
            "order": self.order_ticket,
            "position": self.position_id,
            "symbol": self.symbol,
            "type": self.direction,
            "classification": self.classification,
            "volume": str(self.volume),
            "price": str(self.price),
            "commission": str(self.commission),
            "swap": str(self.swap),
            "profit": str(self.profit),
            "comment": self.comment,
        }


@dataclass
class ParsedDeals:
    parser_name: str = ""
    total_rows: int = 0
    deals: List[Deal] = field(default_factory=list)
    invalid_rows: List[int] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    error: Optional[str] = None


def load_deals(batch) -> ParsedDeals:
    """Parse the batch's retained file into typed deals."""
    try:
        read_result = read_batch(batch)
    except (EmptyFile, TruncatedFile, UnreadableFile) as exc:
        return ParsedDeals(error=str(exc))

    try:
        tz = resolve_broker_timezone(batch.account)
    except BrokerTimezoneError as exc:
        return ParsedDeals(error=str(exc))

    registry = get_registry()
    parser = registry.lookup(
        read_result.header, hint=batch.parser_identifier or None
    )
    if parser is None:
        return ParsedDeals(
            total_rows=len(read_result.rows),
            error=registry.explain(
                read_result.header, hint=batch.parser_identifier or None
            ),
        )
    if parser.name != COMMITTABLE_PARSER:
        return ParsedDeals(
            parser_name=parser.name,
            total_rows=len(read_result.rows),
            error=(
                "This file was parsed as an orders export. Orders describe "
                "intent and cannot be committed as executions; import a deals "
                "export instead."
            ),
        )

    result = ParsedDeals(
        parser_name=parser.name,
        total_rows=len(read_result.rows),
    )
    for row in read_result.rows:
        outcome = parser.parse_row(row, read_result.header, tz=tz)
        if outcome is None:
            result.invalid_rows.append(row.linenumber)
            continue
        result.warnings.extend(outcome.warnings)
        result.deals.append(_to_deal(row.linenumber, outcome.fields))

    return result


def _to_deal(row_number: int, fields: Dict[str, Any]) -> Deal:
    return Deal(
        row_number=row_number,
        executed_at=datetime.fromisoformat(fields["executed_at"]),
        ticket=fields["external_deal_ticket"],
        order_ticket=fields["external_order_ticket"],
        position_id=fields["external_position_id"],
        symbol=fields["symbol"],
        direction=fields["deal_direction"],
        classification=fields["entry_classification"],
        price=fields["price"],
        volume=fields["volume"],
        commission=fields["commission"],
        swap=fields["swap"],
        profit=fields["profit"],
        comment=fields["comment"],
        broker_time=fields["broker_time"],
    )
