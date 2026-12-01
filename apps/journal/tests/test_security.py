"""Security regression tests from the Stage 14 audit.

The default Django test client does not enforce CSRF, so these tests use a
client that does. They cover the request protections a browser relies on and the
lookup scoping that keeps one trade's attachments out of another's pages.
"""

from django.test import Client, TestCase
from django.urls import reverse

from apps.journal.models import TradeAttachment
from apps.journal.tests.factories import create_account, create_trade

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class CsrfTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.trade = create_trade()

    def test_state_change_without_a_token_is_rejected(self):
        response = self.client.post(
            reverse("trades:execution_create", args=[self.trade.pk]),
            {"price": "1.1000", "volume": "0.10"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.trade.executions.exists())

    def test_state_change_with_a_token_is_accepted(self):
        # Fetching a form supplies the CSRF cookie the token is checked against.
        page = self.client.get(reverse("trades:execution_create", args=[self.trade.pk]))
        token = page.cookies["csrftoken"].value

        response = self.client.post(
            reverse("trades:execution_create", args=[self.trade.pk]),
            {
                "csrfmiddlewaretoken": token,
                "price": "1.1000",
                "volume": "0.10",
                "executed_at": "2026-01-05T09:30",
                "deal_direction": "BUY",
                "entry_classification": "IN",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.trade.executions.count(), 1)


class AttachmentScopeTests(TestCase):
    def setUp(self):
        account = create_account()
        self.own_trade = create_trade(account=account, symbol="EURUSD")
        self.other_trade = create_trade(account=account, symbol="GBPUSD")
        self.attachment = TradeAttachment.objects.create(
            trade=self.own_trade,
            stage=TradeAttachment.Stage.BEFORE,
            file="attachments/chart.png",
            original_filename="chart.png",
            content_type="image/png",
            file_size=len(PNG_BYTES),
            checksum="b" * 64,
        )

    def test_attachment_is_not_reachable_through_another_trade(self):
        response = self.client.post(
            reverse(
                "trades:attachment_delete",
                args=[self.other_trade.pk, self.attachment.pk],
            )
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(TradeAttachment.objects.filter(pk=self.attachment.pk).exists())

    def test_delete_page_requires_a_post_to_delete(self):
        response = self.client.get(
            reverse(
                "trades:attachment_delete",
                args=[self.own_trade.pk, self.attachment.pk],
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(TradeAttachment.objects.filter(pk=self.attachment.pk).exists())
