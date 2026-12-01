import hashlib

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.accounts.models import TradingAccount
from apps.imports.models import ImportBatch
from apps.imports.services.parsing import MAX_ATTEMPT_BYTES
from apps.imports.tests.support import ImportTestCase, MT5_CSV, make_batch


class UploadViewTests(ImportTestCase):
    def _post_upload(self, content, *, name="mt5.csv", account=None):
        uploaded = SimpleUploadedFile(name, content, content_type="text/csv")
        return self.client.post(
            reverse("imports:upload"),
            {"account": (account or self.account).pk, "file": uploaded},
        )

    def test_get_renders_the_form(self):
        response = self.client.get(reverse("imports:upload"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upload import file")
        self.assertContains(response, self.account.name)

    def test_valid_upload_retains_the_file_and_redirects_to_parse(self):
        content = MT5_CSV.encode("utf-8")

        response = self._post_upload(content)

        batch = ImportBatch.objects.get()
        self.assertRedirects(
            response, reverse("imports:parse", args=[batch.pk]), fetch_redirect_response=False
        )
        self.assertEqual(batch.status, ImportBatch.Status.PENDING)
        self.assertEqual(batch.original_filename, "mt5.csv")
        self.assertEqual(batch.checksum, hashlib.sha256(content).hexdigest())
        self.assertEqual(batch.total_rows, 2)
        self.assertEqual(batch.encoding, "utf-8")
        self.assertIn("Time", batch.header_preview)
        self.assertTrue(batch.stored_file.storage.exists(batch.stored_file.name))

    def test_file_with_no_content_is_recorded_as_failed(self):
        response = self._post_upload(b"\n\n\n")

        batch = ImportBatch.objects.get()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(batch.status, ImportBatch.Status.FAILED)
        self.assertTrue(batch.errors)
        self.assertContains(response, "could not be read")

    def test_completely_empty_file_is_rejected_by_the_form(self):
        response = self._post_upload(b"")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ImportBatch.objects.exists())
        self.assertContains(response, "empty")

    def test_non_csv_file_is_rejected(self):
        response = self._post_upload(b"hello", name="statement.exe")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ImportBatch.objects.exists())
        self.assertContains(response, "Only CSV or plain-text files")

    def test_very_long_filename_is_trimmed_instead_of_erroring(self):
        response = self._post_upload(
            MT5_CSV.encode("utf-8"), name="a" * 300 + ".csv"
        )

        batch = ImportBatch.objects.get()
        self.assertRedirects(
            response,
            reverse("imports:parse", args=[batch.pk]),
            fetch_redirect_response=False,
        )
        self.assertLessEqual(len(batch.original_filename), 255)
        self.assertTrue(batch.original_filename.endswith(".csv"))

    def test_oversized_file_is_rejected(self):
        response = self._post_upload(b"a" * (MAX_ATTEMPT_BYTES + 1))

        self.assertEqual(response.status_code, 200)
        self.assertFalse(ImportBatch.objects.exists())
        self.assertContains(response, "larger than")

    def test_no_accounts_shows_a_guidance_message(self):
        TradingAccount.objects.all().delete()

        response = self.client.get(reverse("imports:upload"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No trading account exists yet")


class ParseViewTests(ImportTestCase):
    def _uploaded_batch(self, csv_text=MT5_CSV):
        response = self.client.post(
            reverse("imports:upload"),
            {
                "account": self.account.pk,
                "file": SimpleUploadedFile("mt5.csv", csv_text.encode("utf-8")),
            },
        )
        self.assertEqual(response.status_code, 302)
        return ImportBatch.objects.get()

    def test_parse_stages_rows_and_records_the_parser(self):
        batch = self._uploaded_batch()

        response = self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_deals"},
        )

        self.assertRedirects(
            response, reverse("imports:detail", args=[batch.pk]), fetch_redirect_response=False
        )
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)
        self.assertEqual(batch.rows_parsed, 2)
        self.assertEqual(batch.rows_failed, 0)
        self.assertEqual(batch.parser_identifier, "mt5_deals")
        self.assertEqual(batch.first_sample_row["external_deal_ticket"], "1001")
        self.assertEqual(
            batch.first_sample_row["executed_at"], "2024-01-15T10:30:00+00:00"
        )

    def test_parse_honours_auto_skip_empty(self):
        batch = self._uploaded_batch(
            "Time,Deal,Symbol,Type,Direction,Volume,Price\n"
            "2024.01.15 12:30:00,1001,EURUSD,buy,in,0.10,1.10000\n"
            ",,,,,,\n"
            "2024.01.15 12:31:00,1002,EURUSD,buy,in,0.10,1.10010\n"
        )

        self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_deals", "auto_skip_empty": "on"},
        )

        batch.refresh_from_db()
        self.assertEqual(batch.rows_parsed, 2)
        self.assertEqual(batch.rows_failed, 1)
        self.assertTrue(batch.auto_skip_empty_rows)

    def test_unrecognised_file_is_marked_failed(self):
        batch = self._uploaded_batch("a,b,c\n1,2,3\n")

        response = self.client.post(
            reverse("imports:parse", args=[batch.pk]), {"parser": ""}
        )

        self.assertRedirects(
            response, reverse("imports:detail", args=[batch.pk]), fetch_redirect_response=False
        )
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.FAILED)
        self.assertTrue(batch.errors)

    def test_parsed_get_page_shows_the_sample(self):
        batch = self._uploaded_batch()
        self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_deals"},
        )

        response = self.client.get(reverse("imports:parse", args=[batch.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "executed_at,symbol,deal_direction")
        self.assertContains(response, "2024-01-15T10:30:00+00:00,EURUSD,BUY,IN")

    def test_orders_export_parses_through_the_view(self):
        batch = self._uploaded_batch(
            "Time,Order,Symbol,Type,Volume,Price,S/L,T/P,Time,Price,State,Comment\n"
            "2024.01.15 09:00:00,7001,EURUSD,buy limit,0.20,1.09500,1.09000,"
            "1.11000,2024.01.15 15:00:00,1.09600,Filled,breakout\n"
        )

        self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_orders"},
        )

        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)
        self.assertEqual(batch.parser_identifier, "mt5_orders")
        self.assertEqual(batch.rows_parsed, 1)
        self.assertEqual(batch.first_sample_row["order_type"], "BUY_LIMIT")
        self.assertEqual(
            batch.first_sample_row["executed_price"], "1.09600"
        )

        sample = self.client.get(reverse("imports:sample", args=[batch.pk]))
        self.assertIn(
            "setup_time,done_time,symbol,order_type", sample.content.decode()
        )

    def test_failed_batch_can_be_reparsed(self):
        batch = make_batch(self.account)
        batch.status = ImportBatch.Status.FAILED
        batch.errors = ["The selected parser does not match this file's columns."]
        batch.save(update_fields=["status", "errors"])

        page = self.client.get(reverse("imports:parse", args=[batch.pk]))
        self.assertEqual(page.status_code, 200)

        response = self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_deals"},
        )

        self.assertRedirects(
            response, reverse("imports:detail", args=[batch.pk]), fetch_redirect_response=False
        )
        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.PARSED)
        self.assertEqual(batch.errors, [])

    def test_zero_parsed_rows_marks_the_batch_failed(self):
        batch = self._uploaded_batch(
            "Time,Deal,Symbol,Type,Direction,Volume,Price\n"
            "2024.01.15 12:30:00,1001,,balance,,0.10,0.00\n"
        )

        self.client.post(
            reverse("imports:parse", args=[batch.pk]),
            {"parser": "mt5_deals"},
        )

        batch.refresh_from_db()
        self.assertEqual(batch.status, ImportBatch.Status.FAILED)
        self.assertEqual(batch.rows_parsed, 0)
        self.assertTrue(any("No rows" in error for error in batch.errors))

        detail = self.client.get(reverse("imports:detail", args=[batch.pk]))
        self.assertContains(detail, "Try parsing again")

    def test_committed_batch_cannot_be_reparsed(self):
        batch = make_batch(self.account, status=ImportBatch.Status.COMMITTED)

        response = self.client.get(reverse("imports:parse", args=[batch.pk]))

        self.assertRedirects(
            response, reverse("imports:detail", args=[batch.pk]), fetch_redirect_response=False
        )


