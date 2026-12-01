from datetime import timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from apps.imports.services.parsers import get_registry
from apps.imports.services.parsers.mt5_orders import MT5OrdersParser
from apps.imports.services.parsing import ReadRow

BROKER_TZ = timezone(timedelta(hours=2))

# The exported orders report repeats Time (setup/done) and Price (requested/executed).
HEADER = [
    "Time",
    "Order",
    "Symbol",
    "Type",
    "Volume",
    "Price",
    "S/L",
    "T/P",
    "Time",
    "Price",
    "State",
    "Comment",
]

ORDER_ROW = [
    "2024.01.15 09:00:00",
    "7001",
    "EURUSD",
    "buy limit",
    "0.20",
    "1.09500",
    "1.09000",
    "1.11000",
    "2024.01.15 15:00:00",
    "1.09600",
    "Filled",
    "breakout",
]


def _row(raw, *, linenumber=1):
    return ReadRow(raw=list(raw), linenumber=linenumber, file_offset_bytes=0)


def _parse(raw=ORDER_ROW, header=HEADER, tz=BROKER_TZ):
    return MT5OrdersParser().parse_row(_row(raw), header, tz=tz)


class MT5OrdersParserTests(SimpleTestCase):
    def test_field_header(self):
        self.assertEqual(
            MT5OrdersParser().field_header(),
            [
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
            ],
        )

    def test_recognises_duplicate_time_header(self):
        self.assertTrue(MT5OrdersParser().recognises(HEADER))

    def test_recognises_descriptive_alias_header(self):
        header = [
            "Open Time",
            "Ticket",
            "Symbol",
            "Type",
            "Volume",
            "Open Price",
            "S/L",
            "T/P",
            "Close Time",
            "Close Price",
        ]
        self.assertTrue(MT5OrdersParser().recognises(header))

    def test_does_not_recognise_a_deals_header(self):
        header = ["Time", "Deal", "Symbol", "Type", "Direction", "Volume", "Price"]
        self.assertFalse(MT5OrdersParser().recognises(header))

    def test_parse_row_with_duplicate_columns(self):
        outcome = _parse()

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["setup_time"], "2024-01-15T07:00:00+00:00")
        self.assertEqual(outcome.fields["done_time"], "2024-01-15T13:00:00+00:00")
        self.assertEqual(outcome.fields["symbol"], "EURUSD")
        self.assertEqual(outcome.fields["order_type"], "BUY_LIMIT")
        self.assertEqual(outcome.fields["deal_direction"], "BUY")
        self.assertEqual(outcome.fields["volume"], Decimal("0.20"))
        self.assertEqual(outcome.fields["requested_price"], Decimal("1.09500"))
        self.assertEqual(outcome.fields["executed_price"], Decimal("1.09600"))
        self.assertEqual(outcome.fields["stop_loss"], Decimal("1.09000"))
        self.assertEqual(outcome.fields["take_profit"], Decimal("1.11000"))
        self.assertEqual(outcome.fields["state"], "Filled")
        self.assertEqual(outcome.fields["external_order_ticket"], "7001")
        self.assertEqual(outcome.fields["comment"], "breakout")

    def test_parse_row_with_descriptive_aliases(self):
        header = [
            "Open Time",
            "Ticket",
            "Symbol",
            "Type",
            "Volume",
            "Open Price",
            "S/L",
            "T/P",
            "Close Time",
            "Close Price",
        ]
        raw = [
            "2024.01.15 09:00:00",
            "7001",
            "EURUSD",
            "sell stop",
            "0.20",
            "1.09500",
            "1.10000",
            "1.08000",
            "2024.01.15 11:00:00",
            "1.09400",
        ]

        outcome = _parse(raw=raw, header=header)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["done_time"], "2024-01-15T09:00:00+00:00")
        self.assertEqual(outcome.fields["executed_price"], Decimal("1.09400"))

    def test_single_time_column_leaves_done_time_empty(self):
        header = ["Time", "Order", "Symbol", "Type", "Volume", "Price"]
        raw = ["2024.01.15 09:00:00", "1", "EURUSD", "buy", "0.1", "1.1"]

        outcome = _parse(raw=raw, header=header)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["done_time"], "")

    def test_blank_done_time_is_allowed(self):
        raw = [*ORDER_ROW]
        raw[8] = ""

        outcome = _parse(raw=raw)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["done_time"], "")

    def test_invalid_done_time_invalidates_the_row(self):
        raw = [*ORDER_ROW]
        raw[8] = "not-a-time"
        self.assertIsNone(_parse(raw=raw))

    def test_market_price_is_not_a_number(self):
        header = ["Time", "Order", "Symbol", "Type", "Volume", "Price"]
        raw = ["2024.01.15 09:00:00", "1", "EURUSD", "buy", "0.1", "Market"]

        outcome = _parse(raw=raw, header=header)

        self.assertIsNotNone(outcome)
        self.assertIsNone(outcome.fields["requested_price"])
        self.assertIsNone(outcome.fields["executed_price"])

    def test_bad_price_invalidates_the_row(self):
        raw = [*ORDER_ROW]
        raw[5] = "abc"
        self.assertIsNone(_parse(raw=raw))

    def test_zero_stop_loss_and_take_profit_mean_unset(self):
        raw = [*ORDER_ROW]
        raw[6] = "0.00000"
        raw[7] = "0.00000"

        outcome = _parse(raw=raw)

        self.assertIsNotNone(outcome)
        self.assertIsNone(outcome.fields["stop_loss"])
        self.assertIsNone(outcome.fields["take_profit"])

    def test_pending_order_type_carries_a_warning(self):
        outcome = _parse()

        self.assertTrue(any("Pending order" in w for w in outcome.warnings))

    def test_canceled_order_carries_a_warning(self):
        raw = [*ORDER_ROW]
        raw[10] = "Canceled"

        outcome = _parse(raw=raw)

        self.assertTrue(any("Canceled" in w for w in outcome.warnings))

    def test_canceled_with_american_spelling(self):
        raw = [*ORDER_ROW]
        raw[10] = "Cancelled"

        outcome = _parse(raw=raw)

        self.assertTrue(any("Cancelled" in w for w in outcome.warnings))

    def test_unknown_order_type_is_unsupported(self):
        raw = [*ORDER_ROW]
        raw[3] = "sideways"
        self.assertIsNone(_parse(raw=raw))

    def test_missing_ticket_is_unsupported(self):
        raw = [*ORDER_ROW]
        raw[1] = ""
        self.assertIsNone(_parse(raw=raw))

    def test_missing_symbol_is_unsupported(self):
        raw = [*ORDER_ROW]
        raw[2] = ""
        self.assertIsNone(_parse(raw=raw))

    def test_non_positive_volume_is_unsupported(self):
        raw = [*ORDER_ROW]
        raw[4] = "0"
        self.assertIsNone(_parse(raw=raw))

    def test_unparseable_volume_is_unsupported(self):
        raw = [*ORDER_ROW]
        raw[4] = "abc"
        self.assertIsNone(_parse(raw=raw))

    def test_missing_required_column_means_no_row(self):
        header = [h for h in HEADER if h != "Volume"]
        self.assertIsNone(_parse(header=header))

    def test_timestamp_uses_the_broker_offset(self):
        outcome = _parse(tz=timezone(timedelta(hours=-5)))
        self.assertEqual(outcome.fields["setup_time"], "2024-01-15T14:00:00+00:00")

    def test_row_identity_is_the_order_ticket(self):
        self.assertEqual(MT5OrdersParser().row_identity(_parse()), ("7001",))


class RegistrySelectionTests(SimpleTestCase):
    def test_deals_header_selects_the_deals_parser(self):
        header = ["Time", "Deal", "Symbol", "Type", "Direction", "Volume", "Price"]
        parser = get_registry().lookup(header)
        self.assertEqual(parser.name, "mt5_deals")

    def test_orders_header_selects_the_orders_parser(self):
        parser = get_registry().lookup(HEADER)
        self.assertEqual(parser.name, "mt5_orders")

    def test_orders_parser_can_be_hinted(self):
        parser = get_registry().lookup(HEADER, hint="mt5_orders")
        self.assertEqual(parser.name, "mt5_orders")
