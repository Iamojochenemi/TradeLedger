import json
from decimal import Decimal

from apps.imports.models import ImportBatch
from apps.imports.services.staging import render_sample_csv, stage_parsed_rows
from apps.imports.tests.support import ImportTestCase, make_batch

DEALS_HEADER = (
    "Time,Deal,Symbol,Type,Direction,Volume,Price,Order,"
    "Commission,Swap,Profit,Balance,Comment"
)


def deal(
    *,
    time="2024.01.15 12:30:00",
    ticket="1001",
    symbol="EURUSD",
    deal_type="buy",
    direction="in",
    volume="0.10",
    price="1.10000",
    order="500",
    commission="-0.50",
    swap="0.00",
    profit="0.00",
    balance="10000.00",
    comment="entry",
    separator=",",
):
    return separator.join(
        [
            time,
            ticket,
            symbol,
            deal_type,
            direction,
            volume,
            price,
            order,
            commission,
            swap,
            profit,
            balance,
            comment,
        ]
    )


def csv(*rows, header=DEALS_HEADER):
    return "\n".join([header, *rows]) + "\n"


class StageParsedRowsTests(ImportTestCase):
    def test_all_rows_parse(self):
        batch = make_batch(
            self.account,
            csv_text=csv(
                deal(ticket="1001"),
                deal(ticket="1002", time="2024.01.15 13:30:00", direction="out"),
            ),
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertIsNone(result.error)
        self.assertEqual(result.rows_parsed, 2)
        self.assertEqual(result.rows_failed, 0)
        self.assertEqual(result.total_rows, 2)
        self.assertEqual(result.parser_identifier, "mt5_deals")
        self.assertTrue(result.parser_version)

    def test_unparseable_rows_count_as_failed(self):
        batch = make_batch(
            self.account,
            csv_text=csv(
                deal(ticket="1001"),
                deal(ticket="1002", deal_type="balance", direction=""),
                deal(ticket="1003", price="abc"),
            ),
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertEqual(result.rows_failed, 2)
        self.assertEqual(result.total_rows, 3)

    def test_auto_skip_empty(self):
        batch = make_batch(
            self.account,
            csv_text=csv(deal(ticket="1001"), ",,,,,,,,,,,,", deal(ticket="1002")),
        )

        result = stage_parsed_rows(
            batch=batch, parser_hint="mt5_deals", auto_skip_empty=True
        )

        self.assertEqual(result.rows_parsed, 2)
        self.assertEqual(result.rows_failed, 1)

    def test_auto_skip_duplicates_uses_the_deal_ticket(self):
        batch = make_batch(
            self.account,
            csv_text=csv(deal(ticket="1001"), deal(ticket="1001"), deal(ticket="1002")),
        )

        result = stage_parsed_rows(
            batch=batch, parser_hint="mt5_deals", auto_skip_duplicates=True
        )

        self.assertEqual(result.rows_parsed, 2)
        self.assertEqual(result.rows_failed, 1)

    def test_without_duplicate_skipping_both_rows_count(self):
        batch = make_batch(
            self.account, csv_text=csv(deal(ticket="1001"), deal(ticket="1001"))
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 2)
        self.assertEqual(result.rows_failed, 0)

    def test_no_parser_returns_error(self):
        batch = make_batch(self.account, csv_text=csv("a,b,c", header="a,b,c"))

        result = stage_parsed_rows(batch=batch)

        self.assertEqual(result.rows_parsed, 0)
        self.assertIsNotNone(result.error)
        self.assertEqual(result.total_rows, 1)

    def test_missing_required_columns_are_named(self):
        header = DEALS_HEADER.replace(",Direction", "")
        row = ",".join(deal().split(",")[:4] + deal().split(",")[5:])
        batch = make_batch(self.account, csv_text=csv(row, header=header))

        result = stage_parsed_rows(batch=batch)

        self.assertIsNotNone(result.error)
        self.assertIn("direction", result.error)

    def test_hint_that_does_not_match_returns_error(self):
        batch = make_batch(self.account, csv_text=csv("a,b,c", header="a,b,c"))

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertIsNotNone(result.error)
        self.assertIn("Required column(s) missing", result.error)

    def test_first_sample_row_is_json_safe(self):
        batch = make_batch(self.account, csv_text=csv(deal()))

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.first_sample_row["executed_at"], "2024-01-15T10:30:00+00:00")
        self.assertEqual(result.first_sample_row["symbol"], "EURUSD")
        self.assertEqual(result.first_sample_row["deal_direction"], "BUY")
        self.assertEqual(result.first_sample_row["entry_classification"], "IN")
        self.assertEqual(result.first_sample_row["volume"], "0.10")
        self.assertEqual(result.first_sample_row["price"], "1.10000")
        self.assertEqual(result.first_sample_row["commission"], "-0.50")
        json.dumps(result.first_sample_row)

    def test_account_fixed_offset_overrides_the_zone_name(self):
        self.account.broker_utc_offset_minutes = 60
        self.account.save(update_fields=["broker_utc_offset_minutes"])
        batch = make_batch(self.account, csv_text=csv(deal()))

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.first_sample_row["executed_at"], "2024-01-15T11:30:00+00:00")

    def test_unresolvable_account_timezone_is_a_file_error(self):
        self.account.broker_utc_offset_minutes = None
        self.account.broker_timezone = "Mars/Olympus"
        self.account.save(
            update_fields=["broker_utc_offset_minutes", "broker_timezone"]
        )
        batch = make_batch(self.account, csv_text=csv(deal()))

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertIsNotNone(result.error)
        self.assertIn("timezone", result.error)
        self.assertEqual(result.rows_parsed, 0)

    def test_out_by_row_warning(self):
        batch = make_batch(
            self.account, csv_text=csv(deal(direction="out by"))
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertTrue(any("Out-by" in w for w in result.warnings))

    def test_empty_file_reports_an_error(self):
        batch = make_batch(self.account, csv_text="")

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertIsNotNone(result.error)
        self.assertEqual(result.rows_parsed, 0)

    def test_tab_separated_export(self):
        header = DEALS_HEADER.replace(",", "\t")
        batch = make_batch(
            self.account,
            csv_text=csv(deal(separator="\t"), header=header),
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertEqual(result.first_sample_row["external_deal_ticket"], "1001")

    def test_semicolon_separated_export(self):
        header = DEALS_HEADER.replace(",", ";")
        batch = make_batch(
            self.account,
            csv_text=csv(deal(separator=";"), header=header),
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertEqual(result.first_sample_row["symbol"], "EURUSD")

    def test_decimal_comma_in_a_tabbed_export(self):
        header = DEALS_HEADER.replace(",", "\t")
        row = deal(separator="\t", volume="0,10")
        batch = make_batch(self.account, csv_text=csv(row, header=header))

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertEqual(result.first_sample_row["volume"], "0.10")
        self.assertEqual(Decimal(result.first_sample_row["volume"]), Decimal("0.10"))


class RealWorldExportTests(ImportTestCase):
    def test_bom_preamble_semicolons_and_decimal_comma(self):
        text = (
            "\ufeff\n\n"
            "Time;Deal;Symbol;Type;Direction;Volume;Price;Order;Position;"
            "Commission;Swap;Profit;Balance;Comment\n"
            '2024.05.02 08:15:00;1000000001;EURUSD;buy;in;0,50;1,07250;900001;5550001;'
            '-2,50;0,00;0,00;10000,00;"London; partial"\n'
            '2024.05.02 12:45:30;1000000002;EURUSD;sell;out;0,50;1,08010;900002;5550001;'
            '-2,50;0,00;75,00;10073,00;"TP hit"\n'
        )
        batch = make_batch(self.account, csv_text=text)

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertIsNone(result.error)
        self.assertEqual(result.rows_parsed, 2)
        self.assertEqual(result.rows_failed, 0)
        self.assertEqual(
            result.first_sample_row["executed_at"], "2024-05-02T06:15:00+00:00"
        )
        self.assertEqual(result.first_sample_row["volume"], "0.50")
        self.assertEqual(result.first_sample_row["commission"], "-2.50")
        self.assertEqual(result.first_sample_row["external_position_id"], "5550001")
        self.assertEqual(result.first_sample_row["comment"], "London; partial")

    def test_balance_rows_are_skipped_not_invented(self):
        batch = make_batch(
            self.account,
            csv_text=csv(
                deal(ticket="1"),
                deal(ticket="2", deal_type="balance", direction=""),
            ),
        )

        result = stage_parsed_rows(batch=batch, parser_hint="mt5_deals")

        self.assertEqual(result.rows_parsed, 1)
        self.assertEqual(result.rows_failed, 1)


class RenderSampleCsvTests(ImportTestCase):
    def test_returns_csv_when_parsed(self):
        batch = make_batch(self.account, csv_text=csv(deal()))
        batch.status = ImportBatch.Status.PARSED
        batch.parser_identifier = "mt5_deals"
        batch.save(update_fields=["status", "parser_identifier"])

        sample = render_sample_csv(batch)

        self.assertIsNotNone(sample)
        self.assertTrue(sample.startswith("executed_at,symbol,deal_direction"))
        self.assertIn(
            "2024-01-15T10:30:00+00:00,EURUSD,BUY,IN,0.10,1.10000,", sample
        )
        self.assertIn(",1001,500,", sample)

    def test_columns_follow_parser_field_order(self):
        header = "Deal,Time,Symbol,Direction,Type,Volume,Price"
        row = "1001,2024.01.15 12:30:00,EURUSD,in,buy,0.10,1.10000"
        batch = make_batch(self.account, csv_text=csv(row, header=header))
        batch.status = ImportBatch.Status.PARSED
        batch.parser_identifier = "mt5_deals"
        batch.save(update_fields=["status", "parser_identifier"])

        sample = render_sample_csv(batch)

        self.assertIn("2024-01-15T10:30:00+00:00,EURUSD,BUY,IN,0.10,1.10000", sample)

    def test_returns_none_when_not_parsed(self):
        batch = make_batch(self.account)

        self.assertIsNone(render_sample_csv(batch))
