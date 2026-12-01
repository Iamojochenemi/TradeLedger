"""View tests for the manual journal: planning, filling, correcting, reviewing."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.journal.models import Trade, TradeExecution
from apps.journal.tests.factories import create_account, create_batch, create_execution, create_trade

from .test_trade_forms import executed_payload, plan_payload

BUY = TradeExecution.DealDirection.BUY
SELL = TradeExecution.DealDirection.SELL
IN = TradeExecution.EntryClassification.IN
OUT = TradeExecution.EntryClassification.OUT


def execution_payload(**overrides):
    data = {
        "entry_classification": "OUT",
        "deal_direction": "SELL",
        "price": "1.10500",
        "volume": "0.05",
        "executed_at": "2026-03-02T11:00",
        "commission": "",
        "swap": "",
        "fee": "",
        "external_deal_ticket": "",
    }
    data.update(overrides)
    return data


class TradeListViewTests(TestCase):
    def test_empty_journal_shows_an_empty_state(self):
        response = self.client.get(reverse("trades:trade_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No trades yet")

    def test_trades_are_listed_with_their_derived_state(self):
        account = create_account()
        trade = create_trade(account=account)
        create_execution(
            trade,
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc),
        )
        create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
        )

        response = self.client.get(reverse("trades:trade_list"))
        self.assertContains(response, "EURUSD")
        self.assertContains(response, "Closed")

    def test_journal_is_in_the_navigation(self):
        response = self.client.get(reverse("trades:trade_list"))
        self.assertContains(response, reverse("trades:trade_list"))


class PlannedTradeViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_form_is_available(self):
        response = self.client.get(reverse("trades:trade_plan_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Plan a trade")

    def test_valid_post_creates_a_planned_trade(self):
        response = self.client.post(
            reverse("trades:trade_plan_create"), plan_payload(self.account)
        )
        trade = Trade.objects.get()
        self.assertRedirects(response, reverse("trades:trade_detail", args=[trade.pk]))
        self.assertEqual(trade.status, Trade.Status.PLANNED)
        self.assertEqual(trade.source, Trade.Source.MANUAL)
        self.assertEqual(trade.executions.count(), 0)

    def test_invalid_post_rerenders_and_writes_nothing(self):
        response = self.client.post(
            reverse("trades:trade_plan_create"), plan_payload(self.account, symbol="")
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enter the traded symbol.")
        self.assertEqual(Trade.objects.count(), 0)


class ExecutedTradeViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_form_includes_the_first_execution(self):
        response = self.client.get(reverse("trades:trade_executed_create"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First execution")

    def test_valid_post_creates_trade_and_entry_atomically(self):
        response = self.client.post(
            reverse("trades:trade_executed_create"),
            executed_payload(self.account, planned_volume=""),
        )
        trade = Trade.objects.get()
        self.assertRedirects(response, reverse("trades:trade_detail", args=[trade.pk]))

        execution = trade.executions.get()
        self.assertEqual(execution.entry_classification, IN)
        self.assertEqual(execution.deal_direction, BUY)
        self.assertEqual(execution.volume, Decimal("0.20"))
        # A missing plan is not invented from the fill.
        self.assertIsNone(trade.planned_volume)

    def test_planned_volume_is_kept_when_supplied(self):
        response = self.client.post(
            reverse("trades:trade_executed_create"), executed_payload(self.account)
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Trade.objects.get().planned_volume, Decimal("0.20"))

    def test_invalid_execution_writes_no_trade(self):
        response = self.client.post(
            reverse("trades:trade_executed_create"),
            executed_payload(self.account, price="0"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Trade.objects.count(), 0)
        self.assertEqual(TradeExecution.objects.count(), 0)


class TradeDetailViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_detail_shows_plan_state_and_executions(self):
        trade = create_trade(account=self.account, planned_entry=Decimal("1.10000"))
        create_execution(trade, volume=Decimal("0.10"))

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))
        self.assertContains(response, "EURUSD")
        self.assertContains(response, "1.10000")
        self.assertContains(response, "Open")
        self.assertContains(response, "0.1000")
        self.assertContains(response, "Add execution")

    def test_invalid_sequence_is_reported_not_hidden(self):
        trade = create_trade(account=self.account)
        create_execution(trade, deal_direction=SELL, entry_classification=OUT)

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))
        self.assertContains(response, "cannot be reconciled")
        self.assertContains(response, "no open position")

    def test_imported_executions_are_append_only(self):
        trade = create_trade(account=self.account, source=Trade.Source.IMPORTED)
        batch = create_batch(self.account)
        create_execution(
            trade, source=TradeExecution.Source.IMPORTED, import_batch=batch
        )

        response = self.client.get(reverse("trades:trade_detail", args=[trade.pk]))
        self.assertContains(response, "Append-only")
        self.assertNotContains(
            response, reverse("trades:execution_delete", args=[trade.pk, 1])
        )

    def test_unknown_trade_is_404(self):
        response = self.client.get(reverse("trades:trade_detail", args=[9999]))
        self.assertEqual(response.status_code, 404)


class TradeEditViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_form_is_prefilled(self):
        trade = create_trade(account=self.account)
        response = self.client.get(reverse("trades:trade_update", args=[trade.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="EURUSD"')

    def test_valid_post_updates_the_plan(self):
        trade = create_trade(account=self.account)
        response = self.client.post(
            reverse("trades:trade_update", args=[trade.pk]),
            plan_payload(self.account, symbol="GBPUSD", planned_entry="1.30000"),
        )
        self.assertRedirects(response, reverse("trades:trade_detail", args=[trade.pk]))
        trade.refresh_from_db()
        self.assertEqual(trade.symbol, "GBPUSD")
        self.assertEqual(trade.planned_entry, Decimal("1.30000"))

    def test_account_is_locked_once_executions_exist(self):
        trade = create_trade(account=self.account)
        create_execution(trade)
        other = create_account(name="Other")

        response = self.client.get(reverse("trades:trade_update", args=[trade.pk]))
        self.assertTrue(response.context["form"].has_executions)
        self.assertContains(response, "account is locked")

        response = self.client.post(
            reverse("trades:trade_update", args=[trade.pk]),
            plan_payload(other, symbol="GBPUSD"),
        )
        self.assertRedirects(response, reverse("trades:trade_detail", args=[trade.pk]))
        trade.refresh_from_db()
        self.assertEqual(trade.account_id, self.account.pk)
        self.assertEqual(trade.symbol, "GBPUSD")


class TradeReviewViewTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account)

    def test_review_is_saved_and_shown(self):
        response = self.client.post(
            reverse("trades:trade_review", args=[self.trade.pk]),
            {
                "exit_reason": "TP_HIT",
                "plan_followed": "true",
                "reflection": "Waited for the retest.",
                "lessons_learned": "Size up only on A+ setups.",
            },
            follow=True,
        )
        self.assertContains(response, "Post-trade review saved.")
        self.trade.refresh_from_db()
        self.assertEqual(self.trade.exit_reason, "TP_HIT")
        self.assertContains(response, "Waited for the retest.")

    def test_review_page_does_not_change_the_lifecycle(self):
        create_execution(self.trade)
        response = self.client.get(reverse("trades:trade_review", args=[self.trade.pk]))
        self.assertContains(response, "Open")


class TradeCancelViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_confirmation_page_is_shown(self):
        trade = create_trade(account=self.account)
        response = self.client.get(reverse("trades:trade_cancel", args=[trade.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Cancel this trade?")

    def test_post_cancels_a_planned_trade(self):
        trade = create_trade(account=self.account)
        response = self.client.post(
            reverse("trades:trade_cancel", args=[trade.pk]), follow=True
        )
        self.assertContains(response, "Trade cancelled.")
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.Status.CANCELLED)

    def test_cancel_page_is_refused_for_a_trade_with_executions(self):
        trade = create_trade(account=self.account)
        create_execution(trade)

        response = self.client.get(
            reverse("trades:trade_cancel", args=[trade.pk]), follow=True
        )
        self.assertContains(response, "cannot be cancelled")
        self.assertEqual(trade.status, Trade.Status.PLANNED)

    def test_cancel_page_for_an_already_cancelled_trade(self):
        trade = create_trade(account=self.account, status=Trade.Status.CANCELLED)
        response = self.client.get(
            reverse("trades:trade_cancel", args=[trade.pk]), follow=True
        )
        self.assertContains(response, "already cancelled")

    def test_trade_with_executions_cannot_be_cancelled(self):
        trade = create_trade(account=self.account)
        create_execution(trade)

        response = self.client.post(
            reverse("trades:trade_cancel", args=[trade.pk]), follow=True
        )
        self.assertContains(response, "cannot be cancelled")
        trade.refresh_from_db()
        self.assertEqual(trade.status, Trade.Status.PLANNED)


class ExecutionCreateViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_flat_trade_defaults_to_an_entry(self):
        trade = create_trade(account=self.account)
        response = self.client.get(reverse("trades:execution_create", args=[trade.pk]))
        form = response.context["form"]
        self.assertEqual(form["entry_classification"].value(), IN)
        self.assertEqual(form["deal_direction"].value(), BUY)

    def test_open_position_defaults_to_an_exit(self):
        trade = create_trade(account=self.account)
        create_execution(trade, volume=Decimal("0.10"))

        response = self.client.get(reverse("trades:execution_create", args=[trade.pk]))
        form = response.context["form"]
        self.assertEqual(form["entry_classification"].value(), OUT)
        self.assertEqual(form["deal_direction"].value(), SELL)

    def test_partial_exit_is_recorded(self):
        trade = create_trade(account=self.account)
        create_execution(trade, volume=Decimal("0.20"))

        response = self.client.post(
            reverse("trades:execution_create", args=[trade.pk]),
            execution_payload(volume="0.05"),
            follow=True,
        )
        self.assertContains(response, "Execution recorded.")
        self.assertContains(response, "Partially Exited")
        self.assertEqual(trade.executions.count(), 2)

    def test_invalid_sequence_is_rejected(self):
        trade = create_trade(account=self.account)
        response = self.client.post(
            reverse("trades:execution_create", args=[trade.pk]),
            execution_payload(),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "no open position")
        self.assertEqual(trade.executions.count(), 0)

    def test_cancelled_trade_cannot_receive_executions(self):
        trade = create_trade(account=self.account, status=Trade.Status.CANCELLED)
        response = self.client.get(
            reverse("trades:execution_create", args=[trade.pk]), follow=True
        )
        self.assertContains(response, "cannot receive executions")
        self.assertEqual(trade.executions.count(), 0)

    def test_reversed_position_defaults_to_closing_the_open_side(self):
        trade = create_trade(account=self.account)
        create_execution(trade, volume=Decimal("0.10"))
        create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=TradeExecution.EntryClassification.INOUT,
            volume=Decimal("0.20"),
        )

        response = self.client.get(
            reverse("trades:execution_create", args=[trade.pk])
        )
        form = response.context["form"]
        self.assertEqual(form["entry_classification"].value(), OUT)
        self.assertEqual(form["deal_direction"].value(), BUY)

    def test_counter_direction_entry_is_rejected(self):
        trade = create_trade(account=self.account)
        create_execution(trade, volume=Decimal("0.10"), deal_direction=BUY)

        response = self.client.post(
            reverse("trades:execution_create", args=[trade.pk]),
            execution_payload(
                entry_classification="IN", deal_direction="SELL", volume="0.10"
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "opposes the open position")
        self.assertEqual(trade.executions.count(), 1)


class ExecutionEditViewTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account)
        self.execution = create_execution(
            self.trade,
            volume=Decimal("0.20"),
            executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc),
        )

    def test_form_is_prefilled(self):
        response = self.client.get(
            reverse(
                "trades:execution_update", args=[self.trade.pk, self.execution.pk]
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Edit execution")

    def test_manual_execution_can_be_corrected(self):
        response = self.client.post(
            reverse(
                "trades:execution_update", args=[self.trade.pk, self.execution.pk]
            ),
            execution_payload(
                entry_classification="IN",
                deal_direction="BUY",
                volume="0.15",
                price="1.10100",
            ),
            follow=True,
        )
        self.assertContains(response, "Execution saved.")
        self.execution.refresh_from_db()
        self.assertEqual(self.execution.volume, Decimal("0.15"))
        self.assertEqual(self.execution.price, Decimal("1.10100"))

    def test_imported_execution_is_not_editable(self):
        batch = create_batch(self.account)
        imported_trade = create_trade(
            account=self.account, source=Trade.Source.IMPORTED
        )
        imported = create_execution(
            imported_trade, source=TradeExecution.Source.IMPORTED, import_batch=batch
        )

        response = self.client.get(
            reverse("trades:execution_update", args=[imported_trade.pk, imported.pk]),
            follow=True,
        )
        self.assertContains(response, "Imported executions cannot be changed here")
        self.assertEqual(imported.volume, Decimal("0.10"))


class ExecutionDeleteViewTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_confirmation_page_is_shown(self):
        trade = create_trade(account=self.account)
        execution = create_execution(trade)
        response = self.client.get(
            reverse("trades:execution_delete", args=[trade.pk, execution.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Delete this execution?")

    def test_manual_execution_is_deleted(self):
        trade = create_trade(account=self.account)
        execution = create_execution(trade)
        pk = execution.pk

        response = self.client.post(
            reverse("trades:execution_delete", args=[trade.pk, pk]), follow=True
        )
        self.assertContains(response, "Execution deleted.")
        self.assertFalse(TradeExecution.objects.filter(pk=pk).exists())

    def test_imported_execution_cannot_be_deleted(self):
        batch = create_batch(self.account)
        trade = create_trade(account=self.account, source=Trade.Source.IMPORTED)
        imported = create_execution(
            trade, source=TradeExecution.Source.IMPORTED, import_batch=batch
        )

        response = self.client.post(
            reverse("trades:execution_delete", args=[trade.pk, imported.pk]),
            follow=True,
        )
        self.assertContains(response, "Imported executions cannot be changed here")
        self.assertTrue(TradeExecution.objects.filter(pk=imported.pk).exists())

    def test_deletion_that_breaks_the_sequence_is_refused(self):
        trade = create_trade(account=self.account)
        entry = create_execution(
            trade,
            volume=Decimal("0.20"),
            executed_at=datetime(2026, 3, 2, 9, 0, tzinfo=dt_timezone.utc),
        )
        out = create_execution(
            trade,
            deal_direction=SELL,
            entry_classification=OUT,
            volume=Decimal("0.20"),
            executed_at=datetime(2026, 3, 2, 11, 0, tzinfo=dt_timezone.utc),
        )
        entry_pk = entry.pk

        response = self.client.post(
            reverse("trades:execution_delete", args=[trade.pk, entry_pk]), follow=True
        )
        self.assertContains(response, "cannot be deleted")
        self.assertTrue(TradeExecution.objects.filter(pk=entry_pk).exists())
        self.assertTrue(TradeExecution.objects.filter(pk=out.pk).exists())
