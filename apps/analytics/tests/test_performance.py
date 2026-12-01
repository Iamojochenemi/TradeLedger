from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase

from apps.analytics.services.performance import (
    MixedCurrencyError,
    analyse_performance,
    analyse_performance_by_currency,
    load_trades,
)
from apps.journal.models import Trade, TradeExecution, TradingSetup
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


def when(day=5, hour=11, minute=0):
    return datetime(2026, 1, day, hour, minute, tzinfo=timezone.utc)


class PerformanceTestCase(TestCase):
    def setUp(self):
        self.account = create_account()

    def traded(
        self,
        *,
        account=None,
        profit="0",
        risk=None,
        symbol="EURUSD",
        direction=BUY,
        timeframe="H1",
        setup=None,
        open_at=None,
        close_at=None,
        **trade_values,
    ):
        values = {
            "symbol": symbol,
            "direction": direction,
            "timeframe": timeframe,
            "setup": setup,
        }
        if risk is not None:
            values["planned_risk_amount"] = Decimal(risk)
        values.update(trade_values)
        trade = create_trade(account or self.account, **values)
        close_time = close_at or when(5, 11)
        entry_direction = BUY if direction == BUY else SELL
        exit_direction = SELL if direction == BUY else BUY
        create_execution(
            trade,
            executed_at=open_at or close_time - timedelta(hours=1),
            deal_direction=entry_direction,
            entry_classification=IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
        )
        create_execution(
            trade,
            executed_at=close_time,
            deal_direction=exit_direction,
            entry_classification=OUT,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            profit=Decimal(profit),
        )
        return trade

    def reversal(self, *, profit="10", risk=None, close_at=None):
        trade = create_trade(
            self.account,
            planned_volume=Decimal("0.20"),
            **({"planned_risk_amount": Decimal(risk)} if risk else {}),
        )
        create_execution(
            trade,
            executed_at=when(5, 10),
            deal_direction=BUY,
            entry_classification=IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
        )
        create_execution(
            trade,
            executed_at=when(5, 10, 30),
            deal_direction=SELL,
            entry_classification=INOUT,
            price=Decimal("1.12000"),
            volume=Decimal("0.20"),
            profit=Decimal(profit),
        )
        create_execution(
            trade,
            executed_at=close_at or when(5, 11),
            deal_direction=BUY,
            entry_classification=OUT,
            price=Decimal("1.09000"),
            volume=Decimal("0.10"),
        )
        return trade


class EmptyAndSingleTradeTests(PerformanceTestCase):
    def test_empty_report_explains_missing_metrics(self):
        report = analyse_performance([])

        self.assertIsNone(report.currency)
        self.assertEqual(report.sample.total_trades, 0)
        self.assertEqual(report.overall.net_pnl, Decimal("0"))
        self.assertFalse(report.overall.profit_factor.available)
        self.assertIn("No losing", report.overall.profit_factor.reason)
        self.assertFalse(report.overall.expectancy.available)
        self.assertFalse(report.directional.win_rate.available)
        self.assertEqual(report.by_symbol.groups, ())

    def test_single_win_has_all_basic_metrics(self):
        self.traded(profit="10.00", risk="100.00")

        report = analyse_performance(load_trades())

        self.assertEqual(report.sample.closed_trades, 1)
        self.assertEqual(report.overall.wins, 1)
        self.assertEqual(report.overall.losses, 0)
        self.assertEqual(report.overall.net_pnl, Decimal("10.00"))
        self.assertEqual(report.overall.gross_profit, Decimal("10.00"))
        self.assertEqual(report.overall.gross_loss, Decimal("0"))
        self.assertEqual(report.overall.expectancy.value, Decimal("10.00"))
        self.assertEqual(report.overall.average_win.value, Decimal("10.00"))
        self.assertEqual(report.overall.largest_win.value, Decimal("10.00"))
        self.assertFalse(report.overall.average_loss.available)
        self.assertFalse(report.overall.profit_factor.available)
        self.assertEqual(report.overall.max_drawdown.value, Decimal("0"))
        self.assertEqual(report.overall.winning_streak.value, 1)
        self.assertEqual(report.overall.losing_streak.value, 0)
        self.assertEqual(
            report.overall.average_duration.value, timedelta(hours=1)
        )
        self.assertEqual(report.directional.win_rate.value, Decimal("1"))
        self.assertEqual(report.directional.average_r.value, Decimal("0.1"))
        self.assertEqual(report.directional.total_r.value, Decimal("0.1"))


