from decimal import Decimal

from apps.imports.models import ImportBatch
from apps.imports.services.reconciliation import build_preview
from apps.imports.tests.stage7_support import deal_row, parsed_batch, utc
from apps.imports.tests.support import ImportTestCase, make_account, make_batch
from apps.journal.models import Trade
from apps.journal.services.executions import create_execution
from apps.journal.services.trades import create_trade


def add_manual_execution(
    account,
    ticket,
    *,
    symbol="EURUSD",
    executed_at=None,
    import_batch=None,
):
    trade = create_trade(
        account=account,
        symbol=symbol,
        direction=Trade.Direction.BUY,
        timeframe=Trade.Timeframe.H1,
        source=(
            Trade.Source.IMPORTED if import_batch is not None else Trade.Source.MANUAL
        ),
    )
    create_execution(
        trade=trade,
        deal_direction=Trade.Direction.BUY,
        entry_classification="IN",
        price=Decimal("1.10000"),
        volume=Decimal("0.10"),
        executed_at=executed_at or utc(10, 30),
        external_deal_ticket=ticket,
        import_batch=import_batch,
    )
    return trade


class DuplicateDetectionTests(ImportTestCase):
    def test_existing_ticket_in_account_is_skipped(self):
        add_manual_execution(self.account, "1003")
        add_manual_execution(self.account, "1004")
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
            deal_row(ticket="1003", position="777"),
            deal_row(ticket="1004", position="777", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.duplicate_tickets, ["1003", "1004"])
        self.assertEqual(preview.executable_groups[0].group.tickets, ["1001", "1002"])
        self.assertEqual(preview.executions_expected, 2)

    def test_ticket_in_another_account_is_not_a_duplicate(self):
        other = make_account("Other")
        add_manual_execution(other, "1001")
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.duplicate_tickets, [])
        self.assertEqual(preview.trades_expected, 1)

    def test_ticket_repeated_in_the_file_is_skipped_once(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.duplicate_tickets, ["1001"])
        self.assertEqual(preview.executable_groups[0].group.tickets, ["1001", "1002"])
        self.assertTrue(
            any("repeated in this file" in warning for warning in preview.warnings)
        )

    def test_all_duplicates_is_a_reimport_no_op(self):
        add_manual_execution(self.account, "1001")
        add_manual_execution(self.account, "1002")
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.duplicate_records, 2)
        self.assertEqual(preview.groups, [])
        self.assertTrue(preview.nothing_selected)


class OverlapDetectionTests(ImportTestCase):
    def test_manual_trade_in_the_same_window_and_symbol_overlaps(self):
        trade = add_manual_execution(
            self.account, "9001", symbol="EURUSD", executed_at=utc(10, 30)
        )
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(
            preview.executable_groups[0].overlapping_trade_ids, [trade.pk]
        )
        self.assertIn("#{}".format(trade.pk), preview.warnings[-1])

    def test_other_symbol_does_not_overlap(self):
        add_manual_execution(
            self.account, "9001", symbol="GBPUSD", executed_at=utc(10, 30)
        )
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.executable_groups[0].overlapping_trade_ids, [])

    def test_imported_executions_are_not_manual_overlap(self):
        source_batch = make_batch(self.account)
        add_manual_execution(
            self.account,
            "9001",
            executed_at=utc(10, 30),
            import_batch=source_batch,
        )
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        preview = build_preview(batch)

        self.assertEqual(preview.executable_groups[0].overlapping_trade_ids, [])


class ExclusionTests(ImportTestCase):
    def test_excluded_group_is_kept_but_not_committed(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
            deal_row(ticket="1003", position="777"),
            deal_row(ticket="1004", position="777", side="sell", classification="out"),
        )

        preview = build_preview(batch, excluded_keys=["position:555"])

        self.assertEqual(len(preview.groups), 2)
        self.assertEqual([row.group.key for row in preview.excluded_groups], ["position:555"])
        self.assertEqual(
            [row.group.key for row in preview.executable_groups], ["position:777"]
        )
        self.assertEqual(preview.executions_expected, 2)


class UnsupportedPreviewTests(ImportTestCase):
    def test_out_by_group_is_reported_and_not_executable(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out by"),
        )

        preview = build_preview(batch)

        self.assertFalse(preview.executable_groups)
        self.assertIn("out-by", preview.warnings[0])

    def test_orders_export_cannot_be_committed(self):
        text = (
            "Time,Order,Symbol,Type,Volume,Price\n"
            "2024.01.15 12:30:00,500,EURUSD,buy,0.10,1.10000\n"
        )
        batch = make_batch(
            self.account,
            csv_text=text,
            status=ImportBatch.Status.PARSED,
            parser_identifier="mt5_orders",
        )

        preview = build_preview(batch)

        self.assertIn("orders", preview.error)
        self.assertFalse(preview.executable_groups)
