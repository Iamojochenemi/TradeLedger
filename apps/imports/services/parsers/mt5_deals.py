"""MT5 history export of deals.

Supported columns (any CSV dialect the prober can read — tab, comma or
semicolon): Time, Deal, Symbol, Type, Direction, Volume, Price, Order,
Commission, Swap, Profit, Balance, Comment. ``Order`` and ``Position`` are
optional; the rest of the required columns are listed in ``required_headers``.

Timestamps are broker-local and are converted to UTC using the account's broker
zone or fixed offset. Numeric fields accept ``.`` or ``,`` decimals and thousands
separators. Stage 6 only stages rows; grouping into trade episodes is Stage 7.
"""

from __future__ import annotations

from datetime import datetime, timezone, tzinfo
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Sequence

from apps.imports.services.parsers.base import BaseParser, FieldMap, ParseOutcome
from apps.imports.services.parsing import ReadRow

TIME_FORMATS = (
    "%Y.%m.%d %H:%M:%S",
    "%Y.%m.%d %H:%M",
    "%Y.%m.%d",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)

DEAL_DIRECTIONS = {
    "buy": "BUY",
    "sell": "SELL",
}

ENTRY_CLASSIFICATIONS = {
    "in": "IN",
    "out": "OUT",
    "in/out": "INOUT",
    "inout": "INOUT",
    "in out": "INOUT",
    "out by": "OUT_BY",
    "outby": "OUT_BY",
    "out_by": "OUT_BY",
}


def parse_number(value: str) -> Optional[Decimal]:
    """Parse a broker number, normalising thousands and decimal separators.

    Both separators present: the right-most is the decimal separator.
    Comma only: three trailing digits mean thousands, otherwise decimal.
    """
    text = (value or "").strip().replace("\u00a0", "").replace(" ", "")
    if not text:
        return None

    has_comma = "," in text
    has_dot = "." in text

    if has_comma and has_dot:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif has_comma:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) != 3:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")

    try:
        return Decimal(text)
    except (InvalidOperation, ValueError):
        return None


def parse_broker_time(value: str, tz: tzinfo) -> Optional[datetime]:
    """Interpret a broker-local timestamp in ``tz`` and return it in UTC."""
    text = (value or "").strip()
    if not text or tz is None:
        return None

    local = None
    for fmt in TIME_FORMATS:
        try:
            local = datetime.strptime(text, fmt)
            break
        except ValueError:
            continue
    if local is None:
        return None

    try:
        aware = local.replace(tzinfo=tz)
        utc = aware.astimezone(timezone.utc)
    except (OverflowError, ValueError):
        return None

    # A local time skipped by a DST transition cannot be placed in UTC.
    if utc.astimezone(tz).replace(tzinfo=None) != local:
        return None
    return utc


class MT5DealsParser(BaseParser):
    name = "mt5_deals"
    version = "1.0.0"

    required_headers = [
        "time",
        "deal",
        "symbol",
        "type",
        "direction",
        "volume",
        "price",
    ]
    header_patterns = [required_headers]
    identifying_headers = ["deal"]
    field_names = [
        "executed_at",
        "symbol",
        "deal_direction",
        "entry_classification",
        "volume",
        "price",
        "commission",
        "swap",
        "profit",
        "external_deal_ticket",
        "external_order_ticket",
        "external_position_id",
        "comment",
        "broker_time",
    ]

    def __init__(self) -> None:
        self._map = FieldMap(
            {
                "time": "broker_time",
                "deal": "external_deal_ticket",
                "order": "external_order_ticket",
                "position": "external_position_id",
                "symbol": "symbol",
                "type": "type",
                "direction": "direction",
                "volume": "volume",
                "price": "price",
                "commission": "commission",
                "swap": "swap",
                "profit": "profit",
                "comment": "comment",
            },
            required=self.required_headers,
        )

    def row_identity(self, outcome: ParseOutcome) -> tuple:
        return (str(outcome.fields.get("external_deal_ticket", "")),)

    def parse_row(
        self,
        row: ReadRow,
        headers: Sequence[str],
        *,
        tz: tzinfo,
    ) -> Optional[ParseOutcome]:
        try:
            mapped = self._map.apply(row, headers=headers)
        except ValueError:
            return None

        deal_direction = DEAL_DIRECTIONS.get((mapped.get("type") or "").strip().lower())
        entry_classification = ENTRY_CLASSIFICATIONS.get(
            (mapped.get("direction") or "").strip().lower()
        )
        if deal_direction is None or entry_classification is None:
            return None

        ticket = (mapped.get("external_deal_ticket") or "").strip()
        symbol = (mapped.get("symbol") or "").strip().upper()
        if not ticket or not symbol:
            return None

        volume = parse_number(mapped.get("volume", ""))
        price = parse_number(mapped.get("price", ""))
        if volume is None or volume <= 0:
            return None
        if price is None or price <= 0:
            return None

        commission = _optional_amount(mapped.get("commission", ""))
        swap = _optional_amount(mapped.get("swap", ""))
        profit = _optional_amount(mapped.get("profit", ""))
        if commission is None or swap is None or profit is None:
            return None

        broker_time = (mapped.get("broker_time") or "").strip()
        executed_at = parse_broker_time(broker_time, tz)
        if executed_at is None:
            return None

        fields: Dict[str, Any] = {
            "executed_at": executed_at.isoformat(),
            "symbol": symbol,
            "deal_direction": deal_direction,
            "entry_classification": entry_classification,
            "volume": volume,
            "price": price,
            "commission": commission,
            "swap": swap,
            "profit": profit,
            "external_deal_ticket": ticket,
            "external_order_ticket": (mapped.get("external_order_ticket") or "").strip(),
            "external_position_id": (mapped.get("external_position_id") or "").strip(),
            "comment": (mapped.get("comment") or "").strip(),
            "broker_time": broker_time,
        }

        warnings: List[str] = []
        if entry_classification == "OUT_BY":
            warnings.append(
                "Out-by deal; its opposing position is resolved at preview."
            )

        return ParseOutcome(fields=fields, warnings=tuple(warnings))


def _optional_amount(value: str) -> Optional[Decimal]:
    """Blank money fields mean zero; an unparseable value invalidates the row."""
    if not (value or "").strip():
        return Decimal("0")
    return parse_number(value)
