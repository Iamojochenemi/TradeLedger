"""Model tests for trading accounts."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.accounts.models import TradingAccount
from apps.journal.models import Trade, TradeExecution


def make_account(**overrides):
    values = {
        "name": "FTMO Challenge",
        "broker": "FTMO",
        "account_identifier": "15123456",
        "account_currency": "USD",
        "account_type": TradingAccount.AccountType.DEMO,
        "initial_balance": Decimal("100000.00"),
        "broker_timezone": "Etc/GMT+2",
    }
    values.update(overrides)
    account = TradingAccount(**values)
    account.full_clean()
    account.save()
    return account


class TradingAccountValidationTests(TestCase):
    def test_currency_is_normalised_to_uppercase(self):
        account = make_account(account_currency="usd")
        self.assertEqual(account.account_currency, "USD")

    def test_name_is_stripped(self):
        account = make_account(name="  FTMO Challenge  ")
        self.assertEqual(account.name, "FTMO Challenge")

    def test_unknown_currency_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_account(account_currency="USDT")
        self.assertIn("account_currency", caught.exception.message_dict)

    def test_negative_initial_balance_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_account(initial_balance=Decimal("-1.00"))
        self.assertIn("initial_balance", caught.exception.message_dict)

    def test_blank_name_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_account(name="   ")
        self.assertIn("name", caught.exception.message_dict)

    def test_unknown_timezone_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_account(broker_timezone="Mars/Olympus")
        self.assertIn("broker_timezone", caught.exception.message_dict)

    def test_offset_outside_supported_range_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_account(broker_utc_offset_minutes=900)
        self.assertIn("broker_utc_offset_minutes", caught.exception.message_dict)

    def test_fixed_offset_is_accepted(self):
        account = make_account(name="Offset Account", broker_utc_offset_minutes=180)
        self.assertEqual(account.broker_utc_offset_minutes, 180)


class TradingAccountConstraintTests(TestCase):
    def test_names_are_unique_case_insensitively(self):
        make_account(name="Main Account")
        with self.assertRaises(ValidationError) as caught:
            make_account(name="main account")
        self.assertIn("__all__", caught.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            TradingAccount.objects.create(
                name="main account",
                broker="Broker",
                account_identifier="2",
                account_currency="USD",
                account_type=TradingAccount.AccountType.DEMO,
                initial_balance=Decimal("10.00"),
            )

    def test_negative_balance_violates_database_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            TradingAccount.objects.create(
                name="Negative Balance",
                broker="Broker",
                account_identifier="1",
                account_currency="USD",
                account_type=TradingAccount.AccountType.DEMO,
                initial_balance=Decimal("-5.00"),
            )


class TradingAccountIntegrityTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def _execution(self, trade, **overrides):
        values = {
            "account": self.account,
            "trade": trade,
            "external_deal_ticket": "1001",
            "deal_direction": TradeExecution.DealDirection.BUY,
            "entry_classification": TradeExecution.EntryClassification.IN,
            "price": Decimal("1.10000"),
            "volume": Decimal("0.10"),
            "executed_at": "2026-01-05T10:00:00Z",
            "source": TradeExecution.Source.MANUAL,
        }
        values.update(overrides)
        return TradeExecution.objects.create(**values)

    def test_currency_can_change_before_executions_exist(self):
        self.account.account_currency = "EUR"
        self.account.full_clean()
        self.account.save()
        self.assertEqual(self.account.account_currency, "EUR")

    def test_currency_cannot_change_once_executions_exist(self):
        trade = Trade.objects.create(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        self._execution(trade)

        self.account.account_currency = "EUR"
        with self.assertRaises(ValidationError) as caught:
            self.account.full_clean()
        self.assertIn("account_currency", caught.exception.message_dict)

    def test_account_with_executions_cannot_be_deleted(self):
        trade = Trade.objects.create(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        self._execution(trade)

        with self.assertRaises(ProtectedError):
            self.account.delete()

    def test_account_without_financial_records_can_be_deleted(self):
        account = make_account(name="Unused Account")
        account.delete()
        self.assertFalse(TradingAccount.objects.filter(pk=account.pk).exists())
