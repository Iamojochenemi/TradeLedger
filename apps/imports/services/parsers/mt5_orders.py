"""MT5 history export of orders.

An order row is not an execution: it records what was requested and, for filled
or cancelled orders, when it finished. Stage 6 only stages it.

The orders report repeats column names: the on-screen view and the exported
report list a setup time and a done time (both ``Time``), and may list both the
requested and the executed price (both ``Price``). This parser resolves the
first occurrence as setup/requested and the second as done/executed, while also
accepting descriptive aliases such as ``Open Time``/``Done Time``.

Columns understood: Time (or Open Time/Setup Time), Order (or Ticket), Symbol,
Type, Volume, Price (or Open Price/Requested Price), S/L, T/P, a second Time
(Done Time/Close Time/Execution Time), a second Price (Close Price/Execution
Price), State/Status and Comment. Order, Symbol, Type and Volume are required.
"""

from __future__ import annotations

from datetime import tzinfo
from decimal import Decimal
from typing import Dict, List, Optional, Sequence

from apps.imports.services.parsers.base import BaseParser, ParseOutcome
from apps.imports.services.parsers.mt5_deals import (
    parse_broker_time,
    parse_number,
)
from apps.imports.services.parsing import ReadRow, normalise_headers

ORDER_TYPES = {
    "buy": "BUY",
    "sell": "SELL",
    "buy limit": "BUY_LIMIT",
    "buy stop": "BUY_STOP",
    "buy stop limit": "BUY_STOP_LIMIT",
    "sell limit": "SELL_LIMIT",
    "sell stop": "SELL_STOP",
    "sell stop limit": "SELL_STOP_LIMIT",
}

PENDING_ORDER_TYPES = {
    "BUY_LIMIT",
    "BUY_STOP",
    "BUY_STOP_LIMIT",
    "SELL_LIMIT",
    "SELL_STOP",
    "SELL_STOP_LIMIT",
}

CORE_HEADERS = ["symbol", "type", "volume"]


class _BadPrice(ValueError):
    """A price cell was present but not a number."""


def _normalise_type(value: str) -> str:
    return " ".join(
        (value or "").lower().replace("_", " ").replace("-", " ").split()
    )


def _first_index(headers: Sequence[str], *names: str) -> int:
    for name in names:
        if name in headers:
            return headers.index(name)
    return -1


def _all_indices(headers: Sequence[str], name: str) -> List[int]:
    return [index for index, header in enumerate(headers) if header == name]


def _cell(row: ReadRow, index: int) -> str:
    if index < 0 or index >= len(row.raw):
        return ""
    return row.raw[index]


class MT5OrdersParser(BaseParser):
    name = "mt5_orders"
    version = "1.0.0"

    required_headers = CORE_HEADERS
    header_patterns = [
        ["time", "order", "symbol", "type", "volume"],
        ["time", "ticket", "symbol", "type", "volume"],
        ["open time", "order", "symbol", "type", "volume"],
        ["open time", "ticket", "symbol", "type", "volume"],
        ["setup time", "order", "symbol", "type", "volume"],
        ["setup time", "ticket", "symbol", "type", "volume"],
    ]
    identifying_headers = ["order", "ticket"]
    field_names = [
        "setup_time",
        "done_time",
        "symbol",
        "order_type",
        "deal_direction",
        "volume",
        "requested_price",
        "executed_price",
        "stop_loss",
        "take_profit",
        "state",
        "external_order_ticket",
        "comment",
    ]

    def recognises(self, headers: Sequence[str]) -> bool:
        # A deals export also carries an Order column; Deal/Direction means it
        # belongs to the deals parser, even when a required deals column is absent.
        normalised = set(normalise_headers(headers))
        if "deal" in normalised or "direction" in normalised:
            return False
        return super().recognises(headers)

    def row_identity(self, outcome: ParseOutcome) -> tuple:
        return (str(outcome.fields.get("external_order_ticket", "")),)

    def parse_row(
        self,
        row: ReadRow,
        headers: Sequence[str],
        *,
        tz: tzinfo,
    ) -> Optional[ParseOutcome]:
        normalised = normalise_headers(headers)

        ticket_index = _first_index(normalised, "order", "ticket", "order id")
        symbol_index = _first_index(normalised, "symbol")
        type_index = _first_index(normalised, "type")
        volume_index = _first_index(normalised, "volume")

        time_indices = _all_indices(normalised, "time")
        setup_index = _first_index(normalised, "setup time", "open time")
        done_index = _first_index(normalised, "done time", "close time", "execution time")
        if setup_index == -1 and time_indices:
            setup_index = time_indices[0]
        if done_index == -1 and len(time_indices) > 1:
            done_index = time_indices[1]
        if done_index == setup_index:
            done_index = -1

        price_indices = _all_indices(normalised, "price")
        requested_index = _first_index(normalised, "requested price", "open price")
        executed_index = _first_index(
            normalised, "executed price", "close price", "execution price"
        )
        if requested_index == -1 and price_indices:
            requested_index = price_indices[0]
        if executed_index == -1 and len(price_indices) > 1:
            executed_index = price_indices[1]
        if requested_index == -1:
            requested_index = executed_index
            executed_index = -1

        ticket = _cell(row, ticket_index).strip()
        symbol = _cell(row, symbol_index).strip().upper()
        order_type = ORDER_TYPES.get(_normalise_type(_cell(row, type_index)))
        volume = parse_number(_cell(row, volume_index))

        if not ticket or not symbol or order_type is None:
            return None
        if volume is None or volume <= 0:
            return None

        setup_time = parse_broker_time(_cell(row, setup_index), tz)
        if setup_time is None:
            return None

        done_raw = _cell(row, done_index).strip()
        done_time = None
        if done_raw:
            done_time = parse_broker_time(done_raw, tz)
            if done_time is None:
                return None

        try:
            requested_price = _optional_price(_cell(row, requested_index))
            executed_price = _optional_price(_cell(row, executed_index))
            stop_loss = _optional_price(
                _cell(row, _first_index(normalised, "s/l", "sl", "stop loss"))
            )
            take_profit = _optional_price(
                _cell(row, _first_index(normalised, "t/p", "tp", "take profit"))
            )
        except _BadPrice:
            return None

        state = _cell(row, _first_index(normalised, "state", "status")).strip()
        comment = _cell(row, _first_index(normalised, "comment")).strip()

        fields: Dict[str, object] = {
            "setup_time": setup_time.isoformat(),
            "done_time": done_time.isoformat() if done_time else "",
            "symbol": symbol,
            "order_type": order_type,
            "deal_direction": "BUY" if order_type.startswith("BUY") else "SELL",
            "volume": volume,
            "requested_price": requested_price,
            "executed_price": executed_price,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
            "state": state,
            "external_order_ticket": ticket,
            "comment": comment,
        }

        warnings: List[str] = []
        if order_type in PENDING_ORDER_TYPES:
            warnings.append(
                "Pending order; it becomes an execution only if triggered."
            )
        if state.lower() in ("canceled", "cancelled", "rejected"):
            warnings.append(f"Order state is {state}; no execution resulted.")

        return ParseOutcome(fields=fields, warnings=tuple(warnings))


def _optional_price(value: str) -> Optional[Decimal]:
    """Blank, ``Market`` or zero means no price; a bad value invalidates the row."""
    text = (value or "").strip()
    if not text:
        return None
    if text.lower() == "market":
        return None
    price = parse_number(text)
    if price is None:
        raise _BadPrice(text)
    if price == 0:
        return None
    return price