class OutcomeAndDrawdownTests(PerformanceTestCase):
    def test_mixed_outcomes_and_profit_factor(self):
        self.traded(profit="10.00")
        self.traded(profit="-5.00")
        self.traded(profit="0")

        report = analyse_performance(load_trades())

        self.assertEqual(report.overall.wins, 1)
        self.assertEqual(report.overall.losses, 1)
        self.assertEqual(report.overall.breakevens, 1)
        self.assertEqual(report.overall.net_pnl, Decimal("5.00"))
        self.assertEqual(report.overall.gross_profit, Decimal("10.00"))
        self.assertEqual(report.overall.gross_loss, Decimal("-5.00"))
        self.assertEqual(report.overall.profit_factor.value, Decimal("2"))
        self.assertEqual(report.overall.expectancy.value, Decimal("5.00") / 3)
        self.assertEqual(report.overall.average_loss.value, Decimal("-5.00"))
        self.assertEqual(report.directional.win_rate.value, Decimal("0.5"))

    def test_drawdown_uses_chronological_cumulative_net(self):
        # Inserted out of chronological order on purpose.
        self.traded(profit="-20.00", close_at=when(2, 11))
        self.traded(profit="5.00", close_at=when(3, 11))
        self.traded(profit="10.00", close_at=when(1, 11))

        report = analyse_performance(load_trades())

        self.assertEqual(report.overall.net_pnl, Decimal("-5.00"))
        self.assertEqual(report.overall.max_drawdown.value, Decimal("20.00"))
        self.assertEqual(report.overall.winning_streak.value, 1)
        self.assertEqual(report.overall.losing_streak.value, 1)

    def test_breakeven_breaks_both_streaks(self):
        self.traded(profit="10.00", close_at=when(1, 11))
        self.traded(profit="10.00", close_at=when(2, 11))
        self.traded(profit="0", close_at=when(3, 11))
        self.traded(profit="-1.00", close_at=when(4, 11))
        self.traded(profit="-2.00", close_at=when(5, 11))

        report = analyse_performance(load_trades())

        self.assertEqual(report.overall.winning_streak.value, 2)
        self.assertEqual(report.overall.losing_streak.value, 2)


class ReversalAndRTests(PerformanceTestCase):
    def test_reversals_are_in_financial_totals_but_not_directional_sample(self):
        self.traded(profit="-10.00", risk="100.00")
        self.reversal(profit="50.00", risk="100.00")

        report = analyse_performance(load_trades())

        self.assertEqual(report.sample.closed_reversals, 1)
        self.assertEqual(report.overall.net_pnl, Decimal("40.00"))
        self.assertEqual(report.overall.wins, 1)
        self.assertEqual(report.overall.losses, 1)
        self.assertEqual(report.directional.sample_size, 1)
        self.assertEqual(report.directional.excluded_reversals, 1)
        self.assertEqual(report.directional.win_rate.value, Decimal("0"))
        self.assertEqual(report.directional.trades_with_r, 1)

    def test_r_metrics_use_only_defined_r_on_non_reversal_trades(self):
        self.traded(profit="10.00", risk="100.00")
        self.traded(profit="-5.00", risk="50.00")
        self.traded(profit="10.00")  # no planned risk
        self.reversal(profit="10.00", risk="100.00")

        report = analyse_performance(load_trades())

        self.assertEqual(report.directional.sample_size, 3)
        self.assertEqual(report.directional.trades_with_r, 2)
        self.assertEqual(report.directional.trades_without_r, 1)
        self.assertEqual(report.directional.total_r.value, Decimal("0"))
        self.assertEqual(report.directional.average_r.value, Decimal("0"))
        self.assertEqual(report.directional.excluded_reversals, 1)

    def test_r_metrics_explain_absence(self):
        self.traded(profit="10.00")

        report = analyse_performance(load_trades())

        self.assertFalse(report.directional.average_r.available)
        self.assertIn(
            "defined R", report.directional.average_r.reason
        )


