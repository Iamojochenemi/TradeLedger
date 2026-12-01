"""Regression tests for the stage 12 usability pass.

These cover behaviour a reader relies on rather than styling: landmarks and
current-page state, error summaries that point at their fields, the custom error
pages, and accessible chart text.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.journal.models import TradeAttachment
from apps.journal.tests.factories import (
    create_account,
    create_execution,
    create_trade,
)


class NavigationAccessibilityTests(TestCase):
    def test_pages_expose_a_skip_link_and_main_landmark(self):
        response = self.client.get(reverse("trades:trade_list"))

        self.assertContains(response, 'class="skip-link" href="#main"')
        self.assertContains(response, 'id="main"')
        self.assertContains(response, 'tabindex="-1"')

    def test_only_the_current_section_is_marked_as_current(self):
        response = self.client.get(reverse("trades:trade_list"))
        html = response.content.decode()

        self.assertEqual(html.count('aria-current="page"'), 1)
        self.assertIn('aria-current="page">Journal</a>', html)

    def test_dashboard_marks_its_own_link(self):
        response = self.client.get(reverse("analytics:dashboard"))
        html = response.content.decode()

        self.assertIn('aria-current="page">Dashboard</a>', html)



class FormAccessibilityTests(TestCase):
    def test_help_text_is_linked_from_the_control(self):
        response = self.client.get(reverse("imports:upload"))

        self.assertContains(response, 'id="id_file_helptext"')
        self.assertContains(response, 'aria-describedby="id_file_helptext"')
        self.assertContains(response, 'class="required-mark" aria-hidden="true">*</span>')

    def test_errors_are_summarised_and_linked_to_their_field(self):
        response = self.client.post(reverse("imports:upload"), {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'href="#id_file"')
        self.assertContains(response, 'id="id_file_error"')
        self.assertContains(response, 'aria-invalid="true"')
        self.assertContains(
            response, 'aria-describedby="id_file_helptext id_file_error"'
        )

    def test_custom_error_summary_shows_non_field_errors(self):
        account = create_account()
        response = self.client.post(
            reverse("trades:trade_plan_create"),
            {"account": account.pk, "symbol": "", "direction": "BUY"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please correct the following:")
        self.assertContains(response, 'href="#id_symbol"')


@override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
class ErrorPageTests(TestCase):
    def test_unknown_urls_render_the_custom_404_page(self):
        response = self.client.get("/no-such-page/")

        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, "Go to the dashboard", status_code=404)


class ChartAccessibilityTests(TestCase):
    def setUp(self):
        self.account = create_account()
        self.trade = trade = create_trade(self.account)
        start = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc)
        create_execution(
            trade,
            executed_at=start,
            deal_direction="BUY",
            entry_classification="IN",
            price=Decimal("1.10000"),
            volume=Decimal("0.10"),
        )
        create_execution(
            trade,
            executed_at=start + timedelta(hours=1),
            deal_direction="SELL",
            entry_classification="OUT",
            price=Decimal("1.10100"),
            volume=Decimal("0.10"),
            profit=Decimal("10.00"),
        )

    def test_charts_have_a_title_and_description(self):
        response = self.client.get(reverse("analytics:overview"))

        self.assertContains(response, "Cumulative net profit and loss, USD")
        self.assertContains(response, "<desc>")
        self.assertContains(response, "Column chart")
        self.assertContains(response, "from 0 to")

    def test_equity_curve_has_a_data_table_fallback(self):
        response = self.client.get(reverse("analytics:overview"))

        self.assertContains(response, "Show the trades behind this curve")
        self.assertContains(
            response, reverse("trades:trade_detail", args=[self.trade.pk])
        )
        self.assertContains(response, "Cumulative")


class DestructiveConfirmationTests(TestCase):
    def test_deleting_an_image_states_it_cannot_be_undone(self):
        account = create_account()
        trade = create_trade(account)
        attachment = TradeAttachment.objects.create(
            trade=trade,
            stage=TradeAttachment.Stage.BEFORE,
            file="trade_attachments/example.png",
            original_filename="example.png",
            content_type="image/png",
            file_size=10,
            checksum="a" * 64,
        )

        response = self.client.get(
            reverse("trades:attachment_delete", args=[trade.pk, attachment.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This cannot be")
        self.assertContains(response, 'class="button button-danger"')
