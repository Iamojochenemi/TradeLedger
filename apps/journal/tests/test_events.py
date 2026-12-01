"""Trade event service, form and view tests."""

from datetime import datetime, timezone as dt_timezone
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.journal.forms import TradeEventForm
from apps.journal.models import TradeEvent
from apps.journal.services import create_trade_event
from apps.journal.tests.factories import create_account, create_trade

UTC = dt_timezone.utc
OCCURRED = datetime(2026, 11, 10, 10, 30, tzinfo=UTC)


def event_payload(**overrides):
    data = {
        "event_type": "SL_CHANGE",
        "occurred_at": "2026-11-10T10:30",
        "previous_value": "1.08200",
        "new_value": "1.08300",
        "mistake_type": "",
        "note": "Moved the stop to break even.",
    }
    data.update(overrides)
    return data


class TradeEventServiceTests(TestCase):
    def setUp(self):
        self.trade = create_trade(account=create_account())

    def test_price_event_derives_price_unit(self):
        event = create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.SL_CHANGE,
            occurred_at=OCCURRED,
            previous_value=Decimal("1.08200"),
            new_value=Decimal("1.08300"),
            note="Moved to break even.",
        )
        self.assertEqual(event.value_unit, TradeEvent.ValueUnit.PRICE)
        self.assertEqual(event.new_value, Decimal("1.08300"))
        self.assertEqual(event.note, "Moved to break even.")

    def test_take_profit_change_is_recorded(self):
        event = create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.TP_CHANGE,
            occurred_at=OCCURRED,
            new_value=Decimal("1.09500"),
        )
        self.assertEqual(event.value_unit, TradeEvent.ValueUnit.PRICE)
        self.assertIsNone(event.previous_value)

    def test_position_size_change_is_recorded_in_volume(self):
        event = create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.POSITION_SIZE_CHANGE,
            occurred_at=OCCURRED,
            previous_value=Decimal("0.20"),
            new_value=Decimal("0.10"),
        )
        self.assertEqual(event.value_unit, TradeEvent.ValueUnit.VOLUME)

    def test_note_carries_no_values(self):
        event = create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.NOTE,
            occurred_at=OCCURRED,
            note="News at 13:30; stayed out of the pair.",
        )
        self.assertEqual(event.value_unit, TradeEvent.ValueUnit.NONE)
        self.assertIsNone(event.previous_value)
        self.assertIsNone(event.new_value)

    def test_mistake_requires_a_taxonomy_value(self):
        with self.assertRaises(ValidationError) as caught:
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.MISTAKE,
                occurred_at=OCCURRED,
                note="Closed early.",
            )
        self.assertIn("mistake_type", caught.exception.message_dict)

    def test_mistake_records_its_type(self):
        event = create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.MISTAKE,
            occurred_at=OCCURRED,
            mistake_type=TradeEvent.MistakeType.EARLY_EXIT,
            note="Closed before the target for no reason.",
        )
        self.assertEqual(event.mistake_type, TradeEvent.MistakeType.EARLY_EXIT)

    def test_price_change_requires_a_new_value(self):
        with self.assertRaises(ValidationError) as caught:
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.SL_CHANGE,
                occurred_at=OCCURRED,
            )
        self.assertIn("new_value", caught.exception.message_dict)

    def test_price_change_rejects_a_non_positive_value(self):
        with self.assertRaises(ValidationError):
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.SL_CHANGE,
                occurred_at=OCCURRED,
                new_value=Decimal("0"),
            )

    def test_note_with_a_value_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.NOTE,
                occurred_at=OCCURRED,
                new_value=Decimal("1.20000"),
            )

    def test_counter_unit_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.SL_CHANGE,
                occurred_at=OCCURRED,
                new_value=Decimal("1.08300"),
                value_unit=TradeEvent.ValueUnit.VOLUME,
            )
        self.assertIn("value_unit", caught.exception.message_dict)

    def test_mistake_type_is_refused_on_non_mistake_events(self):
        with self.assertRaises(ValidationError):
            create_trade_event(
                self.trade,
                event_type=TradeEvent.EventType.INTERVENTION,
                occurred_at=OCCURRED,
                mistake_type=TradeEvent.MistakeType.FOMO,
            )

    def test_unknown_event_type_is_rejected(self):
        with self.assertRaises(ValidationError) as caught:
            create_trade_event(
                self.trade,
                event_type="NOT_A_TYPE",
                occurred_at=OCCURRED,
            )
        self.assertIn("event_type", caught.exception.message_dict)


