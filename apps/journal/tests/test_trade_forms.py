"""Form tests for planned, executed, corrected and reviewed trades."""

from decimal import Decimal

from django.test import TestCase

from apps.journal.forms import (
    ExecutedTradeForm,
    ManualExecutionForm,
    TradePlanForm,
    TradeReviewForm,
    split_trade_fields,
)
from apps.journal.models import TradingSetup
from apps.journal.tests.factories import create_account, create_execution, create_trade


def plan_payload(account, **overrides):
    data = {
        "account": account.pk,
        "setup": "",
        "symbol": "EURUSD",
        "direction": "BUY",
        "timeframe": "H1",
        "planned_entry": "1.10000",
        "planned_stop_loss": "1.09500",
        "planned_take_profit": "1.11000",
        "planned_risk_percentage": "1.000",
        "planned_risk_amount": "100.00",
        "planned_volume": "0.20",
        "market_direction": "",
        "liquidity_context": "",
        "market_structure": "",
        "entry_reason": "",
        "entry_emotion": "",
        "confidence": "",
    }
    data.update(overrides)
    return data


def executed_payload(account, **overrides):
    data = plan_payload(account)
    data.update(
        {
            "price": "1.10000",
            "volume": "0.20",
            "executed_at": "2026-03-02T09:30",
            "commission": "0",
            "swap": "",
            "fee": "",
            "external_deal_ticket": "",
        }
    )
    data.update(overrides)
    return data


class TradePlanFormTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.inactive_account = create_account(name="Dormant", is_active=False)
        self.setup = TradingSetup.objects.create(name="Breakout")
        self.inactive_setup = TradingSetup.objects.create(name="Retired", is_active=False)

    def test_valid_plan(self):
        form = TradePlanForm(data=plan_payload(self.account))
        self.assertTrue(form.is_valid(), form.errors)

    def test_only_active_accounts_are_offered(self):
        form = TradePlanForm()
        self.assertIn(self.account, form.fields["account"].queryset)
        self.assertNotIn(self.inactive_account, form.fields["account"].queryset)

    def test_only_active_setups_are_offered_for_new_trades(self):
        form = TradePlanForm()
        self.assertIn(self.setup, form.fields["setup"].queryset)
        self.assertNotIn(self.inactive_setup, form.fields["setup"].queryset)

    def test_an_existing_trade_keeps_its_inactive_account_and_setup(self):
        trade = create_trade(account=self.inactive_account, setup=self.inactive_setup)
        form = TradePlanForm(instance=trade)
        self.assertIn(self.inactive_account, form.fields["account"].queryset)
        self.assertIn(self.inactive_setup, form.fields["setup"].queryset)

    def test_account_is_locked_once_executions_exist(self):
        trade = create_trade(account=self.account)
        create_execution(trade)
        form = TradePlanForm(instance=trade)
        self.assertTrue(form.has_executions)
        self.assertTrue(form.fields["account"].disabled)
        self.assertIn("Locked", form.fields["account"].help_text)

    def test_account_is_editable_before_executions(self):
        trade = create_trade(account=self.account)
        form = TradePlanForm(instance=trade)
        self.assertFalse(form.has_executions)
        self.assertFalse(form.fields["account"].disabled)

    def test_blank_symbol_is_rejected(self):
        form = TradePlanForm(data=plan_payload(self.account, symbol="   "))
        self.assertFalse(form.is_valid())
        self.assertIn("symbol", form.errors)

    def test_no_active_accounts_is_reported(self):
        self.account.is_active = False
        self.account.save()
        form = TradePlanForm(data=plan_payload(self.account))
        self.assertFalse(form.is_valid())
        self.assertIn("account", form.errors)


class ExecutedTradeFormTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_valid_executed_trade(self):
        form = ExecutedTradeForm(data=executed_payload(self.account))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["volume"], Decimal("0.20"))

    def test_price_and_volume_are_required(self):
        form = ExecutedTradeForm(data=executed_payload(self.account, price="", volume=""))
        self.assertFalse(form.is_valid())
        self.assertIn("price", form.errors)
        self.assertIn("volume", form.errors)

    def test_blank_fees_become_zero(self):
        form = ExecutedTradeForm(data=executed_payload(self.account, swap="", fee=""))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["commission"], Decimal("0"))
        self.assertEqual(form.cleaned_data["swap"], Decimal("0"))
        self.assertEqual(form.cleaned_data["fee"], Decimal("0"))

    def test_execution_time_defaults_for_a_new_form(self):
        form = ExecutedTradeForm()
        self.assertIsNotNone(form.fields["executed_at"].initial)

    def test_execution_fields_are_separated_from_trade_fields(self):
        form = ExecutedTradeForm(data=executed_payload(self.account))
        self.assertTrue(form.is_valid(), form.errors)
        trade_fields, execution_fields = split_trade_fields(
            form.cleaned_data, ExecutedTradeForm.EXECUTION_FIELD_NAMES
        )
        self.assertEqual(trade_fields["symbol"], "EURUSD")
        self.assertNotIn("price", trade_fields)
        self.assertEqual(execution_fields["price"], Decimal("1.10000"))
        self.assertEqual(
            set(execution_fields), set(ExecutedTradeForm.EXECUTION_FIELD_NAMES)
        )


class ManualExecutionFormTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = create_trade(account=self.account)

    def test_valid_execution(self):
        form = ManualExecutionForm(
            data={
                "entry_classification": "IN",
                "deal_direction": "BUY",
                "price": "1.10000",
                "volume": "0.10",
                "executed_at": "2026-03-02T09:30",
                "commission": "",
                "swap": "",
                "fee": "",
                "external_deal_ticket": "",
            }
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["commission"], Decimal("0"))

    def test_zero_price_is_rejected(self):
        form = ManualExecutionForm(
            data={
                "entry_classification": "IN",
                "deal_direction": "BUY",
                "price": "0",
                "volume": "0.10",
                "executed_at": "2026-03-02T09:30",
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("price", form.errors)


class TradeReviewFormTests(TestCase):
    def test_review_only_contains_review_fields(self):
        form = TradeReviewForm()
        self.assertEqual(
            set(form.fields),
            {"exit_reason", "plan_followed", "reflection", "lessons_learned"},
        )

    def test_valid_review(self):
        account = create_account()
        trade = create_trade(account=account)
        form = TradeReviewForm(
            data={
                "exit_reason": "TP_HIT",
                "plan_followed": "true",
                "reflection": "Followed the plan.",
                "lessons_learned": "",
            },
            instance=trade,
        )
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        self.assertEqual(saved.exit_reason, "TP_HIT")
        self.assertTrue(saved.plan_followed)
        self.assertEqual(saved.created_at, trade.created_at)
