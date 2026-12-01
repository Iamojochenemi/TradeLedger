"""Model tests for import batches."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.accounts.models import TradingAccount
from apps.imports.models import ImportBatch, import_file_upload_path
from apps.journal.models import Trade, TradeExecution


def make_account():
    account = TradingAccount(
        name="Main Account",
        broker="Broker",
        account_identifier="12345678",
        account_currency="USD",
        account_type=TradingAccount.AccountType.DEMO,
        initial_balance=Decimal("10000.00"),
        broker_timezone="Etc/GMT+2",
    )
    account.full_clean()
    account.save()
    return account


def make_batch(account, **overrides):
    values = {
        "account": account,
        "original_filename": "history.csv",
        "stored_file": "imports/history.csv",
        "checksum": "d" * 64,
        "parser_identifier": "mt5_history_deals",
        "parser_version": "1.0.0",
    }
    values.update(overrides)
    batch = ImportBatch(**values)
    batch.full_clean()
    batch.save()
    return batch


class ImportBatchTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def test_new_batch_defaults_to_pending_with_zero_counts(self):
        batch = make_batch(self.account)
        self.assertEqual(batch.status, ImportBatch.Status.PENDING)
        self.assertEqual(batch.records_processed, 0)
        self.assertEqual(batch.failed_records, 0)
        self.assertEqual(batch.errors, [])
        self.assertEqual(batch.warnings, [])

    def test_blank_filename_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            make_batch(self.account, original_filename="   ")
        self.assertIn("original_filename", caught.exception.message_dict)

    def test_checksum_must_be_sha256_length(self):
        with self.assertRaises(ValidationError) as caught:
            make_batch(self.account, checksum="abc")
        self.assertIn("checksum", caught.exception.message_dict)

    def test_invalid_status_violates_database_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ImportBatch.objects.create(
                account=self.account,
                original_filename="history.csv",
                stored_file="imports/history.csv",
                checksum="e" * 64,
                parser_identifier="mt5_history_deals",
                parser_version="1.0.0",
                status="DONE",
            )

    def test_checksum_is_indexed(self):
        self.assertTrue(ImportBatch._meta.get_field("checksum").db_index)

    def test_duplicate_checksums_are_allowed(self):
        make_batch(self.account, checksum="f" * 64)
        second = make_batch(self.account, original_filename="history-again.csv", checksum="f" * 64)
        self.assertEqual(second.checksum, "f" * 64)

    def test_batch_cannot_be_deleted_while_executions_reference_it(self):
        batch = make_batch(self.account)
        trade = Trade.objects.create(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
            source=Trade.Source.IMPORTED,
        )
        TradeExecution.objects.create(
            account=self.account,
            trade=trade,
            external_deal_ticket="12345",
            deal_direction=TradeExecution.DealDirection.BUY,
            entry_classification=TradeExecution.EntryClassification.IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 1, 5, 10, 0, tzinfo=dt_timezone.utc),
            source=TradeExecution.Source.IMPORTED,
            import_batch=batch,
        )

        with self.assertRaises(ProtectedError):
            batch.delete()

    def test_upload_path_is_generated_and_forced_to_csv(self):
        first = import_file_upload_path(None, "../../statement.EXE")
        second = import_file_upload_path(None, "../../statement.EXE")

        self.assertTrue(first.startswith("imports/"))
        self.assertNotIn("..", first)
        self.assertTrue(first.endswith(".csv"))
        self.assertNotEqual(first, second)
