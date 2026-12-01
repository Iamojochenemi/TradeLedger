"""Smoke test: render every main page with realistic seeded data."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase

from apps.journal.models import TradeEvent, TradingSetup
from apps.journal.tests.factories import (
    create_account,
    create_batch,
    create_execution,
    create_trade,
)


class RouteSmokeTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.setup = TradingSetup.objects.create(name="Breakout")

        self.trade = create_trade(self.account, setup=self.setup, symbol="EURUSD")
        create_execution(
            self.trade,
            executed_at=datetime(2026, 1, 5, 9, tzinfo=dt_timezone.utc),
            volume=Decimal("0.20"),
        )
        create_execution(
            self.trade,
            deal_direction="SELL",
            entry_classification="OUT",
            executed_at=datetime(2026, 1, 5, 13, tzinfo=dt_timezone.utc),
            volume=Decimal("0.20"),
            profit=Decimal("40"),
        )
        self.trade.events.create(
            event_type=TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.EARLY_EXIT,
            occurred_at=datetime(2026, 1, 5, 12, tzinfo=dt_timezone.utc),
            note="Left before the target.",
        )
        self.planned = create_trade(self.account, symbol="GBPUSD")
        self.batch = create_batch(self.account)

    def test_every_page_renders(self):
        urls = [
            "/",
            "/trades/",
            "/trades/?q=EUR&state=CLOSED&sort=symbol",
            "/trades/?start=2026-01-01&end=2026-01-31",
            f"/trades/{self.trade.pk}/",
            f"/trades/{self.planned.pk}/",
            f"/trades/{self.trade.pk}/edit/",
            f"/trades/{self.planned.pk}/review/",
            f"/trades/{self.planned.pk}/cancel/",
            "/trades/new/planned/",
            "/trades/new/executed/",
            f"/trades/{self.trade.pk}/executions/add/",
            f"/trades/{self.planned.pk}/events/add/",
            f"/trades/{self.planned.pk}/attachments/add/",
            "/accounts/",
            "/accounts/new/",
            f"/accounts/{self.account.pk}/edit/",
            "/setups/",
            "/setups/new/",
            f"/setups/{self.setup.pk}/edit/",
            "/imports/",
            "/imports/upload/",
            f"/imports/{self.batch.pk}/",
            "/analytics/",
            "/analytics/?start=2026-01-01&end=2026-01-31&granularity=week",
            "/analytics/behaviour/",
            "/analytics/?start=2026-02-01&end=2026-01-01",
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_admin_redirects_to_its_login(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
