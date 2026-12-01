from datetime import timedelta, timezone
from decimal import Decimal

from django.test import SimpleTestCase

from apps.imports.services.parsers import get_registry
from apps.imports.services.parsers.base import ParseOutcome, normalise_headers
from apps.imports.services.parsers.mt5_deals import (
    MT5DealsParser,
    parse_broker_time,
    parse_number,
)
from apps.imports.services.parsing import ReadRow

BROKER_TZ = timezone(timedelta(hours=2))

HEADER = [
    "Time",
    "Deal",
    "Symbol",
    "Type",
    "Direction",
    "Volume",
    "Price",
    "Order",
    "Commission",
    "Swap",
    "Profit",
    "Balance",
    "Comment",
]

DEAL_ROW = [
    "2024.01.15 12:30:00",
    "1001",
    "EURUSD",
    "buy",
    "in",
    "0.10",
    "1.10000",
    "500",
    "-0.50",
    "0.00",
    "0.00",
    "10000.00",
    "entry",
]


def _row(raw, *, linenumber=1, file_offset_bytes=0):
    return ReadRow(
        raw=list(raw), linenumber=linenumber, file_offset_bytes=file_offset_bytes
    )


def _parse(raw=DEAL_ROW, header=HEADER, tz=BROKER_TZ):
    return MT5DealsParser().parse_row(_row(raw), header, tz=tz)


class NormaliseHeadersTests(SimpleTestCase):
    def test_lowercases_and_strips(self):
        self.assertEqual(normalise_headers(["  Close Price  "]), ["close price"])

    def test_strips_bom(self):
        self.assertEqual(
            normalise_headers("\ufeffSymbol,Time".split(",")), ["symbol", "time"]
        )

    def test_drops_trailing_date_time_comment(self):
        self.assertEqual(normalise_headers(["Time:Date"]), ["time"])
        self.assertEqual(normalise_headers(["Comment:Comment"]), ["comment"])

    def test_drops_only_one_qualifier(self):
        self.assertEqual(normalise_headers(["Deal:1"]), ["deal"])

    def test_unknown_qualifier_is_kept(self):
        self.assertEqual(normalise_headers(["Symbol:Raw"]), ["symbol:raw"])


class ParserRegistryTests(SimpleTestCase):
    def test_lookup_with_hint(self):
        parser = get_registry().lookup(HEADER, hint="mt5_deals")
        self.assertIsNotNone(parser)
        self.assertEqual(parser.name, "mt5_deals")

    def test_lookup_without_hint(self):
        parser = get_registry().lookup(HEADER)
        self.assertIsNotNone(parser)
        self.assertEqual(parser.name, "mt5_deals")

    def test_hint_must_match_the_headers(self):
        self.assertIsNone(get_registry().lookup(["foo", "bar"], hint="mt5_deals"))

    def test_no_match_returns_none(self):
        self.assertIsNone(get_registry().lookup(["foo", "bar", "baz"]))

    def test_missing_headers_are_named(self):
        headers = [h for h in HEADER if h != "Direction"]
        self.assertEqual(MT5DealsParser().missing_headers(headers), ["direction"])