class TradeEventFormTests(TestCase):
    def test_valid_price_event_derives_the_unit(self):
        form = TradeEventForm(data=event_payload())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["value_unit"], TradeEvent.ValueUnit.PRICE)

    def test_note_rejects_numeric_values(self):
        form = TradeEventForm(
            data=event_payload(event_type="NOTE", new_value="1.20000")
        )
        self.assertFalse(form.is_valid())
        self.assertIn("new_value", form.errors)

    def test_mistake_needs_a_type(self):
        form = TradeEventForm(data=event_payload(event_type="MISTAKE", mistake_type=""))
        self.assertFalse(form.is_valid())
        self.assertIn("mistake_type", form.errors)

    def test_occurred_at_defaults_for_a_new_form(self):
        form = TradeEventForm()
        self.assertIsNotNone(form.fields["occurred_at"].initial)


class TradeEventViewTests(TestCase):
    def setUp(self):
        self.trade = create_trade(account=create_account())

    def test_form_is_available(self):
        response = self.client.get(
            reverse("trades:event_create", args=[self.trade.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add event")

    def test_valid_post_records_the_event(self):
        response = self.client.post(
            reverse("trades:event_create", args=[self.trade.pk]),
            event_payload(),
            follow=True,
        )
        self.assertContains(response, "Event recorded.")
        self.assertContains(response, "Stop loss change")
        self.assertContains(response, "1.08300")
        self.assertContains(response, "Moved the stop to break even.")

        event = self.trade.events.get()
        self.assertEqual(event.value_unit, TradeEvent.ValueUnit.PRICE)

    def test_invalid_post_writes_nothing(self):
        response = self.client.post(
            reverse("trades:event_create", args=[self.trade.pk]),
            event_payload(event_type="NOTE", new_value="1.20000"),
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "does not carry values")
        self.assertEqual(self.trade.events.count(), 0)

    def test_events_are_shown_in_occurrence_order(self):
        create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.NOTE,
            occurred_at=datetime(2026, 11, 10, 9, 0, tzinfo=UTC),
            note="Checked the news calendar.",
        )
        create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.POSITION_SIZE_CHANGE,
            occurred_at=datetime(2026, 11, 10, 11, 0, tzinfo=UTC),
            previous_value=Decimal("0.20"),
            new_value=Decimal("0.10"),
            note="Halved size after the first target.",
        )

        response = self.client.get(
            reverse("trades:trade_detail", args=[self.trade.pk])
        )
        content = response.content.decode()
        self.assertLess(
            content.index("Checked the news calendar."),
            content.index("Halved size after the first target."),
        )

    def test_mistake_is_shown_with_its_taxonomy_label(self):
        create_trade_event(
            self.trade,
            event_type=TradeEvent.EventType.MISTAKE,
            occurred_at=OCCURRED,
            mistake_type=TradeEvent.MistakeType.CHASED_ENTRY,
            note="Entered after the move.",
        )
        response = self.client.get(
            reverse("trades:trade_detail", args=[self.trade.pk])
        )
        self.assertContains(response, "Chased entry")

    def test_unknown_trade_is_404(self):
        response = self.client.get(reverse("trades:event_create", args=[9999]))
        self.assertEqual(response.status_code, 404)
