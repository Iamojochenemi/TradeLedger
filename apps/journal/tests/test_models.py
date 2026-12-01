"""Model tests for setups, trades, executions, events and attachments."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from apps.accounts.models import TradingAccount
from apps.imports.models import ImportBatch
from apps.journal.models import (
    MAX_ATTACHMENT_BYTES,
    Trade,
    TradeAttachment,
    TradeEvent,
    TradeExecution,
    TradingSetup,
    attachment_upload_path,
)


def make_account(name="Main Account", **overrides):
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


def make_trade(account, **overrides):
    values = {
        "account": account,
        "symbol": "EURUSD",
        "direction": Trade.Direction.BUY,
        "timeframe": Trade.Timeframe.H1,
    }
    values.update(overrides)
    return Trade.objects.create(**values)


def make_execution(trade, **overrides):
    values = {
        "account": trade.account,
        "trade": trade,
        "external_deal_ticket": "1001",
        "deal_direction": TradeExecution.DealDirection.BUY,
        "entry_classification": TradeExecution.EntryClassification.IN,
        "price": Decimal("1.10000"),
        "volume": Decimal("0.10"),
        "executed_at": datetime(2026, 1, 5, 10, 0, tzinfo=dt_timezone.utc),
        "source": TradeExecution.Source.MANUAL,
    }
    values.update(overrides)
    return TradeExecution.objects.create(**values)


def make_batch(account, **overrides):
    values = {
        "account": account,
        "original_filename": "history.csv",
        "stored_file": "imports/history.csv",
        "checksum": "b" * 64,
        "parser_identifier": "mt5_history_deals",
        "parser_version": "1.0.0",
    }
    values.update(overrides)
    return ImportBatch.objects.create(**values)


class TradingSetupTests(TestCase):
    def test_name_is_required_and_stripped(self):
        setup = TradingSetup(name="  London breakout ")
        setup.full_clean()
        setup.save()
        self.assertEqual(setup.name, "London breakout")

    def test_blank_name_is_rejected(self):
        setup = TradingSetup(name="   ")
        with self.assertRaises(ValidationError) as caught:
            setup.full_clean()
        self.assertIn("name", caught.exception.message_dict)

    def test_names_are_unique_case_insensitively(self):
        TradingSetup.objects.create(name="London Breakout")
        with self.assertRaises(IntegrityError), transaction.atomic():
            TradingSetup.objects.create(name="london breakout")

    def test_setup_referenced_by_trade_cannot_be_deleted(self):
        account = make_account()
        setup = TradingSetup.objects.create(name="London Breakout")
        make_trade(account, setup=setup)

        with self.assertRaises(ProtectedError):
            setup.delete()


class TradeTests(TestCase):
    def setUp(self):
        self.account = make_account()

    def test_symbol_is_normalised_and_defaults_are_planned_manual(self):
        trade = Trade(
            account=self.account,
            symbol=" eurusd ",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        trade.full_clean()
        trade.save()
        self.assertEqual(trade.symbol, "EURUSD")
        self.assertEqual(trade.status, Trade.Status.PLANNED)
        self.assertEqual(trade.source, Trade.Source.MANUAL)

    def test_blank_symbol_is_rejected(self):
        trade = Trade(
            account=self.account,
            symbol="  ",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
        )
        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("symbol", caught.exception.message_dict)

    def test_confidence_outside_range_is_rejected(self):
        trade = Trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
            confidence=6,
        )
        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("confidence", caught.exception.message_dict)

    def test_non_positive_planned_values_are_rejected(self):
        trade = Trade(
            account=self.account,
            symbol="EURUSD",
            direction=Trade.Direction.BUY,
            timeframe=Trade.Timeframe.H1,
            planned_entry=Decimal("0"),
        )
        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("planned_entry", caught.exception.message_dict)

    def test_invalid_stored_status_violates_database_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Trade.objects.create(
                account=self.account,
                symbol="EURUSD",
                direction=Trade.Direction.BUY,
                timeframe=Trade.Timeframe.H1,
                status="OPEN",
            )

    def test_cancelled_trade_cannot_have_executions(self):
        trade = make_trade(self.account)
        make_execution(trade)
        trade.status = Trade.Status.CANCELLED

        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("status", caught.exception.message_dict)

    def test_cancelled_trade_without_executions_is_allowed(self):
        trade = make_trade(self.account, status=Trade.Status.CANCELLED)
        trade.full_clean()
        self.assertTrue(trade.is_cancelled)

    def test_planned_trade_can_exist_without_executions(self):
        trade = make_trade(self.account)
        trade.full_clean()
        self.assertEqual(trade.executions.count(), 0)
        self.assertFalse(trade.is_cancelled)

    def test_account_can_change_before_executions_exist(self):
        other = make_account(name="Second Account")
        trade = make_trade(self.account)
        trade.account = other
        trade.full_clean()
        trade.save()
        self.assertEqual(trade.account, other)

    def test_account_cannot_change_once_executions_exist(self):
        other = make_account(name="Second Account")
        trade = make_trade(self.account)
        make_execution(trade)

        trade.account = other
        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("account", caught.exception.message_dict)

    def test_trade_with_imported_execution_must_be_marked_imported(self):
        trade = make_trade(self.account)
        batch = make_batch(self.account)
        make_execution(
            trade,
            source=TradeExecution.Source.IMPORTED,
            import_batch=batch,
        )

        with self.assertRaises(ValidationError) as caught:
            trade.full_clean()
        self.assertIn("source", caught.exception.message_dict)

        trade.source = Trade.Source.IMPORTED
        trade.full_clean()

    def test_imported_trade_without_executions_yet_passes_validation(self):
        trade = make_trade(self.account, source=Trade.Source.IMPORTED)
        # Attribution is checked once executions exist; a batch may create the
        # trade before its first execution row.
        trade.full_clean()

    def test_trade_deletion_cascades_to_children(self):
        trade = make_trade(self.account)
        make_execution(trade)
        TradeEvent.objects.create(
            trade=trade,
            event_type=TradeEvent.EventType.NOTE,
            occurred_at=datetime(2026, 1, 5, 10, 30, tzinfo=dt_timezone.utc),
            note="Watched the retest.",
        )

        trade.delete()
        self.assertEqual(TradeExecution.objects.count(), 0)
        self.assertEqual(TradeEvent.objects.count(), 0)


class TradeExecutionTests(TestCase):
    def setUp(self):
        self.account = make_account()
        self.trade = make_trade(self.account)

    def test_execution_rejects_account_that_differs_from_trade(self):
        other = make_account(name="Second Account")
        execution = TradeExecution(
            account=other,
            trade=self.trade,
            external_deal_ticket="9001",
            deal_direction=TradeExecution.DealDirection.BUY,
            entry_classification=TradeExecution.EntryClassification.IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 1, 5, 10, 0, tzinfo=dt_timezone.utc),
        )
        with self.assertRaises(ValidationError) as caught:
            execution.full_clean()
        self.assertIn("account", caught.exception.message_dict)

    def test_missing_account_is_derived_from_trade_on_save(self):
        execution = make_execution(self.trade, account=None)
        self.assertEqual(execution.account_id, self.account.pk)

    def test_account_mismatch_is_rejected_even_without_full_clean(self):
        other = make_account(name="Second Account")
        with self.assertRaises(ValidationError) as caught:
            make_execution(self.trade, account=other)
        self.assertIn("account", caught.exception.message_dict)
        self.assertEqual(TradeExecution.objects.count(), 0)

    def test_cancelled_trade_cannot_receive_executions(self):
        self.trade.status = Trade.Status.CANCELLED
        self.trade.save(update_fields=["status"])

        with self.assertRaises(ValidationError) as caught:
            make_execution(self.trade)
        self.assertIn("trade", caught.exception.message_dict)
        self.assertEqual(TradeExecution.objects.count(), 0)

    def test_duplicate_deal_ticket_is_rejected_within_an_account(self):
        make_execution(self.trade, external_deal_ticket="5555")
        other_trade = make_trade(self.account, symbol="GBPUSD")
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_execution(other_trade, external_deal_ticket="5555")

    def test_same_deal_ticket_is_allowed_in_another_account(self):
        make_execution(self.trade, external_deal_ticket="7777")
        other_account = make_account(name="Second Account")
        other_trade = make_trade(other_account, symbol="GBPUSD")
        execution = make_execution(other_trade, external_deal_ticket="7777")
        self.assertEqual(execution.external_deal_ticket, "7777")

    def test_manual_executions_may_share_blank_tickets(self):
        make_execution(self.trade, external_deal_ticket="")
        second = make_execution(
            self.trade,
            external_deal_ticket="",
            entry_classification=TradeExecution.EntryClassification.OUT,
            deal_direction=TradeExecution.DealDirection.SELL,
        )
        self.assertEqual(second.external_deal_ticket, "")

    def test_imported_execution_requires_import_batch(self):
        execution = TradeExecution(
            account=self.account,
            trade=self.trade,
            deal_direction=TradeExecution.DealDirection.BUY,
            entry_classification=TradeExecution.EntryClassification.IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 1, 5, 10, 0, tzinfo=dt_timezone.utc),
            source=TradeExecution.Source.IMPORTED,
        )
        with self.assertRaises(ValidationError) as caught:
            execution.full_clean()
        self.assertIn("import_batch", caught.exception.message_dict)

    def test_manual_execution_cannot_claim_import_provenance(self):
        batch = make_batch(self.account)
        execution = TradeExecution(
            account=self.account,
            trade=self.trade,
            deal_direction=TradeExecution.DealDirection.BUY,
            entry_classification=TradeExecution.EntryClassification.IN,
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
            executed_at=datetime(2026, 1, 5, 10, 0, tzinfo=dt_timezone.utc),
            source=TradeExecution.Source.MANUAL,
            import_batch=batch,
        )
        with self.assertRaises(ValidationError) as caught:
            execution.full_clean()
        self.assertIn("import_batch", caught.exception.message_dict)

    def test_non_positive_volume_violates_database_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_execution(self.trade, volume=Decimal("0"))

    def test_executions_are_protected_from_account_deletion(self):
        make_execution(self.trade)
        with self.assertRaises(ProtectedError):
            self.account.delete()


class TradeEventTests(TestCase):
    def setUp(self):
        self.account = make_account()
        self.trade = make_trade(self.account)

    def _event(self, **overrides):
        values = {
            "trade": self.trade,
            "event_type": TradeEvent.EventType.SL_CHANGE,
            "value_unit": TradeEvent.ValueUnit.PRICE,
            "new_value": Decimal("1.09500"),
            "occurred_at": datetime(2026, 1, 5, 10, 15, tzinfo=dt_timezone.utc),
        }
        values.update(overrides)
        return TradeEvent(**values)

    def test_stop_loss_change_requires_price_unit_and_new_value(self):
        event = self._event()
        event.full_clean()

        wrong_unit = self._event(value_unit=TradeEvent.ValueUnit.VOLUME)
        with self.assertRaises(ValidationError) as caught:
            wrong_unit.full_clean()
        self.assertIn("value_unit", caught.exception.message_dict)

        missing_value = self._event(new_value=None)
        with self.assertRaises(ValidationError) as caught:
            missing_value.full_clean()
        self.assertIn("new_value", caught.exception.message_dict)

    def test_position_size_change_requires_volume_unit(self):
        self._event(
            event_type=TradeEvent.EventType.POSITION_SIZE_CHANGE,
            value_unit=TradeEvent.ValueUnit.VOLUME,
            new_value=Decimal("0.20"),
        ).full_clean()

        wrong_unit = self._event(
            event_type=TradeEvent.EventType.POSITION_SIZE_CHANGE,
            value_unit=TradeEvent.ValueUnit.PRICE,
            new_value=Decimal("0.20"),
        )
        with self.assertRaises(ValidationError) as caught:
            wrong_unit.full_clean()
        self.assertIn("value_unit", caught.exception.message_dict)

    def test_none_unit_must_not_carry_values(self):
        event = self._event(
            event_type=TradeEvent.EventType.INTERVENTION,
            value_unit=TradeEvent.ValueUnit.NONE,
            new_value=None,
        )
        event.full_clean()

        with_values = self._event(
            event_type=TradeEvent.EventType.INTERVENTION,
            value_unit=TradeEvent.ValueUnit.NONE,
        )
        with self.assertRaises(ValidationError) as caught:
            with_values.full_clean()
        self.assertIn("new_value", caught.exception.message_dict)

    def test_mistake_requires_type_and_no_numeric_values(self):
        mistake = self._event(
            event_type=TradeEvent.EventType.MISTAKE,
            value_unit=TradeEvent.ValueUnit.NONE,
            new_value=None,
            mistake_type=TradeEvent.MistakeType.OVERSIZED_RISK,
        )
        mistake.full_clean()

        missing_type = self._event(
            event_type=TradeEvent.EventType.MISTAKE,
            value_unit=TradeEvent.ValueUnit.NONE,
            new_value=None,
        )
        with self.assertRaises(ValidationError) as caught:
            missing_type.full_clean()
        self.assertIn("mistake_type", caught.exception.message_dict)

    def test_note_rejects_numeric_values_and_mistake_type(self):
        with self.assertRaises(ValidationError) as caught:
            self._event(
                event_type=TradeEvent.EventType.NOTE,
                value_unit=TradeEvent.ValueUnit.NONE,
                new_value=None,
                mistake_type=TradeEvent.MistakeType.FOMO,
            ).full_clean()
        self.assertIn("mistake_type", caught.exception.message_dict)

    def test_none_unit_with_values_violates_database_check(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            TradeEvent.objects.create(
                trade=self.trade,
                event_type=TradeEvent.EventType.NOTE,
                value_unit=TradeEvent.ValueUnit.NONE,
                new_value=Decimal("1.0"),
                occurred_at=datetime(2026, 1, 5, 10, 15, tzinfo=dt_timezone.utc),
            )


class TradeAttachmentTests(TestCase):
    def setUp(self):
        self.account = make_account()
        self.trade = make_trade(self.account)

    def _attachment(self, **overrides):
        values = {
            "trade": self.trade,
            "stage": TradeAttachment.Stage.BEFORE,
            "file": "attachments/example.png",
            "original_filename": "chart.png",
            "content_type": "image/png",
            "file_size": 2048,
            "checksum": "c" * 64,
        }
        values.update(overrides)
        return TradeAttachment(**values)

    def test_valid_attachment_passes_validation(self):
        self._attachment().full_clean()

    def test_oversized_attachment_is_rejected(self):
        attachment = self._attachment(file_size=MAX_ATTACHMENT_BYTES + 1)
        with self.assertRaises(ValidationError) as caught:
            attachment.full_clean()
        self.assertIn("file_size", caught.exception.message_dict)

    def test_disallowed_content_type_is_rejected(self):
        attachment = self._attachment(content_type="application/pdf")
        with self.assertRaises(ValidationError) as caught:
            attachment.full_clean()
        self.assertIn("content_type", caught.exception.message_dict)

    def test_checksum_must_be_sha256_length(self):
        attachment = self._attachment(checksum="short")
        with self.assertRaises(ValidationError) as caught:
            attachment.full_clean()
        self.assertIn("checksum", caught.exception.message_dict)

    def test_upload_path_ignores_user_supplied_directories(self):
        instance = SimpleNamespace(content_type="image/png")
        first = attachment_upload_path(instance, "../../evil name.PNG")
        second = attachment_upload_path(instance, "../../evil name.PNG")

        self.assertTrue(first.startswith("attachments/"))
        self.assertNotIn("..", first)
        self.assertNotIn(" ", first)
        self.assertTrue(first.endswith(".png"))
        self.assertNotEqual(first, second)

    def test_upload_path_takes_extension_from_content_type_not_filename(self):
        instance = SimpleNamespace(content_type="image/webp")
        path = attachment_upload_path(instance, "chart.html")
        self.assertTrue(path.endswith(".webp"))
        self.assertNotIn(".html", path)

    def test_upload_path_falls_back_to_bin_for_unknown_content_type(self):
        instance = SimpleNamespace(content_type="application/octet-stream")
        path = attachment_upload_path(instance, "chart.png")
        self.assertTrue(path.endswith(".bin"))

    def test_attachment_deletion_follows_trade(self):
        self._attachment().save()
        self.trade.delete()
        self.assertEqual(TradeAttachment.objects.count(), 0)