class SampleAndBreakdownTests(PerformanceTestCase):
    def test_sample_counts_every_lifecycle_group(self):
        self.traded(profit="1.00")
        create_trade(self.account)  # PLANNED
        open_trade = create_trade(self.account)
        create_execution(open_trade, entry_classification=IN)
        create_trade(self.account, status=Trade.Status.CANCELLED)
        invalid = create_trade(self.account)
        create_execution(invalid, entry_classification=OUT, deal_direction=SELL)

        report = analyse_performance(load_trades())

        self.assertEqual(report.sample.total_trades, 5)
        self.assertEqual(report.sample.closed_trades, 1)
        self.assertEqual(report.sample.open_trades, 1)
        self.assertEqual(report.sample.planned_trades, 1)
        self.assertEqual(report.sample.cancelled_trades, 1)
        self.assertEqual(report.sample.invalid_trades, 1)

    def test_breakdowns_by_symbol_setup_timeframe_and_account(self):
        setup = TradingSetup(name="Breakout")
        setup.full_clean()
        setup.save()
        self.traded(profit="10.00", symbol="EURUSD", setup=setup, timeframe="H1")
        self.traded(profit="-4.00", symbol="GBPUSD", timeframe="H4")
        self.traded(profit="2.00", symbol="EURUSD", setup=setup, timeframe="H1")

        report = analyse_performance(load_trades())

        symbols = {group.key: group for group in report.by_symbol.groups}
        self.assertEqual(symbols["EURUSD"].metrics.overall.net_pnl, Decimal("12.00"))
        self.assertEqual(symbols["GBPUSD"].metrics.overall.net_pnl, Decimal("-4.00"))

        setups = {group.key: group for group in report.by_setup.groups}
        self.assertEqual(setups[str(setup.pk)].metrics.overall.net_pnl, Decimal("12.00"))
        self.assertEqual(setups["none"].label, "No setup")

        timeframes = {group.key: group for group in report.by_timeframe.groups}
        self.assertEqual(timeframes["H1"].metrics.overall.closed_trades, 2)

        accounts = {group.key: group for group in report.by_account.groups}
        self.assertEqual(
            accounts[str(self.account.pk)].metrics.overall.net_pnl,
            Decimal("8.00"),
        )

    def test_account_breakdown_keeps_same_currency_accounts_separate(self):
        other = create_account(
            name="Second USD",
            account_currency="USD",
            account_identifier="USD-2",
        )
        self.traded(profit="10.00")
        self.traded(account=other, profit="20.00")

        report = analyse_performance(load_trades())
        accounts = {group.key: group for group in report.by_account.groups}

        self.assertEqual(len(accounts), 2)
        self.assertEqual(
            accounts[str(self.account.pk)].metrics.overall.net_pnl,
            Decimal("10.00"),
        )
        self.assertEqual(
            accounts[str(other.pk)].metrics.overall.net_pnl,
            Decimal("20.00"),
        )

    def test_direction_breakdown_excludes_reversals(self):
        self.traded(profit="10.00", direction=BUY)
        self.traded(profit="-5.00", direction=SELL)
        self.reversal(profit="20.00")

        report = analyse_performance(load_trades())

        directions = {group.key: group for group in report.by_direction.groups}
        self.assertEqual(set(directions), {"BUY", "SELL"})
        self.assertEqual(directions["BUY"].metrics.overall.wins, 1)
        self.assertEqual(directions["SELL"].metrics.overall.losses, 1)
        self.assertEqual(report.by_direction.excluded_reversals, 1)
        self.assertEqual(report.overall.net_pnl, Decimal("25.00"))

    def test_monthly_day_and_week_period_grouping(self):
        self.traded(profit="1.00", close_at=when(5, 11))
        self.traded(profit="2.00", close_at=datetime(2026, 2, 5, 11, tzinfo=timezone.utc))
        self.traded(profit="3.00", close_at=datetime(2026, 1, 6, 11, tzinfo=timezone.utc))

        monthly = analyse_performance(load_trades(), period="month")
        daily = analyse_performance(load_trades(), period="day")
        weekly = analyse_performance(load_trades(), period="week")

        self.assertEqual([group.key for group in monthly.by_period.groups], ["2026-01", "2026-02"])
        self.assertEqual([group.key for group in daily.by_period.groups], ["2026-01-05", "2026-01-06", "2026-02-05"])
        self.assertTrue(all("W" in group.key for group in weekly.by_period.groups))

    def test_unsupported_period_is_rejected(self):
        with self.assertRaises(ValueError):
            analyse_performance(load_trades(), period="quarter")


class EquityCurveTests(PerformanceTestCase):
    def test_empty_report_has_an_empty_curve(self):
        self.assertEqual(analyse_performance([]).equity_curve, ())

    def test_curve_accumulates_in_close_time_order(self):
        # Created last, but closed first: the curve must follow close time.
        late = self.traded(profit="30", close_at=when(7, 12))
        early = self.traded(profit="-10", close_at=when(6, 9))

        report = analyse_performance([late, early])
        curve = report.equity_curve

        self.assertEqual([point.trade_id for point in curve], [early.pk, late.pk])
        self.assertEqual([point.cumulative for point in curve], [Decimal("-10"), Decimal("20")])
        self.assertEqual(curve[-1].cumulative, report.overall.net_pnl)

    def test_reversal_episodes_remain_in_the_curve(self):
        normal = self.traded(profit="10", close_at=when(5, 11))
        reversal = self.reversal(profit="5", close_at=when(6, 12))

        report = analyse_performance([reversal, normal])

        self.assertEqual(report.equity_curve[-1].trade_id, reversal.pk)
        self.assertEqual(report.equity_curve[-1].cumulative, report.overall.net_pnl)

    def test_open_and_planned_trades_do_not_enter_the_curve(self):
        create_trade(self.account)  # planned, no executions
        self.traded(profit="10")

        report = analyse_performance(self.account.trades.all())

        self.assertEqual(len(report.equity_curve), 1)


