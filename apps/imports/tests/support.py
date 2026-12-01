"""Shared helpers for import tests that need a real retained file."""

import hashlib
import shutil
import tempfile
from decimal import Decimal

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from apps.accounts.models import TradingAccount
from apps.imports.models import ImportBatch

MT5_CSV = (
    "Time,Deal,Symbol,Type,Direction,Volume,Price,Order,Commission,Swap,Profit,Balance,Comment\n"
    "2024.01.15 12:30:00,1001,EURUSD,buy,in,0.10,1.10000,500,-0.50,0.00,0.00,10000.00,entry\n"
    "2024.01.15 13:30:00,1002,EURUSD,sell,out,0.10,1.10500,501,-0.50,0.00,50.00,10050.00,exit\n"
)


def make_account(name="Main Account"):
    account = TradingAccount(
        name=name,
        broker="Broker",
        account_identifier="12345678",
        account_currency="USD",
        account_type=TradingAccount.AccountType.DEMO,
        initial_balance=Decimal("10000.00"),
        broker_timezone="Etc/GMT+2",
        broker_utc_offset_minutes=120,
    )
    account.full_clean()
    account.save()
    return account


def make_batch(account, *, csv_text=MT5_CSV, filename="mt5.csv", **overrides):
    raw = csv_text.encode("utf-8")
    values = {
        "account": account,
        "original_filename": filename,
        "stored_file": ContentFile(raw, name=filename),
        "checksum": hashlib.sha256(raw).hexdigest(),
    }
    values.update(overrides)
    batch = ImportBatch(**values)
    batch.full_clean()
    batch.save()
    return batch


class TempMediaMixin:
    """Point MEDIA_ROOT at a throw-away directory for the duration of a test."""

    def setUp(self):
        super().setUp()
        media_root = tempfile.mkdtemp(prefix="trade-ledger-media-")
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        self.settings_override = override_settings(MEDIA_ROOT=media_root)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)


class ImportTestCase(TempMediaMixin, TestCase):
    """A test case with a temporary media root and one trading account."""

    def setUp(self):
        super().setUp()
        self.account = make_account()
