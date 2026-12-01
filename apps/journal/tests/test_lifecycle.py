"""Lifecycle derivation tests.

Covers planned and cancelled trades, partial and complete entries, partial and
complete exits, netting reversals, invalid sequences and multiple executions.
"""

from decimal import Decimal

from django.test import TestCase

from apps.journal.models import Trade, TradeExecution
from apps.journal.services.lifecycle import TradeState, derive_lifecycle, derive_position
from apps.journal.tests.factories import (
    create_account,
    create_execution,
    create_trade,
)

BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT
INOUT = TradeExecution.EntryClassification.INOUT
OUT_BY = TradeExecution.EntryClassification.OUT_BY


class LifecycleBasicsTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_trade_without_executions_is_planned(self):
        trade = create_trade(self.account)
        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.PLANNED)
        self.assertFalse(lifecycle.position.has_entries)
        self.assertEqual(lifecycle.position.open_volume, Decimal("0"))

    def test_cancelled_trade_without_executions_is_cancelled(self):
        trade = create_trade(self.account, status=Trade.Status.CANCELLED)
        self.assertIs(derive_lifecycle(trade).state, TradeState.CANCELLED)

    def test_cancelled_trade_holding_executions_is_invalid(self):
        trade = create_trade(self.account)
        create_execution(trade)
        Trade.objects.filter(pk=trade.pk).update(status=Trade.Status.CANCELLED)
        trade.refresh_from_db()

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.INVALID)
        self.assertIn("cancelled", lifecycle.reason.lower())

    def test_single_entry_is_open(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"))

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.OPEN)
        self.assertEqual(lifecycle.position.entry_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.net_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.entry_count, 1)
        self.assertEqual(lifecycle.position.exit_count, 0)

    def test_short_entry_is_open_with_negative_net_position(self):
        trade = create_trade(self.account, direction=Trade.Direction.SELL)
        create_execution(trade, deal_direction=SELL, volume=Decimal("0.10"))

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.OPEN)
        self.assertEqual(lifecycle.position.net_volume, Decimal("-0.10"))
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.10"))

    def test_position_timestamps_span_the_executions(self):
        trade = create_trade(self.account)
        first = create_execution(trade, minute=0)
        last = create_execution(trade, minute=45, deal_direction=SELL, entry_classification=OUT)

        position = derive_position(trade.executions.all())
        self.assertEqual(position.first_executed_at, first.executed_at)
        self.assertEqual(position.last_executed_at, last.executed_at)

    def test_executions_are_ordered_chronologically_before_derivation(self):
        trade = create_trade(self.account)
        entry = create_execution(trade, volume=Decimal("0.10"), minute=0)
        exit_ = create_execution(
            trade,
            minute=30,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.10"),
        )

        lifecycle = derive_lifecycle(trade, executions=[exit_, entry])
        self.assertIs(lifecycle.state, TradeState.CLOSED)
        self.assertIsNone(lifecycle.position.invalid_reason)

    def test_supplied_executions_are_used_instead_of_the_database(self):
        trade = create_trade(self.account)
        first = create_execution(trade, volume=Decimal("0.10"))
        create_execution(trade, minute=5, deal_direction=SELL, entry_classification=OUT)

        lifecycle = derive_lifecycle(trade, executions=[first])
        self.assertIs(lifecycle.state, TradeState.OPEN)
        self.assertEqual(lifecycle.position.exit_count, 0)


class EntryCompletenessTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_entry_below_planned_volume_is_partially_entered(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.30"))
        create_execution(trade, volume=Decimal("0.10"))

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_ENTERED)
        self.assertEqual(lifecycle.position.entry_volume, Decimal("0.10"))

    def test_entry_equal_to_planned_volume_is_fully_entered(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.10"))
        create_execution(trade, volume=Decimal("0.10"))

        self.assertIs(derive_lifecycle(trade).state, TradeState.FULLY_ENTERED)

    def test_multiple_entries_sum_towards_the_planned_volume(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.20"))
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(trade, volume=Decimal("0.10"), minute=1)

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.FULLY_ENTERED)
        self.assertEqual(lifecycle.position.entry_volume, Decimal("0.20"))
        self.assertEqual(lifecycle.position.entry_count, 2)

    def test_entry_above_planned_volume_is_fully_entered(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.10"))
        create_execution(trade, volume=Decimal("0.20"))

        self.assertIs(derive_lifecycle(trade).state, TradeState.FULLY_ENTERED)

    def test_without_planned_volume_completeness_is_not_guessed(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"))

        self.assertIs(derive_lifecycle(trade).state, TradeState.OPEN)


class ExitTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_partial_exit_is_partially_exited(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.10"))
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.04"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(lifecycle.position.entry_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.exit_volume, Decimal("0.04"))
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.06"))
        self.assertTrue(lifecycle.is_open)

    def test_full_exit_is_closed(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.10"))
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.10"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.CLOSED)
        self.assertEqual(lifecycle.position.open_volume, Decimal("0"))
        self.assertEqual(lifecycle.position.net_volume, Decimal("0"))
        self.assertTrue(lifecycle.is_closed)

    def test_multiple_exits_close_the_position(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade, minute=5, deal_direction=SELL, entry_classification=OUT, volume=Decimal("0.06")
        )
        create_execution(
            trade, minute=9, deal_direction=SELL, entry_classification=OUT, volume=Decimal("0.04")
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.CLOSED)
        self.assertEqual(lifecycle.position.exit_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.exit_count, 2)

    def test_out_by_classification_closes_the_position(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=OUT_BY,
            volume=Decimal("0.10"),
            external_position_id="999",
        )

        self.assertIs(derive_lifecycle(trade).state, TradeState.CLOSED)


class ReversalTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_in_out_deal_closing_and_reopening_is_a_reversal(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=INOUT,
            volume=Decimal("0.30"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertTrue(lifecycle.position.is_reversal)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(lifecycle.position.entry_volume, Decimal("0.30"))
        self.assertEqual(lifecycle.position.exit_volume, Decimal("0.10"))
        self.assertEqual(lifecycle.position.net_volume, Decimal("-0.20"))
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.20"))

    def test_reversal_episode_can_be_closed(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=INOUT,
            volume=Decimal("0.30"),
        )
        create_execution(
            trade,
            minute=20,
            deal_direction=BUY,
            entry_classification=OUT,
            volume=Decimal("0.20"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.CLOSED)
        self.assertTrue(lifecycle.position.is_reversal)
        self.assertEqual(lifecycle.position.net_volume, Decimal("0"))

    def test_in_out_deal_that_only_reduces_is_not_a_reversal(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.30"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=INOUT,
            volume=Decimal("0.10"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertFalse(lifecycle.position.is_reversal)
        self.assertIs(lifecycle.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(lifecycle.position.open_volume, Decimal("0.20"))


class InvalidSequenceTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_exit_without_an_open_position_is_invalid(self):
        trade = create_trade(self.account)
        create_execution(
            trade, deal_direction=SELL, entry_classification=OUT, volume=Decimal("0.10")
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.INVALID)
        self.assertIn("no open position", lifecycle.reason.lower())

    def test_exit_larger_than_the_open_position_is_invalid(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(
            trade,
            minute=10,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.20"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.INVALID)
        self.assertIn("larger than the open position", lifecycle.reason.lower())

    def test_entry_opposing_the_open_position_is_invalid(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"), minute=0)
        create_execution(trade, minute=10, deal_direction=SELL, volume=Decimal("0.10"))

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.INVALID)
        self.assertIn("opposes", lifecycle.reason.lower())

    def test_in_out_deal_without_an_open_position_is_invalid(self):
        trade = create_trade(self.account)
        create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=INOUT,
            volume=Decimal("0.10"),
        )

        lifecycle = derive_lifecycle(trade)
        self.assertIs(lifecycle.state, TradeState.INVALID)
        self.assertIn("no open position", lifecycle.reason.lower())


class PositionInvariantTests(TestCase):
    def test_open_volume_matches_opened_minus_closed(self):
        account = create_account()
        trade = create_trade(account)
        create_execution(trade, volume=Decimal("0.30"), minute=0)
        create_execution(
            trade, minute=5, deal_direction=SELL, entry_classification=OUT, volume=Decimal("0.10")
        )

        position = derive_position(trade.executions.all())
        self.assertEqual(position.open_volume, position.entry_volume - position.exit_volume)
        self.assertIsNone(position.invalid_reason)
