"""Form tests for trading accounts: validation and the currency lock."""

from decimal import Decimal

from django.test import TestCase

from apps.accounts.forms import TradingAccountForm
from apps.accounts.models import TradingAccount
from apps.journal.tests.factories import create_execution, create_trade


def account_payload(**overrides):
    data = {
        "name": "Main Account",
        "broker": "IC Markets",
        "account_identifier": "12345678",
        "account_currency": "USD",
        "account_type": TradingAccount.AccountType.DEMO,
        "initial_balance": "10000.00",
        "broker_timezone": "Etc/GMT+2",
        "broker_utc_offset_minutes": "",
        "is_active": "on",
    }
    data.update(overrides)
    return data


class TradingAccountFormTests(TestCase):
    def test_valid_form_creates_an_account(self):
        form = TradingAccountForm(data=account_payload())
        self.assertTrue(form.is_valid(), form.errors)
        account = form.save()
        self.assertEqual(account.name, "Main Account")
        self.assertEqual(account.account_currency, "USD")
        self.assertTrue(account.is_active)

    def test_blank_name_is_rejected(self):
        form = TradingAccountForm(data=account_payload(name="   "))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_duplicate_name_is_rejected_case_insensitively(self):
        TradingAccount.objects.create(
            name="Main Account",
            broker="Broker",
            account_identifier="1",
            account_currency="USD",
            initial_balance=Decimal("1000"),
        )
        form = TradingAccountForm(data=account_payload(name="main account"))
        self.assertFalse(form.is_valid())
        self.assertIn("already exists", form.errors["name"][0])

    def test_editing_an_account_allows_its_own_name(self):
        account = TradingAccount.objects.create(
            name="Main Account",
            broker="Broker",
            account_identifier="1",
            account_currency="USD",
            initial_balance=Decimal("1000"),
        )
        form = TradingAccountForm(data=account_payload(), instance=account)
        self.assertTrue(form.is_valid(), form.errors)

    def test_unknown_currency_is_rejected(self):
        form = TradingAccountForm(data=account_payload(account_currency="USDT"))
        self.assertFalse(form.is_valid())
        self.assertIn("account_currency", form.errors)

    def test_negative_initial_balance_is_rejected(self):
        form = TradingAccountForm(data=account_payload(initial_balance="-10.00"))
        self.assertFalse(form.is_valid())
        self.assertIn("initial_balance", form.errors)

    def test_unknown_time_zone_is_rejected(self):
        form = TradingAccountForm(data=account_payload(broker_timezone="Mars/Olympus"))
        self.assertFalse(form.is_valid())
        self.assertIn("broker_timezone", form.errors)

    def test_out_of_range_broker_offset_is_rejected(self):
        form = TradingAccountForm(data=account_payload(broker_utc_offset_minutes="900"))
        self.assertFalse(form.is_valid())
        self.assertIn("broker_utc_offset_minutes", form.errors)

    def test_fixed_offset_accepts_a_whole_hour(self):
        form = TradingAccountForm(data=account_payload(broker_utc_offset_minutes="120"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().broker_utc_offset_minutes, 120)

    def test_currency_is_editable_without_executions(self):
        account = TradingAccount.objects.create(
            name="Main Account",
            broker="Broker",
            account_identifier="1",
            account_currency="USD",
            initial_balance=Decimal("1000"),
        )
        form = TradingAccountForm(data=account_payload(account_currency="EUR"), instance=account)
        self.assertFalse(form.currency_locked)
        self.assertFalse(form.fields["account_currency"].disabled)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().account_currency, "EUR")

    def test_currency_is_locked_once_executions_exist(self):
        account = TradingAccount.objects.create(
            name="Main Account",
            broker="Broker",
            account_identifier="1",
            account_currency="USD",
            initial_balance=Decimal("1000"),
        )
        trade = create_trade(account=account)
        create_execution(trade)

        form = TradingAccountForm(instance=account)
        self.assertTrue(form.currency_locked)
        self.assertTrue(form.fields["account_currency"].disabled)
        self.assertIn("Locked", form.fields["account_currency"].help_text)

    def test_posted_currency_change_is_ignored_when_locked(self):
        account = TradingAccount.objects.create(
            name="Main Account",
            broker="Broker",
            account_identifier="1",
            account_currency="USD",
            initial_balance=Decimal("1000"),
        )
        trade = create_trade(account=account)
        create_execution(trade)

        form = TradingAccountForm(data=account_payload(account_currency="EUR"), instance=account)
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        self.assertEqual(saved.account_currency, "USD")

    def test_currency_choices_are_iso_codes(self):
        form = TradingAccountForm()
        codes = [code for code, _label in form.fields["account_currency"].choices]
        self.assertIn("USD", codes)
        self.assertIn("EUR", codes)
        self.assertNotIn("USDT", codes)
