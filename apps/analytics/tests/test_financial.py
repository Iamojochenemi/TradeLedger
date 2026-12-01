from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase

from apps.analytics.services.financial import (
    FinancialCalculationError,
    TradeOutcome,
    calculate_execution_net,
    calculate_trade_financials,
    summarise_financials,
)
from apps.imports.services.commit import commit_preview
from apps.imports.tests.stage7_support import deal_row, parsed_batch
from apps.imports.tests.support import ImportTestCase
from apps.journal.models import Trade, TradeExecution
from apps.journal.services.lifecycle import TradeState
from apps.journal.tests.factories import (
    create_account,
    create_execution,
    create_trade,
)

ZERO = Decimal("0")
BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT
INOUT = TradeExecution.EntryClassification.INOUT
OUT_BY = TradeExecution.EntryClassification.OUT_BY


def add(
    trade,
    *,
    minute=0,
    classification=IN,
    direction=BUY,
    price="1.10000",
    volume="0.10",
    commission="0",
    swap="0",
    fee="0",
    profit="0",
):
    return create_execution(
        trade,
        minute=minute,
        entry_classification=classification,
        deal_direction=direction,
        price=Decimal(price),
        volume=Decimal(volume),
        commission=Decimal(commission),
        swap=Decimal(swap),
        fee=Decimal(fee),
        profit=Decimal(profit),
        executed_at=datetime(2026, 1, 5, 10, minute, tzinfo=timezone.utc),
    )


def close(trade, *, profit="0", direction=SELL, minute=10, price="1.10000"):
    """A full exit matching the usual 0.10 entry volume."""
    return add(
        trade,
        minute=minute,
        classification=OUT,
        direction=direction,
        price=price,
        profit=profit,
    )


class BasicFinancialTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_planned_trade_has_zero_financials(self):
        trade = create_trade(self.account)

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.PLANNED)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.currency, "USD")
        self.assertEqual(result.entry_volume, ZERO)
        self.assertEqual(result.exit_volume, ZERO)
        self.assertIsNone(result.vwap_entry)
        self.assertIsNone(result.vwap_exit)
        self.assertEqual(result.net_pnl, ZERO)
        self.assertEqual(result.realised_pnl, ZERO)
        self.assertIsNone(result.outcome)
        self.assertIn("closed trades", result.outcome_reason)
        self.assertIsNone(result.r_multiple)
        self.assertIsNone(result.duration)

    def test_single_entry_is_open_with_no_realised_pnl(self):
        trade = create_trade(self.account)
        add(trade, commission="-0.50")

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.OPEN)
        self.assertEqual(result.entry_volume, Decimal("0.10"))
        self.assertEqual(result.open_volume, Decimal("0.10"))
        self.assertEqual(result.exit_volume, ZERO)
        self.assertEqual(result.vwap_entry, Decimal("1.10000"))
        self.assertIsNone(result.vwap_exit)
        self.assertEqual(result.commission, Decimal("-0.50"))
        self.assertEqual(result.net_pnl, Decimal("-0.50"))
        self.assertEqual(result.realised_pnl, ZERO)
        self.assertEqual(result.duration, timedelta(0))
        self.assertIsNone(result.outcome)

    def test_multiple_entries_are_volume_weighted(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.40"))
        add(trade, minute=0, price="1.10000", volume="0.10")
        add(trade, minute=30, price="1.20000", volume="0.30")

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.FULLY_ENTERED)
        self.assertEqual(result.entry_volume, Decimal("0.40"))
        self.assertEqual(result.vwap_entry, Decimal("1.17500"))
        self.assertEqual(result.duration, timedelta(minutes=30))
        self.assertEqual(result.execution_count, 2)

    def test_short_trade_uses_the_same_volume_and_price_rules(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.10"))
        add(
            trade,
            direction=SELL,
            price="1.20000",
            volume="0.10",
        )
        add(
            trade,
            minute=10,
            classification=OUT,
            direction=BUY,
            price="1.10000",
            profit="10.00",
        )

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertEqual(result.vwap_entry, Decimal("1.20000"))
        self.assertEqual(result.vwap_exit, Decimal("1.10000"))
        self.assertEqual(result.net_pnl, Decimal("10.00"))
        self.assertIs(result.outcome, TradeOutcome.WIN)

    def test_costs_keep_broker_sign_convention(self):
        trade = create_trade(self.account)
        add(trade, commission="-1.00", swap="-0.50", fee="-0.25")
        close(trade, profit="10.00")

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertEqual(result.gross_profit, Decimal("10.00"))
        self.assertEqual(result.commission, Decimal("-1.00"))
        self.assertEqual(result.swap, Decimal("-0.50"))
        self.assertEqual(result.fee, Decimal("-0.25"))
        self.assertEqual(result.net_pnl, Decimal("8.25"))
        self.assertEqual(result.realised_pnl, Decimal("8.25"))


class PartialExitTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def _partially_exited_trade(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.20"))
        add(trade, volume="0.20", commission="-2.00")
        add(
            trade,
            minute=10,
            classification=OUT,
            direction=SELL,
            price="1.12000",
            volume="0.10",
            profit="5.00",
            commission="-1.00",
        )
        return trade

    def test_partial_exit_reports_realised_profit_and_allocated_entry_costs(self):
        trade = self._partially_exited_trade()

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.PARTIALLY_EXITED)
        self.assertEqual(result.entry_volume, Decimal("0.20"))
        self.assertEqual(result.exit_volume, Decimal("0.10"))
        self.assertEqual(result.open_volume, Decimal("0.10"))
        self.assertEqual(result.vwap_exit, Decimal("1.12000"))
        self.assertEqual(result.gross_profit, Decimal("5.00"))
        self.assertEqual(result.net_pnl, Decimal("2.00"))
        # Half of the -2.00 entry commission belongs to the closed half.
        self.assertEqual(result.realised_costs, Decimal("-2.00"))
        self.assertEqual(result.realised_pnl, Decimal("3.00"))
        self.assertIsNone(result.outcome)
        self.assertIn("closed trades", result.outcome_reason)
        self.assertIsNone(result.r_multiple)

    def test_closing_the_remainder_makes_realised_equal_net(self):
        trade = self._partially_exited_trade()
        add(
            trade,
            minute=20,
            classification=OUT,
            direction=SELL,
            price="1.13000",
            volume="0.10",
            profit="6.00",
            commission="-1.00",
        )

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertEqual(result.exit_volume, Decimal("0.20"))
        self.assertEqual(result.vwap_exit, Decimal("1.12500"))
        self.assertEqual(result.net_pnl, Decimal("7.00"))
        self.assertEqual(result.realised_pnl, result.net_pnl)
        self.assertIs(result.outcome, TradeOutcome.WIN)


class OutcomeAndRTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def _closed_trade(self, *, profit, risk=None):
        values = {}
        if risk is not None:
            values["planned_risk_amount"] = Decimal(risk)
        trade = create_trade(self.account, **values)
        add(trade)
        close(trade, profit=profit)
        return trade

    def test_outcome_uses_one_cent_breakeven_boundary(self):
        self.assertIs(
            calculate_trade_financials(self._closed_trade(profit="0.01")).outcome,
            TradeOutcome.WIN,
        )
        self.assertIs(
            calculate_trade_financials(self._closed_trade(profit="0.00")).outcome,
            TradeOutcome.BREAKEVEN,
        )
        self.assertIs(
            calculate_trade_financials(self._closed_trade(profit="-0.01")).outcome,
            TradeOutcome.LOSS,
        )

    def test_r_multiple_uses_planned_risk_not_realised_loss(self):
        trade = self._closed_trade(profit="20.00", risk="100.00")

        result = calculate_trade_financials(trade)

        self.assertEqual(result.r_multiple, Decimal("0.20"))
        self.assertIsNone(result.r_multiple_reason)

    def test_r_multiple_is_absent_without_planned_risk(self):
        trade = self._closed_trade(profit="20.00")

        result = calculate_trade_financials(trade)

        self.assertIsNone(result.r_multiple)
        self.assertIn("planned monetary risk", result.r_multiple_reason)

    def test_r_multiple_is_absent_while_open(self):
        trade = create_trade(self.account, planned_risk_amount=Decimal("100.00"))
        add(trade)

        result = calculate_trade_financials(trade)

        self.assertIsNone(result.r_multiple)
        self.assertIn("closed trades", result.r_multiple_reason)

    def test_planned_rr_uses_planned_entry_stop_and_target(self):
        trade = create_trade(
            self.account,
            planned_entry=Decimal("1.10000"),
            planned_stop_loss=Decimal("1.09000"),
            planned_take_profit=Decimal("1.13000"),
        )

        result = calculate_trade_financials(trade)

        self.assertEqual(result.planned_rr, Decimal("3"))
        self.assertIsNone(result.planned_rr_reason)

    def test_planned_rr_is_absent_when_values_are_missing_or_equal(self):
        missing = create_trade(
            self.account,
            planned_entry=Decimal("1.10000"),
            planned_stop_loss=Decimal("1.09000"),
        )
        equal = create_trade(
            self.account,
            planned_entry=Decimal("1.10000"),
            planned_stop_loss=Decimal("1.10000"),
            planned_take_profit=Decimal("1.13000"),
        )

        self.assertIsNone(calculate_trade_financials(missing).planned_rr)
        self.assertIn(
            "planned entry",
            calculate_trade_financials(missing).planned_rr_reason.lower(),
        )
        self.assertIsNone(calculate_trade_financials(equal).planned_rr)
        self.assertIn(
            "must differ", calculate_trade_financials(equal).planned_rr_reason
        )


class ReversalTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_reversal_decomposes_volume_without_duplicating_profit(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.30"))
        add(trade, minute=0, price="1.10000", volume="0.10")
        add(
            trade,
            minute=10,
            classification=INOUT,
            direction=SELL,
            price="1.12000",
            volume="0.30",
            commission="-0.30",
        )
        add(
            trade,
            minute=20,
            classification=OUT,
            direction=BUY,
            price="1.09000",
            volume="0.20",
            profit="8.00",
            commission="-0.20",
        )

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertTrue(result.is_reversal)
        self.assertEqual(result.entry_volume, Decimal("0.30"))
        self.assertEqual(result.exit_volume, Decimal("0.30"))
        self.assertEqual(result.open_volume, ZERO)
        self.assertEqual(
            result.vwap_entry.quantize(Decimal("0.00001")), Decimal("1.11333")
        )
        self.assertEqual(result.vwap_exit, Decimal("1.10000"))
        self.assertEqual(result.gross_profit, Decimal("8.00"))
        self.assertEqual(result.commission, Decimal("-0.50"))
        self.assertEqual(result.net_pnl, Decimal("7.50"))
        self.assertEqual(result.realised_pnl, result.net_pnl)

    def test_inout_that_only_reduces_is_not_a_reversal(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.30"))
        add(trade, volume="0.30", commission="-0.30")
        add(
            trade,
            minute=10,
            classification=INOUT,
            direction=SELL,
            price="1.12000",
            volume="0.10",
            commission="-0.10",
        )

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.PARTIALLY_EXITED)
        self.assertFalse(result.is_reversal)
        self.assertEqual(result.entry_volume, Decimal("0.30"))
        self.assertEqual(result.exit_volume, Decimal("0.10"))
        self.assertEqual(result.open_volume, Decimal("0.20"))
        self.assertEqual(result.vwap_exit, Decimal("1.12000"))
        self.assertEqual(result.net_pnl, Decimal("-0.40"))
        self.assertEqual(result.realised_costs, Decimal("-0.20"))
        self.assertEqual(result.realised_pnl, Decimal("-0.20"))

    def test_out_by_close_is_financially_closed(self):
        trade = create_trade(self.account)
        add(trade)
        add(
            trade,
            minute=10,
            classification=OUT_BY,
            direction=SELL,
            profit="2.00",
        )

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertIs(result.outcome, TradeOutcome.WIN)
        self.assertEqual(result.net_pnl, Decimal("2.00"))


class ValidationAndEdgeCaseTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_invalid_sequence_is_not_given_a_value(self):
        trade = create_trade(self.account)
        add(trade, classification=OUT, direction=SELL, profit="5.00")

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.INVALID)
        self.assertFalse(result.is_valid)
        self.assertTrue(result.invalid_reason)
        self.assertIsNone(result.realised_pnl)
        self.assertIsNone(result.outcome)
        self.assertIn("invalid", result.outcome_reason.lower())
        self.assertIsNone(result.r_multiple)
        self.assertIsNone(result.vwap_entry)

    def test_execution_from_another_trade_is_rejected(self):
        trade = create_trade(self.account)
        other = create_trade(self.account)
        foreign = add(other)

        with self.assertRaises(FinancialCalculationError):
            calculate_trade_financials(trade, [foreign])

    def test_duplicate_execution_in_input_is_rejected(self):
        trade = create_trade(self.account)
        execution = add(trade)

        with self.assertRaises(FinancialCalculationError):
            calculate_trade_financials(trade, [execution, execution])

    def test_duplicate_unsaved_execution_in_input_is_rejected(self):
        trade = create_trade(self.account)
        execution = TradeExecution(
            account=self.account,
            trade=trade,
            deal_direction=BUY,
            entry_classification=IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 1, 5, 10, tzinfo=timezone.utc),
        )

        with self.assertRaises(FinancialCalculationError):
            calculate_trade_financials(trade, [execution, execution])

    def test_unsaved_trade_is_rejected(self):
        with self.assertRaises(FinancialCalculationError):
            calculate_trade_financials(Trade())

    def test_explicit_executions_are_sorted_before_calculation(self):
        trade = create_trade(self.account, planned_volume=Decimal("0.20"))
        first = add(trade, minute=0, price="1.10000")
        second = add(trade, minute=10, price="1.20000")

        result = calculate_trade_financials(trade, [second, first])

        self.assertEqual(result.vwap_entry, Decimal("1.15000"))
        self.assertEqual(result.duration, timedelta(minutes=10))

    def test_execution_net_contribution(self):
        trade = create_trade(self.account)
        execution = add(
            trade, profit="2.00", commission="-0.50", swap="-0.25", fee="-0.10"
        )

        self.assertEqual(calculate_execution_net(execution), Decimal("1.15"))

    def test_repeat_calculation_is_identical(self):
        trade = create_trade(self.account, planned_risk_amount=Decimal("100.00"))
        add(trade, commission="-1.00")
        close(trade, profit="20.00")

        first = calculate_trade_financials(trade)
        second = calculate_trade_financials(trade)

        self.assertEqual(first, second)


