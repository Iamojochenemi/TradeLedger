"""Fixtures for Stage 7 grouping, preview and commit tests."""

from datetime import datetime, timezone
from decimal import Decimal

from apps.imports.models import ImportBatch
from apps.imports.services.import_rows import Deal
from apps.imports.tests.support import make_batch

HEADER = (
    "Time,Deal,Position,Symbol,Type,Direction,Volume,Price,Order,"
    "Commission,Swap,Profit,Balance,Comment"
)


def deal_row(
    time="2024.01.15 12:30:00",
    ticket="1001",
    position="555",
    symbol="EURUSD",
    side="buy",
    classification="in",
    volume="0.10",
    price="1.10000",
    order="500",
    commission="-0.50",
    swap="0.00",
    profit="0.00",
    comment="",
):
    return ",".join(
        [
            time,
            ticket,
            position,
            symbol,
            side,
            classification,
            volume,
            price,
            order,
            commission,
            swap,
            profit,
            "10000.00",
            comment,
        ]
    )


def csv_text(*rows, header=HEADER):
    return header + "\n" + "\n".join(rows) + "\n"


def parsed_batch(account, *rows, **overrides):
    values = {
        "status": ImportBatch.Status.PARSED,
        "parser_identifier": "mt5_deals",
    }
    values.update(overrides)
    return make_batch(account, csv_text=csv_text(*rows), **values)


def make_deal(
    *,
    ticket="1",
    position_id="",
    symbol="EURUSD",
    direction="BUY",
    classification="IN",
    executed_at=None,
    volume="0.10",
    price="1.10000",
    row_number=2,
):
    return Deal(
        row_number=row_number,
        executed_at=executed_at or datetime(2024, 1, 15, 10, 0, tzinfo=timezone.utc),
        ticket=ticket,
        order_ticket="",
        position_id=position_id,
        symbol=symbol,
        direction=direction,
        classification=classification,
        price=Decimal(price),
        volume=Decimal(volume),
        commission=Decimal("0"),
        swap=Decimal("0"),
        profit=Decimal("0"),
        comment="",
        broker_time="",
    )


def utc(hour, minute=0, day=15):
    return datetime(2024, 1, day, hour, minute, tzinfo=timezone.utc)
