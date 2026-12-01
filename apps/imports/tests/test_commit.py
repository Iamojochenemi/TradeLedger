from unittest.mock import patch

from django.urls import reverse

from apps.imports.models import ImportBatch
from apps.imports.services.commit import (
    CommitError,
    commit_preview,
    create_execution as real_create_execution,
)
from apps.imports.tests.stage7_support import deal_row, parsed_batch
from apps.imports.tests.support import ImportTestCase
from apps.journal.models import Trade, TradeExecution
from apps.journal.services.lifecycle import TradeState, derive_lifecycle
from apps.journal.services.trades import create_trade

TWO_GROUPS = (
    deal_row(ticket="1001", position="555"),
    deal_row(ticket="1002", position="555", side="sell", classification="out"),
    deal_row(ticket="1003", position="777"),
    deal_row(ticket="1004", position="777", side="sell", classification="out"),
)


class CommitTests(ImportTestCase):
    def test_commit_creates_one_trade_per_group_with_attributed_executions(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)

        result = commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        self.assertEqual(result.trades_created, 2)
        self.assertEqual(result.executions_created, 4)
        trades = Trade.objects.filter(account=self.account).order_by("pk")
        self.assertEqual(trades.count(), 2)
        for trade in trades:
            self.assertEqual(trade.source, Trade.Source.IMPORTED)
            self.assertEqual(trade.timeframe, Trade.Timeframe.H1)
            self.assertEqual(trade.status, Trade.Status.PLANNED)
            self.assertEqual(trade.executions.count(), 2)

        executions = TradeExecution.objects.filter(account=self.account)
        self.assertEqual(
            set(executions.values_list("external_deal_ticket", flat=True)),
            {"1001", "1002", "1003", "1004"},
        )
        self.assertTrue(
            all(execution.import_batch_id == batch.pk for execution in executions)
        )
        self.assertEqual(executions.first().raw_source_data["deal"], "1001")

        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.COMMITTED)
        self.assertEqual(batch.trades_created, 2)
        self.assertEqual(batch.executions_created, 4)
        self.assertEqual(batch.duplicates_skipped, 0)
        self.assertEqual(batch.records_processed, 4)

        for trade in trades:
            self.assertIs(derive_lifecycle(trade).state, TradeState.CLOSED)
        response = self.client.get(
            reverse("trades:trade_detail", args=[trades[0].pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, trades[0].symbol)

    def test_excluded_group_is_not_written(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)

        result = commit_preview(
            batch=batch,
            timeframe=Trade.Timeframe.M15,
            excluded_keys=["position:555"],
        )

        self.assertEqual(result.trades_created, 1)
        self.assertEqual(
            set(
                TradeExecution.objects.filter(account=self.account).values_list(
                    "external_deal_ticket", flat=True
                )
            ),
            {"1003", "1004"},
        )
        self.assertEqual(
            Trade.objects.filter(account=self.account)
            .exclude(timeframe=Trade.Timeframe.M15)
            .count(),
            0,
        )
        batch.refresh_from_db()
        self.assertIn("Excluded from this commit: position:555.", batch.warnings)

    def test_ticket_repeated_in_the_file_does_not_abort_the_commit(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1001", position="555"),
            deal_row(ticket="1002", position="555", side="sell", classification="out"),
        )

        result = commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        self.assertEqual(result.trades_created, 1)
        self.assertEqual(result.executions_created, 2)
        self.assertEqual(result.duplicates_skipped, 1)
        self.assertEqual(
            TradeExecution.objects.filter(account=self.account).count(), 2
        )

    def test_reimport_of_the_same_file_creates_nothing(self):
        first = parsed_batch(self.account, *TWO_GROUPS)
        commit_preview(batch=first, timeframe=Trade.Timeframe.H1)
        second = parsed_batch(self.account, *TWO_GROUPS)

        result = commit_preview(batch=second, timeframe=Trade.Timeframe.H1)

        self.assertEqual(result.trades_created, 0)
        self.assertEqual(result.executions_created, 0)
        self.assertEqual(result.duplicates_skipped, 4)
        second.refresh_from_db()
        self.assertEqual(second.status, ImportBatch.Status.COMMITTED)
        self.assertEqual(Trade.objects.filter(account=self.account).count(), 2)

    def test_failure_rolls_back_every_write_and_marks_the_batch_failed(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)
        calls = {"count": 0}

        def flaky(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 3:
                raise RuntimeError("simulated write failure")
            return real_create_execution(*args, **kwargs)

        with patch("apps.imports.services.commit.create_execution", side_effect=flaky):
            with self.assertRaises(CommitError):
                commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 0)
        self.assertEqual(TradeExecution.objects.filter(account=self.account).count(), 0)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.FAILED)
        self.assertIn("simulated write failure", batch.errors[0])

    def test_unknown_timeframe_writes_nothing(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)

        with self.assertRaises(CommitError):
            commit_preview(batch=batch, timeframe="M2")

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 0)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)

    def test_committed_batch_cannot_be_committed_again(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)
        commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        with self.assertRaises(CommitError):
            commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 2)

    def test_all_groups_excluded_is_refused(self):
        batch = parsed_batch(self.account, *TWO_GROUPS)

        with self.assertRaises(CommitError):
            commit_preview(
                batch=batch,
                timeframe=Trade.Timeframe.H1,
                excluded_keys=["position:555", "position:777"],
            )

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 0)

    def test_manual_notes_are_not_touched(self):
        manual = create_trade(
            account=self.account,
            symbol="GBPUSD",
            direction=Trade.Direction.SELL,
            timeframe=Trade.Timeframe.H4,
            reflection="Keep this note.",
        )
        batch = parsed_batch(self.account, *TWO_GROUPS)

        commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        manual.refresh_from_db()
        self.assertEqual(manual.reflection, "Keep this note.")
        self.assertEqual(manual.source, Trade.Source.MANUAL)

    def test_unparseable_row_is_counted_as_failed(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            "not,a,valid,row",
        )

        commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)

        batch.refresh_from_db()
        self.assertEqual(batch.failed_records, 1)
        self.assertEqual(batch.executions_created, 1)