class SampleDownloadTests(ImportTestCase):
    def _parsed_batch(self):
        batch = make_batch(self.account)
        batch.status = ImportBatch.Status.PARSED
        batch.parser_identifier = "mt5_deals"
        batch.save(update_fields=["status", "parser_identifier"])
        return batch

    def test_downloads_csv_for_a_parsed_batch(self):
        batch = self._parsed_batch()

        response = self.client.get(reverse("imports:sample", args=[batch.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn("attachment", response["Content-Disposition"])
        body = response.content.decode("utf-8")
        self.assertIn("executed_at,symbol,deal_direction", body)
        self.assertIn("2024-01-15T10:30:00+00:00,EURUSD,BUY,IN", body)

    def test_pending_batch_has_no_sample(self):
        batch = make_batch(self.account)

        response = self.client.get(reverse("imports:sample", args=[batch.pk]))

        self.assertEqual(response.status_code, 404)


class BatchPagesTests(ImportTestCase):
    def test_list_shows_batches(self):
        make_batch(self.account)

        response = self.client.get(reverse("imports:list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "mt5.csv")

    def test_list_is_empty_without_batches(self):
        response = self.client.get(reverse("imports:list"))

        self.assertContains(response, "No import batches yet")

    def test_detail_shows_file_and_status(self):
        batch = make_batch(self.account)

        response = self.client.get(reverse("imports:detail", args=[batch.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "mt5.csv")
        self.assertContains(response, "Pending")

    def test_detail_shows_failed_errors(self):
        batch = make_batch(
            self.account,
            status=ImportBatch.Status.FAILED,
            errors=["The uploaded file is empty."],
        )

        response = self.client.get(reverse("imports:detail", args=[batch.pk]))

        self.assertContains(response, "The uploaded file is empty.")
