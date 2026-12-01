"""Tests for the journal listing (search, filters, sorting, paging) and the
trade detail page's financial summary and event timeline."""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.journal.models import Trade, TradeEvent, TradeExecution
from apps.journal.tests.factories import (
    create_account,
    create_execution,
    create_trade,
)

BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT


def journal_date(trade, day):
    """Pin the journal timestamp so date filters are deterministic."""
    Trade.objects.filter(pk=trade.pk).update(
        created_at=datetime(2026, 3, day, 12, 0, tzinfo=dt_timezone.utc)
    )
    trade.refresh_from_db()
    return trade


def close_trade(trade, *, profit="25", close_at=None):
    close_at = close_at or datetime(2026, 1, 5, 11, 0, tzinfo=dt_timezone.utc)
    direction = BUY if trade.direction == Trade.Direction.BUY else SELL
    opposite = SELL if direction == BUY else BUY
    create_execution(
        trade,
        deal_direction=direction,
        entry_classification=IN,
        executed_at=close_at - timedelta(hours=1),
        volume=Decimal("0.10"),
        price=Decimal("1.10000"),
    )
    create_execution(
        trade,
        deal_direction=opposite,
        entry_classification=OUT,
        executed_at=close_at,
        volume=Decimal("0.10"),
        price=Decimal("1.10000"),
        profit=Decimal(profit),
    )
    return trade


def symbols_in(response):
    return [row["trade"].symbol for row in response.context["rows"]]


class ListingTestCase(TestCase):
    def setUp(self):
        self.account = create_account()

    def get(self, **params):
        return self.client.get(reverse("trades:trade_list"), params)


class SearchTests(ListingTestCase):
    def test_search_matches_the_symbol_case_insensitively(self):
        close_trade(create_trade(self.account, symbol="EURUSD"))
        close_trade(create_trade(self.account, symbol="GBPJPY"))

        response = self.get(q="eurusd")

        self.assertEqual(symbols_in(response), ["EURUSD"])

    def test_search_matches_account_and_setup_names(self):
        other = create_account("Prop Firm")
        close_trade(create_trade(other, symbol="XAUUSD"))

        self.assertEqual(symbols_in(self.get(q="prop firm")), ["XAUUSD"])

    def test_search_matches_the_reflection_and_entry_rationale(self):
        trade = close_trade(create_trade(self.account, symbol="USDCAD"))
        Trade.objects.filter(pk=trade.pk).update(
            reflection="Entered late after the news spike."
        )

        response = self.get(q="news spike")

        self.assertEqual(symbols_in(response), ["USDCAD"])

    def test_search_matches_an_imported_deal_ticket(self):
        trade = close_trade(create_trade(self.account, symbol="AUDUSD"))
        TradeExecution.objects.filter(trade=trade, entry_classification="OUT").update(
            external_deal_ticket="99887766"
        )

        self.assertEqual(symbols_in(self.get(q="99887766")), ["AUDUSD"])

    def test_unmatched_search_shows_the_no_match_state(self):
        close_trade(create_trade(self.account))

        response = self.get(q="nothing-like-this")

        self.assertEqual(response.context["rows"], [])
        self.assertContains(response, "No trades match these filters")
        self.assertNotContains(response, "No trades yet")


class FilterTests(ListingTestCase):
    def test_account_filter(self):
        other = create_account("Second Account")
        close_trade(create_trade(self.account, symbol="EURUSD"))
        close_trade(create_trade(other, symbol="GBPUSD"))

        response = self.get(account=other.pk)

        self.assertEqual(symbols_in(response), ["GBPUSD"])

    def test_direction_filter(self):
        close_trade(create_trade(self.account, symbol="EURUSD"))
        close_trade(
            create_trade(self.account, symbol="GBPUSD", direction=Trade.Direction.SELL)
        )

        self.assertEqual(symbols_in(self.get(direction="SELL")), ["GBPUSD"])

    def test_state_filter_uses_the_derived_lifecycle(self):
        planned = create_trade(self.account, symbol="PLANNED1")
        close_trade(create_trade(self.account, symbol="CLOSED1"))

        self.assertEqual(symbols_in(self.get(state="PLANNED")), ["PLANNED1"])
        self.assertEqual(symbols_in(self.get(state="CLOSED")), ["CLOSED1"])
        listed = [row["trade"].pk for row in self.get().context["rows"]]
        self.assertIn(planned.pk, listed)

    def test_date_range_is_inclusive_and_bounded(self):
        first = journal_date(create_trade(self.account, symbol="DAY1"), 1)
        second = journal_date(create_trade(self.account, symbol="DAY2"), 10)
        journal_date(create_trade(self.account, symbol="DAY3"), 20)

        response = self.get(start="2026-03-01", end="2026-03-10")

        self.assertEqual(
            sorted(symbols_in(response)), [first.symbol, second.symbol]
        )

    def test_reversed_date_range_is_reported_and_lists_nothing(self):
        close_trade(create_trade(self.account))

        response = self.get(start="2026-03-10", end="2026-03-01")

        self.assertTrue(response.context["filters_invalid"])
        self.assertEqual(response.context["rows"], [])
        self.assertContains(response, "The start date must be on or before the end date.")
        self.assertNotContains(response, "No trades yet")

    def test_filters_combine(self):
        euro = create_account("Euro Account", account_currency="EUR")
        close_trade(create_trade(self.account, symbol="EURUSD"))
        close_trade(create_trade(euro, symbol="EURJPY"))
        journal_date(create_trade(euro, symbol="EURGBP"), 2)

        response = self.get(account=euro.pk, state="CLOSED", q="eur")

        self.assertEqual(symbols_in(response), ["EURJPY"])


