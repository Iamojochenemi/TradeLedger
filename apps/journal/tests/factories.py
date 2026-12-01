"""Shared model factories for journal tests.

These create rows directly (not through services) so tests can build invalid or
edge-case sequences on purpose.
"""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from apps.accounts.models import TradingAccount
from apps.imports.models import ImportBatch
from apps.journal.models import Trade, TradeExecution


def create_account(name="Main Account", **overrides):
    values = {
        "name": name,
        "broker": "Broker",
        "account_identifier": "12345678",
        "account_currency": "USD",
        "account_type": TradingAccount.AccountType.DEMO,
        "initial_balance": Decimal("10000.00"),
        "broker_timezone": "Etc/GMT+2",
    }
    values.update(overrides)
    account = TradingAccount(**values)
    account.full_clean()
    account.save()
    return account


def create_trade(account=None, **overrides):
    if account is None:
        account = create_account()
    values = {
        "account": account,
        "symbol": "EURUSD",
        "direction": Trade.Direction.BUY,
        "timeframe": Trade.Timeframe.H1,
    }
    values.update(overrides)
    return Trade.objects.create(**values)


def create_batch(account, **overrides):
    values = {
        "account": account,
        "original_filename": "history.csv",
        "stored_file": "imports/history.csv",
        "checksum": "a" * 64,
        "parser_identifier": "mt5_history_deals",
        "parser_version": "1.0.0",
    }
    values.update(overrides)
    return ImportBatch.objects.create(**values)


def create_execution(trade, *, minute=0, **overrides):
    values = {
        "account": trade.account,
        "trade": trade,
        "external_deal_ticket": "",
        "deal_direction": TradeExecution.DealDirection.BUY,
        "entry_classification": TradeExecution.EntryClassification.IN,
        "price": Decimal("1.10000"),
        "volume": Decimal("0.10"),
        "executed_at": datetime(2026, 1, 5, 10, minute, tzinfo=dt_timezone.utc),
        "source": TradeExecution.Source.MANUAL,
    }
    values.update(overrides)
    return TradeExecution.objects.create(**values)