class SummaryTests(TestCase):
    def setUp(self):
        self.usd = create_account()
        self.eur = create_account(
            name="Euro Account",
            account_currency="EUR",
            account_identifier="EUR-1",
        )

    def _closed(self, account, profit, *, risk=None):
        values = {}
        if risk is not None:
            values["planned_risk_amount"] = Decimal(risk)
        trade = create_trade(account, **values)
        add(trade)
        close(trade, profit=profit)
        return trade

    def test_summary_is_grouped_by_currency_and_never_blended(self):
        usd = self._closed(self.usd, "10.00", risk="100.00")
        eur = self._closed(self.eur, "20.00")

        summaries = summarise_financials(
            [calculate_trade_financials(usd), calculate_trade_financials(eur)]
        )

        self.assertEqual(list(summaries), ["EUR", "USD"])
        self.assertEqual(summaries["USD"].net_pnl, Decimal("10.00"))
        self.assertEqual(summaries["EUR"].net_pnl, Decimal("20.00"))
        self.assertEqual(summaries["USD"].trades_with_r, 1)
        self.assertEqual(summaries["EUR"].trades_without_r, 1)

    def test_invalid_trades_are_counted_but_excluded_from_totals(self):
        valid = self._closed(self.usd, "10.00")
        invalid = create_trade(self.usd)
        add(invalid, classification=OUT, direction=SELL, profit="-3.00")

        summary = summarise_financials(
            [calculate_trade_financials(valid), calculate_trade_financials(invalid)]
        )["USD"]

        self.assertEqual(summary.trade_count, 2)
        self.assertEqual(summary.valid_count, 1)
        self.assertEqual(summary.invalid_count, 1)
        self.assertEqual(summary.net_pnl, Decimal("10.00"))
        self.assertEqual(summary.state_counts["CLOSED"], 1)
        self.assertEqual(summary.state_counts["INVALID"], 1)

    def test_summary_counts_reversals(self):
        trade = create_trade(self.usd)
        add(trade)
        add(
            trade,
            minute=10,
            classification=INOUT,
            direction=SELL,
            volume="0.20",
            price="1.12000",
        )
        add(
            trade,
            minute=20,
            classification=OUT,
            direction=BUY,
            volume="0.10",
            price="1.09000",
            profit="2.00",
        )

        summary = summarise_financials([calculate_trade_financials(trade)])["USD"]

        self.assertEqual(summary.reversal_count, 1)
        self.assertEqual(summary.closed_count, 1)

    def test_empty_summary_is_empty(self):
        self.assertEqual(summarise_financials([]), {})


class ImportedTradeFinancialTests(ImportTestCase):
    def test_a_committed_import_calculates_like_any_other_trade(self):
        batch = parsed_batch(
            self.account,
            deal_row(ticket="1001", position="555"),
            deal_row(
                ticket="1002",
                position="555",
                side="sell",
                classification="out",
                profit="50.00",
            ),
        )
        commit_preview(batch=batch, timeframe=Trade.Timeframe.H1)
        trade = Trade.objects.get(source=Trade.Source.IMPORTED)

        result = calculate_trade_financials(trade)

        self.assertIs(result.state, TradeState.CLOSED)
        self.assertTrue(result.is_valid)
        self.assertEqual(result.gross_profit, Decimal("50.00"))
        self.assertEqual(result.commission, Decimal("-1.00"))
        self.assertEqual(result.net_pnl, Decimal("49.00"))
        self.assertEqual(result.realised_pnl, Decimal("49.00"))
        self.assertIs(result.outcome, TradeOutcome.WIN)
        self.assertIsNone(result.r_multiple)
        self.assertIn("planned monetary risk", result.r_multiple_reason)
