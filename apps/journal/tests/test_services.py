"""Service layer tests: trade writes, execution writes and their guards."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.journal.models import Trade, TradeExecution
from apps.journal.services import executions as execution_service
from apps.journal.services import (
    DuplicateDealTicket,
    cancel_trade,
    create_execution,
    create_trade,
    derive_lifecycle,
    update_trade,
    validate_execution_account,
)
from apps.journal.services.lifecycle import TradeState
from apps.journal.tests.factories import create_account, create_batch, create_execution as make_execution

BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT


def execution_kwargs(**overrides):
    values = {
        "deal_direction": BUY,
        "entry_classification": IN,
        "price": Decimal("1.10000"),
        "volume": Decimal("0.10"),
        "executed_at": datetime(2026, 2, 2, 9, 30, tzinfo=dt_timezone.utc),
    }
    values.update(overrides)
    return values


class CreateTradeTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_trade_defaults_to_planned_manual(self):
        trade = create_trade(
            account=self.account,
            symbol="eurusd",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H4,
        )
        self.assertEqual(trade.symbol, "EURUSD")
        self.assertEqual(trade.status, Trade.Status.PLANNED)
        self.assertEqual(trade.source, Trade.Source.MANUAL)
        self.assertIs(derive_lifecycle(trade).state, TradeState.PLANNED)

    def test_trade_can_be_created_with_a_plan(self):
        trade = create_trade(
            account=self.account,
            symbol="GBPUSD",
            direction=Trade.Direction.SELL,
            timeframe=Trade.Timeframe.M15,
            planned_entry=Decimal("1.27000"),
            planned_stop_loss=Decimal("1.27500"),
            planned_take_profit=Decimal("1.26000"),
            planned_risk_amount=Decimal("100.00"),
            planned_volume=Decimal("0.20"),
        )
        self.assertEqual(trade.planned_volume, Decimal("0.20"))

    def test_blank_symbol_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            create_trade(
                account=self.account,
                symbol="   ",
                direction=Trade.Direction.BUY,
                timeframe=Trade.Timeframe.H1,
            )
        self.assertIn("symbol", caught.exception.message_dict)

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ValueError):
            create_trade(
                account=self.account,
                symbol="EURUSD",
                direction=Trade.Direction.BUY,
                timeframe=Trade.Timeframe.H1,
                luck=1,
            )


class UpdateTradeTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.other_account = create_account(name="Second Account")
        self.trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )

    def test_journal_fields_can_be_updated(self):
        update_trade(
            self.trade,
            reflection="Waited for the retest.",
            confidence=4,
            plan_followed=True,
        )
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.reflection, "Waited for the retest.")
        self.assertEqual(self.trade.confidence, 4)
        self.assertTrue(self.trade.plan_followed)

    def test_unknown_field_is_rejected(self):
        with self.assertRaises(ValueError):
            update_trade(self.trade, executions=[])

    def test_account_can_change_before_executions_exist(self):
        update_trade(self.trade, account=self.other_account)
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.account_id, self.other_account.pk)

    def test_account_cannot_change_after_executions_exist(self):
        make_execution(self.trade)
        with self.assertRaises(ValidationError) as caught:
            update_trade(self.trade, account=self.other_account)
        self.assertIn("account", caught.exception.message_dict)
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.account_id, self.account.pk)


class CancelTradeTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_planned_trade_can_be_cancelled(self):
        trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        cancel_trade(trade)
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.Status.CANCELLED)
        self.assertIs(derive_lifecycle(trade).state, TradeState.CANCELLED)

    def test_cancelling_twice_is_a_no_op(self):
        trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        cancel_trade(trade)
        cancel_trade(trade)
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.Status.CANCELLED)

    def test_trade_with_executions_cannot_be_cancelled(self):
        trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        make_execution(trade)

        with self.assertRaises(ValidationError) as caught:
            cancel_trade(trade)
        self.assertIn("status", caught.exception.message_dict)
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.Status.PLANNED)


class CreateExecutionTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )

    def test_execution_is_created_against_the_trades_account(self):
        execution = create_execution(trade=self.trade, **execution_kwargs())
        self.assertEqual(execution.account_id, self.account.pk)
        self.assertEqual(execution.source, TradeExecution.Source.MANUAL)
        self.assertIs(derive_lifecycle(self.trade).state, TradeState.OPEN)

    def test_mismatched_account_is_rejected_and_nothing_is_written(self):
        other = create_account(name="Second Account")
        with self.assertRaises(ValidationError) as caught:
            create_execution(trade=self.trade, account=other, **execution_kwargs())
        self.assertIn("account", caught.exception.message_dict)
        self.assertEqual(TradeExecution.objects.count(), 0)

    def test_validate_execution_account_returns_the_trade_account(self):
        self.assertEqual(validate_execution_account(self.trade, self.account), self.account)

    def test_cancelled_trade_rejects_executions(self):
        cancel_trade(self.trade)
        with self.assertRaises(ValidationError) as caught:
            create_execution(trade=self.trade, **execution_kwargs())
        self.assertIn("trade", caught.exception.message_dict)
        self.assertEqual(TradeExecution.objects.count(), 0)

    def test_zero_volume_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            create_execution(trade=self.trade, **execution_kwargs(volume=Decimal("0")))
        self.assertIn("volume", caught.exception.message_dict)

    def test_duplicate_deal_ticket_in_the_same_account_is_rejected(self):
        create_execution(trade=self.trade, external_deal_ticket="123456", **execution_kwargs())
        with self.assertRaises(DuplicateDealTicket):
            create_execution(
                trade=self.trade,
                external_deal_ticket="123456",
                **execution_kwargs(executed_at=datetime(2026, 2, 2, 10, 0, tzinfo=dt_timezone.utc)),
            )
        self.assertEqual(TradeExecution.objects.count(), 1)

    def test_duplicate_ticket_check_ignores_surrounding_whitespace(self):
        create_execution(trade=self.trade, external_deal_ticket="123456", **execution_kwargs())
        with self.assertRaises(DuplicateDealTicket):
            create_execution(trade=self.trade, external_deal_ticket=" 123456 ", **execution_kwargs())

    def test_same_ticket_is_allowed_in_another_account(self):
        create_execution(trade=self.trade, external_deal_ticket="555", **execution_kwargs())
        other_account = create_account(name="Second Account")
        other_trade = create_trade(
            account=other_account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        execution = create_execution(
            trade=other_trade, external_deal_ticket="555", **execution_kwargs()
        )
        self.assertEqual(execution.account_id, other_account.pk)

    def test_blank_tickets_are_allowed_more_than_once(self):
        create_execution(trade=self.trade, **execution_kwargs())
        create_execution(trade=self.trade, **execution_kwargs())
        self.assertEqual(TradeExecution.objects.filter(external_deal_ticket="").count(), 2)

    def test_manual_execution_cannot_reference_an_import_batch(self):
        batch = create_batch(self.account)
        with self.assertRaises(ValidationError) as caught:
            create_execution(
                trade=self.trade,
                import_batch=batch,
                source=TradeExecution.Source.MANUAL,
                **execution_kwargs(),
            )
        self.assertIn("source", caught.exception.message_dict)

    def test_imported_execution_requires_a_batch(self):
        with self.assertRaises(ValidationError) as caught:
            create_execution(
                trade=self.trade,
                source=TradeExecution.Source.IMPORTED,
                **execution_kwargs(),
            )
        self.assertIn("source", caught.exception.message_dict)

    def test_imported_execution_requires_an_imported_trade(self):
        batch = create_batch(self.account)
        with self.assertRaises(ValidationError) as caught:
            create_execution(
                trade=self.trade,
                import_batch=batch,
                **execution_kwargs(),
            )
        self.assertIn("source", caught.exception.message_dict)

    def test_imported_execution_is_created_with_batch_and_ticket(self):
        batch = create_batch(self.account)
        imported_trade = create_trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
            source=Trade.Source.IMPORTED,
        )
        execution = create_execution(
            trade=imported_trade,
            import_batch=batch,
            external_deal_ticket="777001",
            external_position_id="777",
            **execution_kwargs(),
        )
        self.assertEqual(execution.source, TradeExecution.Source.IMPORTED)
        self.assertEqual(execution.import_batch_id, batch.pk)
        self.assertEqual(execution.raw_source_data, None)

    def test_duplicate_that_races_past_the_pre_check_raises_duplicate_ticket(self):
        """The unique index, not just the pre-check, must report a duplicate.

        Simulates a concurrent writer committing between the pre-check and the
        insert: the service must convert the database IntegrityError into
        DuplicateDealTicket instead of leaking a TransactionManagementError
        from querying the failed transaction.
        """
        create_execution(trade=self.trade, external_deal_ticket="123456", **execution_kwargs())

        real_ticket_exists = execution_service._ticket_exists
        calls = {"count": 0}

        def miss_first_lookup(account_id, ticket):
            calls["count"] += 1
            if calls["count"] == 1:
                return False  # the other writer had not committed yet
            return real_ticket_exists(account_id, ticket)

        with (
            mock.patch.object(TradeExecution, "validate_constraints", lambda self, *a, **k: None),
            mock.patch.object(execution_service, "_ticket_exists", side_effect=miss_first_lookup),
        ):
            with self.assertRaises(DuplicateDealTicket):
                create_execution(
                    trade=self.trade, external_deal_ticket="123456", **execution_kwargs()
                )

        self.assertEqual(TradeExecution.objects.count(), 1)

    def test_partial_exit_sequence_derives_partially_exited(self):
        create_execution(
            trade=self.trade, **execution_kwargs(volume=Decimal("0.20"), external_deal_ticket="1")
        )
        create_execution(
            trade=self.trade,
            external_deal_ticket="2",
            **execution_kwargs(
                deal_direction=SELL,
                entry_classification=OUT,
                volume=Decimal("0.05"),
                executed_at=datetime(2026, 2, 2, 11, 0, tzinfo=dt_timezone.utc),
            ),
        )

        lifecycle = derive_lifecycle(self.trade)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.15"))