class ActivityDateFilterTests(PerformanceTestCase):
    def test_activity_basis_filters_on_the_last_execution(self):
        trade = self.traded(profit="10", close_at=when(5, 11))
        Trade.objects.filter(pk=trade.pk).update(
            created_at=datetime(2026, 3, 1, tzinfo=timezone.utc)
        )

        activity = load_trades(start=when(1), end=when(20), by="activity")
        journal = load_trades(start=when(1), end=when(20))

        self.assertEqual(list(activity), [trade])
        self.assertEqual(list(journal), [])

    def test_trade_without_executions_falls_back_to_its_journal_date(self):
        trade = create_trade(self.account)
        Trade.objects.filter(pk=trade.pk).update(
            created_at=datetime(2026, 3, 1, tzinfo=timezone.utc)
        )

        march = load_trades(start=when(1), end=datetime(2026, 3, 31, tzinfo=timezone.utc), by="activity")
        january = load_trades(start=when(1), end=when(20), by="activity")

        self.assertEqual(list(march), [trade])
        self.assertEqual(list(january), [])

    def test_activity_basis_keeps_the_account_filter(self):
        other = create_account("Second Account")
        ours = self.traded(profit="10")
        theirs = self.traded(account=other, profit="10")

        rows = list(load_trades(account=self.account, start=when(1), end=when(20), by="activity"))

        self.assertEqual(rows, [ours])
        self.assertNotIn(theirs, rows)

    def test_unknown_basis_is_rejected(self):
        with self.assertRaises(ValueError):
            load_trades(by="profit")


class CurrencyAndQueryTests(PerformanceTestCase):
    def test_mixed_currencies_are_refused_for_a_single_report(self):
        eur = create_account(
            name="Euro Account",
            account_currency="EUR",
            account_identifier="EUR-1",
        )
        self.traded(profit="10.00")
        create_trade(eur, symbol="EURUSD", direction=BUY, timeframe="H1")
        create_execution(
            create_trade(eur, symbol="EURUSD"),
            entry_classification=IN,
        )

        with self.assertRaises(MixedCurrencyError):
            analyse_performance(load_trades())

    def test_by_currency_returns_separate_reports(self):
        eur = create_account(
            name="Euro Account",
            account_currency="EUR",
            account_identifier="EUR-1",
        )
        self.traded(profit="10.00")
        trade = create_trade(eur, symbol="EURUSD", direction=BUY, timeframe="H1")
        create_execution(trade, executed_at=when(5, 10))
        create_execution(
            trade,
            executed_at=when(5, 11),
            entry_classification=OUT,
            deal_direction=SELL,
            profit=Decimal("20.00"),
        )

        reports = analyse_performance_by_currency(load_trades())

        self.assertEqual(list(reports), ["EUR", "USD"])
        self.assertEqual(reports["USD"].overall.net_pnl, Decimal("10.00"))
        self.assertEqual(reports["EUR"].overall.net_pnl, Decimal("20.00"))

    def test_load_trades_filters_by_account_and_created_at(self):
        other = create_account(
            name="Other Account",
            account_currency="USD",
            account_identifier="OTHER-1",
        )
        first = self.traded(profit="1.00")
        second = self.traded(profit="2.00")
        create_trade(other, symbol="GBPUSD")

        Trade.objects.filter(pk=first.pk).update(
            created_at=datetime(2025, 1, 1, tzinfo=timezone.utc)
        )
        Trade.objects.filter(pk=second.pk).update(
            created_at=datetime(2025, 6, 1, tzinfo=timezone.utc)
        )

        account_rows = load_trades(account=self.account)
        dated_rows = load_trades(
            account=self.account,
            start=datetime(2025, 3, 1, tzinfo=timezone.utc),
        )

        self.assertEqual(account_rows.count(), 2)
        self.assertEqual(dated_rows.count(), 1)
        self.assertEqual(dated_rows.get().pk, second.pk)