class MT5DealsParserTests(SimpleTestCase):
    def test_field_header(self):
        self.assertEqual(
            MT5DealsParser().field_header(),
            [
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
            ],
        )

    def test_recognises_the_standard_header(self):
        self.assertTrue(MT5DealsParser().recognises(HEADER))

    def test_does_not_recognise_unrelated_header(self):
        self.assertFalse(MT5DealsParser().recognises(["OrderId", "Type", "Volume"]))

    def test_parse_valid_row(self):
        outcome = _parse()

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["executed_at"], "2024-01-15T10:30:00+00:00")
        self.assertEqual(outcome.fields["symbol"], "EURUSD")
        self.assertEqual(outcome.fields["deal_direction"], "BUY")
        self.assertEqual(outcome.fields["entry_classification"], "IN")
        self.assertEqual(outcome.fields["volume"], Decimal("0.10"))
        self.assertEqual(outcome.fields["price"], Decimal("1.10000"))
        self.assertEqual(outcome.fields["commission"], Decimal("-0.50"))
        self.assertEqual(outcome.fields["external_deal_ticket"], "1001")
        self.assertEqual(outcome.fields["external_order_ticket"], "500")
        self.assertEqual(outcome.fields["comment"], "entry")
        self.assertEqual(outcome.fields["broker_time"], "2024.01.15 12:30:00")

    def test_parse_maps_by_column_name_not_position(self):
        header = ["Symbol", "Time", "Deal", "Direction", "Type", "Price", "Volume"]
        raw = ["eurusd", "2024.01.15 12:30:00", "9", "out", "sell", "1.2", "0.5"]

        outcome = _parse(raw=raw, header=header)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["symbol"], "EURUSD")
        self.assertEqual(outcome.fields["external_deal_ticket"], "9")
        self.assertEqual(outcome.fields["entry_classification"], "OUT")

    def test_direction_classifications(self):
        cases = {
            "in": "IN",
            "out": "OUT",
            "in/out": "INOUT",
            "out by": "OUT_BY",
        }
        for direction, expected in cases.items():
            with self.subTest(direction=direction):
                raw = [*DEAL_ROW]
                raw[4] = direction
                outcome = _parse(raw=raw)
                self.assertIsNotNone(outcome)
                self.assertEqual(outcome.fields["entry_classification"], expected)

    def test_out_by_row_carries_a_warning(self):
        raw = [*DEAL_ROW]
        raw[4] = "out by"

        outcome = _parse(raw=raw)

        self.assertIsNotNone(outcome)
        self.assertTrue(any("Out-by" in w for w in outcome.warnings))

    def test_unknown_type_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[3] = "balance"
        self.assertIsNone(_parse(raw=raw))

    def test_unknown_direction_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[4] = "sideways"
        self.assertIsNone(_parse(raw=raw))

    def test_missing_ticket_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[1] = ""
        self.assertIsNone(_parse(raw=raw))

    def test_missing_symbol_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[2] = ""
        self.assertIsNone(_parse(raw=raw))

    def test_non_positive_volume_is_unsupported(self):
        for value in ("0", "-0.1"):
            with self.subTest(volume=value):
                raw = [*DEAL_ROW]
                raw[5] = value
                self.assertIsNone(_parse(raw=raw))

    def test_non_positive_price_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[6] = "0"
        self.assertIsNone(_parse(raw=raw))

    def test_bad_numeric_value_invalidates_the_row(self):
        raw = [*DEAL_ROW]
        raw[5] = "abc"
        self.assertIsNone(_parse(raw=raw))

    def test_blank_money_fields_default_to_zero(self):
        raw = [*DEAL_ROW]
        raw[8] = raw[9] = raw[10] = ""

        outcome = _parse(raw=raw)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["commission"], Decimal("0"))
        self.assertEqual(outcome.fields["swap"], Decimal("0"))
        self.assertEqual(outcome.fields["profit"], Decimal("0"))

    def test_invalid_money_field_invalidates_the_row(self):
        raw = [*DEAL_ROW]
        raw[10] = "n/a"
        self.assertIsNone(_parse(raw=raw))

    def test_missing_required_column_means_no_row(self):
        header = [h for h in HEADER if h != "Direction"]

        outcome = _parse(header=header)

        self.assertIsNone(outcome)

    def test_optional_order_and_position_columns(self):
        header = ["Time", "Deal", "Symbol", "Type", "Direction", "Volume", "Price"]
        raw = ["2024.01.15 12:30:00", "1", "EURUSD", "buy", "in", "0.1", "1.1"]

        outcome = _parse(raw=raw, header=header)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["external_order_ticket"], "")
        self.assertEqual(outcome.fields["external_position_id"], "")

    def test_timestamp_uses_the_broker_fixed_offset(self):
        outcome = _parse(tz=timezone(timedelta(hours=-5)))
        self.assertEqual(outcome.fields["executed_at"], "2024-01-15T17:30:00+00:00")

    def test_timestamp_uses_an_iana_zone_across_dst(self):
        from zoneinfo import ZoneInfo

        london = ZoneInfo("Europe/London")
        raw = [*DEAL_ROW]
        raw[0] = "2024-07-01 12:00:00"

        outcome = _parse(raw=raw, tz=london)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["executed_at"], "2024-07-01T11:00:00+00:00")

    def test_timestamp_in_a_dst_gap_is_unsupported(self):
        from zoneinfo import ZoneInfo

        raw = [*DEAL_ROW]
        raw[0] = "2024-03-31 01:30:00"

        self.assertIsNone(_parse(raw=raw, tz=ZoneInfo("Europe/London")))

    def test_date_only_timestamp(self):
        raw = [*DEAL_ROW]
        raw[0] = "2024-01-15"

        outcome = _parse(raw=raw)

        self.assertIsNotNone(outcome)
        self.assertEqual(outcome.fields["executed_at"], "2024-01-14T22:00:00+00:00")

    def test_unparseable_timestamp_is_unsupported(self):
        raw = [*DEAL_ROW]
        raw[0] = "yesterday"
        self.assertIsNone(_parse(raw=raw))

    def test_row_identity_is_the_deal_ticket(self):
        parser = MT5DealsParser()
        outcome = _parse()
        self.assertEqual(parser.row_identity(outcome), ("1001",))


class NumberParsingTests(SimpleTestCase):
    def test_plain_decimal(self):
        self.assertEqual(parse_number("1.25"), Decimal("1.25"))

    def test_thousands_separator(self):
        self.assertEqual(parse_number("1,234.56"), Decimal("1234.56"))

    def test_decimal_comma(self):
        self.assertEqual(parse_number("0,10"), Decimal("0.10"))

    def test_european_thousands_and_decimal(self):
        self.assertEqual(parse_number("1.234,56"), Decimal("1234.56"))

    def test_spaces_are_ignored(self):
        self.assertEqual(parse_number(" 1 000.00 "), Decimal("1000.00"))

    def test_blank_is_none(self):
        self.assertIsNone(parse_number("  "))

    def test_invalid_is_none(self):
        self.assertIsNone(parse_number("abc"))


class BrokerTimeTests(SimpleTestCase):
    def test_naive_local_time_becomes_utc(self):
        parsed = parse_broker_time("2024.01.15 12:30:00", BROKER_TZ)
        self.assertEqual(parsed.isoformat(), "2024-01-15T10:30:00+00:00")

    def test_missing_timezone_returns_none(self):
        self.assertIsNone(parse_broker_time("2024.01.15 12:30:00", None))


class ParseOutcomeTests(SimpleTestCase):
    def test_warnings_default_empty_tuple(self):
        outcome = ParseOutcome(fields={"symbol": "EURUSD"})
        self.assertEqual(outcome.warnings, ())
