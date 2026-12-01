"""View tests for the dashboard and analytics pages."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.journal.models import Trade, TradeEvent
from apps.journal.tests.factories import (
    create_account,
    create_execution,
    create_trade,
)


def closed_trade(
    account,
    *,
    profit="10",
    close_at=None,
    symbol="EURUSD",
    direction=Trade.Direction.BUY,
    **trade_values,
):
    """A trade with one entry and one closing exit, so it is CLOSED."""
    trade = create_trade(
        account, symbol=symbol, direction=direction, **trade_values
    )
    closing = close_at or datetime(2026, 1, 5, 11, 0, tzinfo=timezone.utc)
    entry_direction = (
        "BUY" if direction == Trade.Direction.BUY else "SELL"
    )
    exit_direction = "SELL" if entry_direction == "BUY" else "BUY"
    create_execution(
        trade,
        executed_at=closing - timedelta(hours=1),
        deal_direction=entry_direction,
        entry_classification="IN",
        price=Decimal("1.10000"),
        volume=Decimal("0.10"),
    )
    create_execution(
        trade,
        executed_at=closing,
        deal_direction=exit_direction,
        entry_classification="OUT",
        price=Decimal("1.10000"),
        volume=Decimal("0.10"),
        profit=Decimal(profit),
    )
    return trade


class AnalyticsUrlTests(TestCase):
    def test_dashboard_is_the_site_root(self):
        self.assertEqual(reverse("analytics:dashboard"), "/")

    def test_navigation_exposes_dashboard_and_analytics(self):
        response = self.client.get(reverse("analytics:dashboard"))

        self.assertContains(response, 'href="/"')
        self.assertContains(response, reverse("analytics:overview"))


class DashboardTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_without_accounts_it_offers_to_create_one(self):
        self.account.delete()
        response = self.client.get(reverse("analytics:dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No trading accounts yet")
        self.assertContains(response, reverse("accounts:create"))

    def test_without_trades_it_explains_the_empty_journal(self):
        response = self.client.get(reverse("analytics:dashboard"))

        self.assertContains(response, "No trades in this range")
        self.assertContains(response, reverse("trades:trade_executed_create"))

    def test_closed_trade_produces_kpis_and_charts(self):
        closed_trade(self.account, profit="25")

        response = self.client.get(reverse("analytics:dashboard"))
        sections = response.context["sections"]

        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["currency"], "USD")
        self.assertEqual(sections[0]["report"].overall.net_pnl, Decimal("25"))
        self.assertTrue(sections[0]["equity"].has_data)
        self.assertContains(response, "USD performance")
        self.assertContains(response, "Equity curve")
        self.assertContains(response, "+25.00")

    def test_open_and_planned_trades_are_counted_but_not_measured(self):
        closed_trade(self.account, profit="10")
        create_trade(self.account)
        create_execution(create_trade(self.account))

        response = self.client.get(reverse("analytics:dashboard"))
        report = response.context["sections"][0]["report"]

        self.assertEqual(report.sample.total_trades, 3)
        self.assertEqual(report.sample.planned_trades, 1)
        self.assertEqual(report.sample.open_trades, 1)
        self.assertEqual(report.overall.closed_trades, 1)

    def test_planned_only_journal_explains_why_there_is_no_performance(self):
        create_trade(self.account)

        response = self.client.get(reverse("analytics:dashboard"))

        self.assertEqual(response.context["sections"], [])
        self.assertContains(response, "No closed trades in this range yet")

    def test_account_filter_scopes_the_report(self):
        second = create_account("Second Account", account_currency="EUR")
        closed_trade(self.account, profit="10")
        closed_trade(second, profit="20")

        response = self.client.get(
            reverse("analytics:dashboard"), {"account": second.pk}
        )
        sections = response.context["sections"]

        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]["currency"], "EUR")
        self.assertEqual(sections[0]["report"].overall.net_pnl, Decimal("20"))
        self.assertContains(response, "Second Account")

    def test_accounts_with_different_currencies_are_reported_separately(self):
        euro = create_account("Euro Account", account_currency="EUR")
        closed_trade(self.account, profit="10")
        closed_trade(euro, profit="20")

        response = self.client.get(reverse("analytics:dashboard"))
        currencies = [section["currency"] for section in response.context["sections"]]

        self.assertEqual(currencies, ["EUR", "USD"])
        self.assertContains(response, "EUR performance")
        self.assertContains(response, "USD performance")

    def test_date_filter_uses_activity_date(self):
        closed_trade(
            self.account, close_at=datetime(2026, 1, 5, 11, tzinfo=timezone.utc)
        )

        inside = self.client.get(
            reverse("analytics:dashboard"),
            {"start": "2026-01-01", "end": "2026-01-10"},
        )
        outside = self.client.get(
            reverse("analytics:dashboard"),
            {"start": "2026-02-01", "end": "2026-02-10"},
        )

        self.assertEqual(len(inside.context["rows"]), 1)
        self.assertEqual(outside.context["rows"], [])
        self.assertContains(outside, "No trades in this range")

    def test_reversed_date_range_shows_a_validation_error(self):
        closed_trade(self.account)

        response = self.client.get(
            reverse("analytics:dashboard"),
            {"start": "2026-02-01", "end": "2026-01-01"},
        )

        self.assertTrue(response.context["filter_invalid"])
        self.assertEqual(response.context["sections"], [])
        self.assertContains(response, "The start date must be on or before the end date.")

    def test_granularity_reaches_the_period_breakdown(self):
        closed_trade(self.account)

        response = self.client.get(
            reverse("analytics:dashboard"), {"granularity": "day"}
        )
        bars = response.context["sections"][0]["period_bars"]

        self.assertEqual(response.context["granularity"], "day")
        self.assertEqual(bars.bars[0].label, "2026-01-05")

    def test_long_period_histories_say_only_the_recent_bars_are_shown(self):
        for index in range(13):
            closed_trade(
                self.account,
                close_at=datetime(
                    2025 + index // 12, index % 12 + 1, 15, 11, tzinfo=timezone.utc
                ),
            )

        response = self.client.get(reverse("analytics:dashboard"))
        section = response.context["sections"][0]

        self.assertEqual(section["period_total"], 13)
        self.assertEqual(section["bar_count"], 12)
        self.assertContains(response, "12 periods shown (month), most recent")

    def test_recent_activity_links_to_the_trade(self):
        trade = closed_trade(self.account)

        response = self.client.get(reverse("analytics:dashboard"))

        self.assertContains(response, reverse("trades:trade_detail", args=[trade.pk]))
        self.assertEqual(len(response.context["recent_rows"]), 1)

    def test_behaviour_section_counts_plan_adherence_and_mistakes(self):
        trade = closed_trade(self.account, plan_followed=True)
        create_trade(self.account).events.create(
            event_type=TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.PREMATURE_ENTRY,
            occurred_at=datetime(2026, 1, 5, 12, tzinfo=timezone.utc),
        )

        response = self.client.get(reverse("analytics:dashboard"))

        self.assertContains(response, "Process and discipline")
        self.assertContains(response, "Premature entry")
        self.assertEqual(response.context["behaviour"].plan_followed, 1)
        self.assertEqual(
            response.context["behaviour"].mistake_counts,
            {"PREMATURE_ENTRY": 1},
        )
        self.assertContains(response, reverse("trades:trade_detail", args=[trade.pk]))


class AnalyticsOverviewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_empty_journal_has_an_explained_empty_state(self):
        response = self.client.get(reverse("analytics:overview"))

        self.assertContains(response, "Nothing to analyse in this range")
        self.assertContains(response, reverse("analytics:behaviour"))

    def test_open_trades_only_explain_that_metrics_need_closed_trades(self):
        create_trade(self.account)

        response = self.client.get(reverse("analytics:overview"))

        self.assertContains(response, "No closed trades in this range")

    def test_every_breakdown_appears_with_real_groups(self):
        closed_trade(self.account, profit="10", symbol="EURUSD")
        closed_trade(
            self.account,
            profit="-5",
            symbol="GBPUSD",
            direction=Trade.Direction.SELL,
            close_at=datetime(2026, 1, 6, 11, tzinfo=timezone.utc),
        )

        response = self.client.get(reverse("analytics:overview"))
        report = response.context["sections"][0]["report"]

        self.assertEqual(
            [group.label for group in report.by_symbol.groups],
            ["EURUSD", "GBPUSD"],
        )
        self.assertEqual(
            [group.label for group in report.by_direction.groups],
            ["Buy", "Sell"],
        )
        self.assertContains(response, "Symbol")
        self.assertContains(response, "Direction")
        self.assertContains(response, "Timeframe")
        self.assertContains(response, "Account")
        self.assertContains(response, "Performance by period")
        self.assertContains(response, "Equity curve")

    def test_mixed_currencies_never_blend_into_one_total(self):
        euro = create_account("Euro Account", account_currency="EUR")
        closed_trade(self.account, profit="10")
        closed_trade(euro, profit="20")

        response = self.client.get(reverse("analytics:overview"))

        self.assertEqual(len(response.context["sections"]), 2)
        self.assertContains(response, "EUR performance")
        self.assertContains(response, "USD performance")


class BehaviourTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_empty_journal_has_an_explained_empty_state(self):
        response = self.client.get(reverse("analytics:behaviour"))

        self.assertContains(response, "No journal data in this range")

    def test_adherence_and_distributions_are_rendered(self):
        trade = closed_trade(
            self.account,
            plan_followed=True,
            entry_emotion=Trade.EntryEmotion.CALM,
            exit_reason=Trade.ExitReason.TP_HIT,
            confidence=4,
        )
        trade.events.create(
            event_type=TradeEvent.EventType.SL_CHANGE,
            value_unit=TradeEvent.ValueUnit.PRICE,
            previous_value=Decimal("1.09000"),
            new_value=Decimal("1.09500"),
            occurred_at=datetime(2026, 1, 5, 11, 30, tzinfo=timezone.utc),
        )

        response = self.client.get(reverse("analytics:behaviour"))
        behaviour = response.context["behaviour"]

        self.assertEqual(behaviour.plan_adherence.value, Decimal("1"))
        self.assertEqual(behaviour.entry_emotion_counts, {"CALM": 1})
        self.assertEqual(behaviour.exit_reason_counts, {"TP_HIT": 1})
        self.assertEqual(behaviour.confidence_counts, {4: 1})
        self.assertEqual(behaviour.stop_loss_interventions, 1)

        self.assertContains(response, "100.0%")
        self.assertContains(response, "Calm")
        self.assertContains(response, "Take profit hit")
        self.assertContains(response, "Confidence 4")
        self.assertContains(response, "Stop loss change")

    def test_process_is_independent_of_profit(self):
        # A profitable trade with a recorded mistake: the page must show both.
        trade = closed_trade(self.account, profit="50", plan_followed=False)
        trade.events.create(
            event_type=TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.MOVED_STOP,
            occurred_at=datetime(2026, 1, 5, 11, 30, tzinfo=timezone.utc),
        )

        response = self.client.get(reverse("analytics:behaviour"))

        self.assertContains(response, "0.0%")
        self.assertContains(response, "Moved stop loss")
        self.assertEqual(response.context["behaviour"].plan_not_followed, 1)
