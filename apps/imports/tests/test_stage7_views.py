from django.urls import reverse

from apps.imports.models import ImportBatch
from apps.imports.tests.stage7_support import deal_row, parsed_batch
from apps.imports.tests.support import ImportTestCase, make_batch
from apps.journal.models import Trade, TradeExecution

ROWS = (
    deal_row(ticket="1001", position="555", time="2024.01.15 12:30:00"),
    deal_row(
        ticket="1002",
        position="555",
        side="sell",
        classification="out",
        time="2024.01.15 13:30:00",
    ),
    deal_row(
        ticket="1003", position="777", symbol="GBPUSD", side="sell", time="2024.01.15 14:00:00"
    ),
    deal_row(
        ticket="1004",
        position="777",
        symbol="GBPUSD",
        classification="out",
        time="2024.01.15 15:00:00",
    ),
)


class PreviewViewTests(ImportTestCase):
    def test_preview_renders_groups_and_marks_the_batch_previewed(self):
        batch = parsed_batch(self.account, *ROWS)

        response = self.client.get(reverse("imports:preview", args=[batch.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "position:555")
        self.assertContains(response, "position:777")
        self.assertContains(response, "Commit import")
        # Broker 12:30 and 14:00 at +02:00 are 10:30 and 12:00 UTC, not the
        # project's local time.
        self.assertContains(response, "10:30:00")
        self.assertContains(response, "12:00:00")
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PREVIEWED)

    def test_preview_requires_a_parsed_batch(self):
        batch = make_batch(self.account)

        response = self.client.get(reverse("imports:preview", args=[batch.pk]))

        self.assertRedirects(
            response,
            reverse("imports:detail", args=[batch.pk]),
            fetch_redirect_response=False,
        )

    def test_preview_can_be_reparsed(self):
        batch = parsed_batch(self.account, *ROWS)
        self.client.get(reverse("imports:preview", args=[batch.pk]))

        response = self.client.post(
            reverse("imports:parse", args=[batch.pk]), {"parser": "mt5_deals"}
        )

        self.assertRedirects(
            response,
            reverse("imports:detail", args=[batch.pk]),
            fetch_redirect_response=False,
        )
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)

    def test_preview_shows_duplicate_and_overlap_information(self):
        from apps.imports.tests.test_reconciliation import add_manual_execution

        add_manual_execution(self.account, "1001")
        batch = parsed_batch(self.account, *ROWS)

        response = self.client.get(reverse("imports:preview", args=[batch.pk]))

        self.assertContains(response, "Duplicate deals")
        self.assertContains(response, "1001")


class CommitViewTests(ImportTestCase):
    def _commit(self, batch, **data):
        return self.client.post(reverse("imports:commit", args=[batch.pk]), data)

    def test_commit_creates_trades_and_redirects_to_detail(self):
        batch = parsed_batch(self.account, *ROWS)

        response = self._commit(batch, timeframe="H1")

        self.assertRedirects(
            response,
            reverse("imports:detail", args=[batch.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(Trade.objects.filter(account=self.account).count(), 2)
        self.assertEqual(
            TradeExecution.objects.filter(account=self.account).count(), 4
        )
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.COMMITTED)

    def test_checked_group_is_excluded(self):
        batch = parsed_batch(self.account, *ROWS)

        self._commit(batch, timeframe="M5", exclude=["position:555"])

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 1)
        self.assertEqual(
            set(
                TradeExecution.objects.filter(account=self.account).values_list(
                    "external_deal_ticket", flat=True
                )
            ),
            {"1003", "1004"},
        )

    def test_missing_timeframe_is_refused(self):
        batch = parsed_batch(self.account, *ROWS)

        self._commit(batch)

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 0)
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)

    def test_all_groups_excluded_is_refused(self):
        batch = parsed_batch(self.account, *ROWS)

        self._commit(
            batch, timeframe="H1", exclude=["position:555", "position:777"]
        )

        self.assertEqual(Trade.objects.filter(account=self.account).count(), 0)

    def test_commit_rejects_get(self):
        batch = parsed_batch(self.account, *ROWS)

        response = self.client.get(reverse("imports:commit", args=[batch.pk]))

        self.assertEqual(response.status_code, 405)

    def test_committed_detail_shows_counts_and_sample_is_available(self):
        batch = parsed_batch(self.account, *ROWS)
        self._commit(batch, timeframe="H1")

        detail = self.client.get(reverse("imports:detail", args=[batch.pk]))
        sample = self.client.get(reverse("imports:sample", args=[batch.pk]))

        self.assertContains(detail, "Commit result")
        self.assertContains(detail, "Executions created")
        self.assertEqual(sample.status_code, 200)
        self.assertIn("text/csv", sample["Content-Type"])
