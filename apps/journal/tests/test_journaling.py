"""Service tests for manual journaling and execution correction safeguards."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.journal.models import Trade, TradeExecution
from apps.journal.services import (
    add_manual_execution,
    delete_manual_execution,
    derive_lifecycle,
    log_executed_trade,
    update_manual_execution,
    update_trade_review,
)
from apps.journal.services.lifecycle import TradeState
from apps.journal.tests.factories import create_account, create_batch, create_execution, create_trade

BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT


def execution_fields(**overrides):
    values = {
        "deal_direction": BUY,
        "entry_classification": IN,
        "price": Decimal("1.10000"),
        "volume": Decimal("0.10"),
        "executed_at": datetime(2026, 3, 2, 9, 30, tzinfo=dt_timezone.utc),
    }
    values.update(overrides)
    return values


def trade_fields(account, **overrides):
    values = {
        "account": account,
        "symbol": "EURUSD",
        "direction": Trade.Direction.BUY,
        "timeframe": Trade.Timeframe.H1,
        "planned_volume": Decimal("0.20"),
    }
    values.update(overrides)
    return values


class LogExecutedTradeTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_creates_the_trade_and_its_first_entry_together(self):
        trade = log_executed_trade(
            trade_fields=trade_fields(self.account),
            execution_fields=execution_fields(),
        )

        execution = trade.executions.get()
        self.assertEqual(execution.account_id, self.account.pk)
        self.assertEqual(execution.entry_classification, IN)
        self.assertEqual(execution.deal_direction, BUY)
        self.assertEqual(execution.source, TradeExecution.Source.MANUAL)
        self.assertIs(derive_lifecycle(trade).state, TradeState.PARTIALLY_ENTERED)

    def test_partial_entry_state_uses_the_planned_volume(self):
        trade = log_executed_trade(
            trade_fields=trade_fields(self.account, planned_volume=Decimal("0.10")),
            execution_fields=execution_fields(volume=Decimal("0.10")),
        )
        self.assertIs(derive_lifecycle(trade).state, TradeState.FULLY_ENTERED)

    def test_rejected_execution_leaves_no_trade_behind(self):
        with self.assertRaises(ValidationError):
            log_executed_trade(
                trade_fields=trade_fields(self.account),
                execution_fields=execution_fields(price=Decimal("0")),
            )
        self.assertEqual(Trade.objects.count(), 0)
        self.assertEqual(TradeExecution.objects.count(), 0)

    def test_execution_direction_defaults_to_the_trade_direction(self):
        trade = log_executed_trade(
            trade_fields=trade_fields(self.account, direction=Trade.Direction.SELL),
            execution_fields={
                "price": Decimal("1.10000"),
                "volume": Decimal("0.10"),
                "executed_at": datetime(2026, 3, 2, 9, 30, tzinfo=dt_timezone.utc),
            },
        )
        self.assertEqual(trade.executions.get().deal_direction, SELL)


class AddManualExecutionTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account, planned_volume=Decimal("0.20"))

    def test_partial_exit_is_recorded_and_derived(self):
        add_manual_execution(self.trade, **execution_fields(volume=Decimal("0.20")))
        add_manual_execution(
            self.trade,
            **execution_fields(
                deal_direction=SELL,
                entry_classification=OUT,
                volume=Decimal("0.05"),
                executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
            ),
        )

        lifecycle = derive_lifecycle(self.trade)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.15"))

    def test_full_exit_closes_the_trade(self):
        add_manual_execution(self.trade, **execution_fields(volume=Decimal("0.20")))
        add_manual_execution(
            self.trade,
            **execution_fields(
                deal_direction=SELL,
                entry_classification=OUT,
                volume=Decimal("0.20"),
                executed_at=datetime(2026, 3, 2, 12, 0, tzinfo=dt_timezone.utc),
            ),
        )
        self.assertIs(derive_lifecycle(self.trade).state, TradeState.CLOSED)

    def test_exit_without_a_position_is_refused_and_not_written(self):
        with self.assertRaises(ValidationError) as caught:
            add_manual_execution(
                self.trade,
                **execution_fields(deal_direction=SELL, entry_classification=OUT),
            )
        self.assertIn("no open position", str(caught.exception))
        self.assertEqual(self.trade.executions.count(), 0)

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ValueError):
            add_manual_execution(self.trade, **execution_fields(), source="IMPORTED")


class UpdateManualExecutionTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account)
        self.execution = create_execution(
            self.trade, volume=Decimal("0.20"), executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc)
        )
        self.exit = create_execution(
            self.trade,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.05"),
            executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
        )

    def test_manual_execution_can_be_corrected(self):
        update_manual_execution(self.exit, volume=Decimal("0.10"), price=Decimal("1.10500"))
        self.exit.refresh_from_db()
        self.assertEqual(self.exit.volume, Decimal("0.10"))
        self.assertEqual(self.exit.price, Decimal("1.10500"))
        self.assertEqual(derive_lifecycle(self.trade).position.open_volume, Decimal("0.10"))

    def test_imported_execution_cannot_be_edited(self):
        batch = create_batch(self.account)
        imported_trade = create_trade(
            account=self.account, source=Trade.Source.IMPORTED
        )
        imported = create_execution(
            imported_trade,
            source=TradeExecution.Source.IMPORTED,
            import_batch=batch,
        )
        with self.assertRaises(ValidationError) as caught:
            update_manual_execution(imported, volume=Decimal("1.00"))
        self.assertIn("Imported", str(caught.exception))

    def test_correction_that_breaks_the_sequence_is_rolled_back(self):
        with self.assertRaises(ValidationError):
            update_manual_execution(self.exit, volume=Decimal("5.00"))

        self.exit.refresh_from_db()
        self.assertEqual(self.exit.volume, Decimal("0.05"))

    def test_duplicate_deal_ticket_is_rejected(self):
        other = create_execution(
            self.trade, external_deal_ticket="T-1", executed_at=datetime(2026, 3, 2, 12, 0, tzinfo=dt_timezone.utc)
        )
        self.assertIsNotNone(other)
        with self.assertRaises(ValidationError):
            update_manual_execution(self.exit, external_deal_ticket="T-1")
        self.exit.refresh_from_db()
        self.assertEqual(self.exit.external_deal_ticket, "")

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ValueError):
            update_manual_execution(self.exit, trade=self.trade, volume=Decimal("0.10"))


class DeleteManualExecutionTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_deleting_a_partial_exit_restores_the_open_position(self):
        trade = create_trade(account=self.account)
        create_execution(trade, volume=Decimal("0.20"), executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc))
        partial = create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.05"),
            executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
        )

        delete_manual_execution(partial)

        self.assertFalse(TradeExecution.objects.filter(pk=partial.pk).exists())
        self.assertEqual(derive_lifecycle(trade).position.open_volume, Decimal("0.20"))

    def test_imported_execution_cannot_be_deleted(self):
        batch = create_batch(self.account)
        trade = create_trade(account=self.account, source=Trade.Source.IMPORTED)
        imported = create_execution(
            trade, source=TradeExecution.Source.IMPORTED, import_batch=batch
        )

        with self.assertRaises(ValidationError) as caught:
            delete_manual_execution(imported)

        self.assertIn("Imported", str(caught.exception))
        self.assertTrue(TradeExecution.objects.filter(pk=imported.pk).exists())

    def test_deletion_that_breaks_the_sequence_is_rolled_back(self):
        trade = create_trade(account=self.account)
        entry = create_execution(
            trade, volume=Decimal("0.20"), executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc)
        )
        create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.20"),
            executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
        )

        entry_pk = entry.pk
        with self.assertRaises(ValidationError):
            delete_manual_execution(entry)

        self.assertTrue(TradeExecution.objects.filter(pk=entry_pk).exists())


class TradeReviewTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account)

    def test_review_fields_can_be_written(self):
        update_trade_review(
            self.trade,
            exit_reason=Trade.ExitReason.TP_HIT,
            plan_followed=True,
            reflection="Clean execution.",
            lessons_learned="Wait for the retest.",
        )
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.exit_reason, Trade.ExitReason.TP_HIT)
        self.assertTrue(self.trade.plan_followed)
        self.assertEqual(self.trade.reflection, "Clean execution.")

    def test_review_cannot_write_plan_fields(self):
        with self.assertRaises(ValueError):
            update_trade_review(self.trade, symbol="GBPUSD")
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.symbol, "EURUSD")
