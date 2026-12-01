from datetime import datetime, timezone
from decimal import Decimal

from django.test import TestCase

from apps.analytics.services.behaviour import analyse_behaviour
from apps.journal.models import Trade, TradeEvent, TradingSetup
from apps.journal.tests.factories import create_account, create_trade

EVENT_AT = datetime(2026, 1, 5, 11, tzinfo=timezone.utc)


def add_event(trade, event_type, *, mistake_type="", note=""):
    return TradeEvent.objects.create(
        trade=trade,
        event_type=event_type,
        mistake_type=mistake_type,
        note=note,
        occurred_at=EVENT_AT,
    )


class BehaviourTests(TestCase):
    def setUp(self):
        self.account = create_account()

    def test_empty_report_explains_missing_rates(self):
        report = analyse_behaviour([])

        self.assertEqual(report.total_trades, 0)
        self.assertEqual(report.planned_trades, 0)
        self.assertFalse(report.plan_adherence.available)
        self.assertIn("plan-followed", report.plan_adherence.reason)
        self.assertFalse(report.setup_usage.available)
        self.assertEqual(report.mistake_counts, {})

    def test_plan_adherence_ignores_unrecorded_values(self):
        followed = create_trade(self.account, plan_followed=True)
        not_followed = create_trade(self.account, plan_followed=False)
        unknown = create_trade(self.account)

        report = analyse_behaviour([followed, not_followed, unknown])

        self.assertEqual(report.plan_recorded, 2)
        self.assertEqual(report.plan_followed, 1)
        self.assertEqual(report.plan_not_followed, 1)
        self.assertEqual(report.plan_adherence.value, Decimal("0.5"))
        self.assertEqual(report.plan_adherence.sample_size, 2)

    def test_planned_and_unplanned_trades_are_counted(self):
        planned = create_trade(
            self.account,
            planned_entry=Decimal("1.10000"),
            planned_stop_loss=Decimal("1.09000"),
        )
        unplanned = create_trade(self.account)

        report = analyse_behaviour([planned, unplanned])

        self.assertEqual(report.planned_trades, 1)
        self.assertEqual(report.unplanned_trades, 1)

    def test_setup_usage_and_setup_adherence(self):
        setup = TradingSetup(name="London")
        setup.full_clean()
        setup.save()
        followed = create_trade(self.account, setup=setup, plan_followed=True)
        not_followed = create_trade(self.account, setup=setup, plan_followed=False)
        unknown = create_trade(self.account, setup=setup)
        no_setup = create_trade(self.account)

        report = analyse_behaviour([followed, not_followed, unknown, no_setup])

        self.assertEqual(report.with_setup, 3)
        self.assertEqual(report.without_setup, 1)
        self.assertEqual(report.setup_usage.value, Decimal("0.75"))
        self.assertEqual(report.setup_plan_sample, 2)
        self.assertEqual(report.setup_plan_followed, 1)
        self.assertEqual(report.setup_adherence.value, Decimal("0.5"))

    def test_structured_journal_fields_are_counted(self):
        first = create_trade(
            self.account,
            entry_emotion=Trade.EntryEmotion.CALM,
            confidence=4,
            exit_reason=Trade.ExitReason.TP_HIT,
            entry_reason="London sweep",
        )
        second = create_trade(
            self.account,
            entry_emotion=Trade.EntryEmotion.CALM,
            confidence=2,
            exit_reason=Trade.ExitReason.SL_HIT,
        )

        report = analyse_behaviour([first, second])

        self.assertEqual(report.entry_reason_recorded, 1)
        self.assertEqual(report.entry_emotion_counts, {"CALM": 2})
        self.assertEqual(report.confidence_counts, {2: 1, 4: 1})
        self.assertEqual(report.exit_reason_counts, {"SL_HIT": 1, "TP_HIT": 1})

    def test_mistakes_and_interventions_are_structured(self):
        first = create_trade(self.account)
        second = create_trade(self.account)
        add_event(
            first,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.EARLY_EXIT,
        )
        add_event(
            first,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.OTHER,
            note="Closed before news.",
        )
        add_event(first, TradeEvent.EventType.SL_CHANGE)
        add_event(first, TradeEvent.EventType.TP_CHANGE)
        add_event(
            second,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.PREMATURE_ENTRY,
        )
        add_event(
            second,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.MOVED_STOP,
        )
        add_event(
            second,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.OVERSIZED_RISK,
        )
        add_event(
            second,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.OFF_PLAN,
        )
        add_event(second, TradeEvent.EventType.POSITION_SIZE_CHANGE)
        add_event(second, TradeEvent.EventType.INTERVENTION)

        report = analyse_behaviour([first, second])

        self.assertEqual(
            report.mistake_counts,
            {
                "EARLY_EXIT": 1,
                "MOVED_STOP": 1,
                "OFF_PLAN": 1,
                "OTHER": 1,
                "OVERSIZED_RISK": 1,
                "PREMATURE_ENTRY": 1,
            },
        )
        self.assertEqual(report.other_mistake_notes, 1)
        self.assertEqual(report.early_exits, 1)
        self.assertEqual(report.moved_stops, 1)
        self.assertEqual(report.oversized_risk, 1)
        self.assertEqual(report.premature_entries, 1)
        self.assertEqual(report.off_plan_mistakes, 1)
        self.assertEqual(report.stop_loss_interventions, 1)
        self.assertEqual(report.take_profit_interventions, 1)
        self.assertEqual(report.position_size_interventions, 1)
        self.assertEqual(report.intervention_counts["INTERVENTION"], 1)

    def test_blank_other_mistake_note_is_not_counted(self):
        trade = create_trade(self.account)
        add_event(
            trade,
            TradeEvent.EventType.MISTAKE,
            mistake_type=TradeEvent.MistakeType.OTHER,
            note="   ",
        )

        report = analyse_behaviour([trade])

        self.assertEqual(report.other_mistake_notes, 0)

    def test_behaviour_does_not_depend_on_profitability(self):
        losing_but_followed_plan = create_trade(
            self.account, plan_followed=True
        )
        add_event(
            losing_but_followed_plan,
            TradeEvent.EventType.NOTE,
            note="Execution matched the plan.",
        )

        report = analyse_behaviour([losing_but_followed_plan])

        self.assertEqual(report.plan_adherence.value, Decimal("1"))
        self.assertEqual(report.mistake_counts, {})