class SortTests(ListingTestCase):
    def setUp(self):
        super().setUp()
        self.b = close_trade(create_trade(self.account, symbol="GBPUSD"))
        self.a = close_trade(create_trade(self.account, symbol="AUDUSD"))
        self.c = close_trade(create_trade(self.account, symbol="USDJPY"))

    def test_default_sort_is_newest_journal_entry_first(self):
        self.assertEqual(symbols_in(self.get()), ["USDJPY", "AUDUSD", "GBPUSD"])

    def test_symbol_and_reverse_symbol_sorting(self):
        self.assertEqual(symbols_in(self.get(sort="symbol")), ["AUDUSD", "GBPUSD", "USDJPY"])
        self.assertEqual(
            symbols_in(self.get(sort="-symbol")), ["USDJPY", "GBPUSD", "AUDUSD"]
        )

    def test_account_name_sorting_groups_by_account(self):
        other = create_account("Another Account")
        close_trade(create_trade(other, symbol="EURUSD"))

        rows = self.get(sort="account__name").context["rows"]

        self.assertEqual(rows[0]["trade"].account.name, "Another Account")

    def test_unknown_sort_value_is_rejected(self):
        response = self.get(sort="net_pnl")

        self.assertTrue(response.context["filters_invalid"])
        self.assertContains(response, "Select a valid choice")

    def test_sort_header_links_keep_the_active_search(self):
        response = self.get(q="usd", sort="symbol")

        self.assertContains(response, "?q=usd&amp;sort=-symbol")
        self.assertContains(response, "?q=usd&amp;sort=account__name")


class PaginationTests(ListingTestCase):
    def setUp(self):
        super().setUp()
        for index in range(30):
            journal_date(create_trade(self.account, symbol=f"SYM{index:02d}"), (index % 28) + 1)

    def test_first_page_holds_one_page_of_trades(self):
        response = self.get()

        self.assertEqual(len(response.context["rows"]), 25)
        self.assertEqual(response.context["paginator"].num_pages, 2)
        self.assertContains(response, "30 trades")
        self.assertContains(response, "Page 1 of 2")

    def test_second_page_holds_the_remainder(self):
        response = self.get(page=2)

        self.assertEqual(len(response.context["rows"]), 5)
        self.assertContains(response, "Page 2 of 2")

    def test_out_of_range_page_falls_back_to_the_last_page(self):
        response = self.get(page=99)

        self.assertEqual(response.context["page_obj"].number, 2)

    def test_pagination_links_keep_the_filters(self):
        response = self.get(q="sym", page=1)

        self.assertContains(response, "?q=sym&amp;page=2")


class DetailTests(ListingTestCase):
    def test_financial_summary_shows_net_pnl_and_r(self):
        trade = create_trade(
            self.account,
            planned_entry=Decimal("1.10000"),
            planned_stop_loss=Decimal("1.09500"),
            planned_risk_amount=Decimal("100.00"),
        )
        close_trade(trade, profit="50")
        TradeExecution.objects.filter(trade=trade, entry_classification="OUT").update(
            commission=Decimal("-2.00")
        )

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))

        financials = response.context["financials"]
        self.assertEqual(financials.net_pnl, Decimal("48.00"))
        self.assertContains(response, "+48.00")
        self.assertContains(response, "0.48R")
        self.assertContains(response, "Financials")

    def test_unclosed_trade_explains_why_outcome_is_absent(self):
        trade = create_trade(self.account)
        create_execution(trade, volume=Decimal("0.10"))

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))

        self.assertIsNone(response.context["financials"].outcome)
        self.assertContains(
            response,
            "outcome, R multiple and duration are only",
        )

    def test_invalid_sequence_reports_the_reason_instead_of_totals(self):
        trade = create_trade(self.account)
        create_execution(trade, deal_direction=SELL, entry_classification=OUT)

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))

        self.assertFalse(response.context["financials"].is_valid)
        self.assertContains(response, "totals are not shown")

    def test_event_timeline_is_chronological(self):
        trade = create_trade(self.account)
        for hour, event_type in (
            (12, TradeEvent.EventType.NOTE),
            (10, TradeEvent.EventType.INTERVENTION),
        ):
            trade.events.create(
                event_type=event_type,
                occurred_at=datetime(2026, 1, 5, hour, tzinfo=dt_timezone.utc),
            )

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))
        events = response.context["events"]

        self.assertEqual(
            [event.event_type for event in events],
            [TradeEvent.EventType.INTERVENTION, TradeEvent.EventType.NOTE],
        )
        self.assertContains(response, "timeline-item")
