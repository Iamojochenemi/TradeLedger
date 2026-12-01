"""Trade attachment service and view tests: validation, storage and deletion."""

import base64
import os
import shutil
import tempfile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.journal.models import MAX_ATTACHMENT_BYTES, TradeAttachment
from apps.journal.services import (
    create_trade_attachment,
    delete_trade_attachment,
    sniff_image_type,
)
from apps.journal.tests.factories import create_account, create_trade

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGA"
    "hKmMIQAAAABJRU5ErkJggg=="
)
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + b"\x00" * 32
GIF_BYTES = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!" + b"\x00" * 32
WEBP_BYTES = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32


def upload(name="chart.png", content=PNG_BYTES, content_type="image/png"):
    return SimpleUploadedFile(name, content, content_type=content_type)


class AttachmentTestBase(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix="tl-test-media-")
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=self.media_root)
        override.enable()
        self.addCleanup(override.disable)
        self.trade = create_trade(account=create_account())

    def stored_files(self):
        found = []
        for root, _dirs, files in os.walk(self.media_root):
            for name in files:
                found.append(os.path.join(root, name))
        return found


class SniffTests(TestCase):
    def test_detects_the_four_supported_formats(self):
        self.assertEqual(sniff_image_type(PNG_BYTES), "image/png")
        self.assertEqual(sniff_image_type(JPEG_BYTES), "image/jpeg")
        self.assertEqual(sniff_image_type(GIF_BYTES), "image/gif")
        self.assertEqual(sniff_image_type(WEBP_BYTES), "image/webp")

    def test_rejects_other_content(self):
        self.assertIsNone(sniff_image_type(b"<html>not an image</html>"))
        self.assertIsNone(sniff_image_type(b"MZ\x90\x00"))
        self.assertIsNone(sniff_image_type(b"RIFF0000WAVE"))


class AttachmentServiceTests(AttachmentTestBase):
    def test_png_is_stored_with_detected_type_and_checksum(self):
        attachment = create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.BEFORE, caption="Daily bias"
        )
        attachment.refresh_from_db()
        self.assertEqual(attachment.content_type, "image/png")
        self.assertEqual(attachment.file_size, len(PNG_BYTES))
        self.assertEqual(len(attachment.checksum), 64)
        self.assertEqual(attachment.caption, "Daily bias")
        self.assertTrue(attachment.file.name.startswith("attachments/"))
        self.assertTrue(attachment.file.name.endswith(".png"))
        self.assertTrue(attachment.file.storage.exists(attachment.file.name))

    def test_all_supported_types_are_accepted(self):
        cases = [
            ("a.png", PNG_BYTES, "image/png"),
            ("b.jpg", JPEG_BYTES, "image/jpeg"),
            ("c.gif", GIF_BYTES, "image/gif"),
            ("d.webp", WEBP_BYTES, "image/webp"),
        ]
        for name, content, expected in cases:
            attachment = create_trade_attachment(
                self.trade, upload(name, content), stage=TradeAttachment.Stage.DURING
            )
            self.assertEqual(attachment.content_type, expected)

    def test_detected_type_wins_over_the_browser_type(self):
        attachment = create_trade_attachment(
            self.trade,
            upload("chart.png", PNG_BYTES, "text/html"),
            stage=TradeAttachment.Stage.BEFORE,
        )
        self.assertEqual(attachment.content_type, "image/png")

    def test_html_disguised_as_png_is_rejected(self):
        self.assertEqual(self.stored_files(), [])
        with self.assertRaises(ValidationError) as caught:
            create_trade_attachment(
                self.trade,
                upload("chart.png", b"<html>nope</html>", "image/png"),
                stage=TradeAttachment.Stage.BEFORE,
            )
        self.assertIn("file", caught.exception.message_dict)
        self.assertEqual(TradeAttachment.objects.count(), 0)
        self.assertEqual(self.stored_files(), [])

    def test_user_filename_never_reaches_the_storage_path(self):
        attachment = create_trade_attachment(
            self.trade,
            upload("../../etc/evil.png"),
            stage=TradeAttachment.Stage.AFTER,
        )
        self.assertEqual(attachment.original_filename, "evil.png")
        self.assertNotIn("..", attachment.file.name)
        self.assertNotIn("evil", attachment.file.name)

    def test_oversized_image_is_rejected_before_storage(self):
        oversized = PNG_BYTES + b"\x00" * (MAX_ATTACHMENT_BYTES + 1 - len(PNG_BYTES))
        with self.assertRaises(ValidationError) as caught:
            create_trade_attachment(
                self.trade,
                upload("big.png", oversized),
                stage=TradeAttachment.Stage.BEFORE,
            )
        self.assertIn("10 MiB", caught.exception.message_dict["file"][0])
        self.assertEqual(TradeAttachment.objects.count(), 0)
        self.assertEqual(self.stored_files(), [])

    def test_empty_file_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_trade_attachment(
                self.trade,
                upload("empty.png", b""),
                stage=TradeAttachment.Stage.BEFORE,
            )

    def test_invalid_stage_is_rejected(self):
        with self.assertRaises(ValidationError):
            create_trade_attachment(
                self.trade, upload(), stage="SOMETIME"
            )

    def test_deletion_removes_row_and_file(self):
        attachment = create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.BEFORE
        )
        path = attachment.file.path
        self.assertTrue(os.path.exists(path))

        with self.captureOnCommitCallbacks(execute=True):
            delete_trade_attachment(attachment)

        self.assertEqual(TradeAttachment.objects.count(), 0)
        self.assertFalse(os.path.exists(path))

    def test_deletion_tolerates_an_already_missing_file(self):
        attachment = create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.BEFORE
        )
        attachment.file.storage.delete(attachment.file.name)

        with self.captureOnCommitCallbacks(execute=True):
            delete_trade_attachment(attachment)

        self.assertEqual(TradeAttachment.objects.count(), 0)


class AttachmentViewTests(AttachmentTestBase):
    def detail_url(self):
        return reverse("trades:trade_detail", args=[self.trade.pk])

    def test_upload_form_is_available(self):
        response = self.client.get(
            reverse("trades:attachment_create", args=[self.trade.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Attach an image")

    def test_valid_upload_appears_on_the_trade(self):
        response = self.client.post(
            reverse("trades:attachment_create", args=[self.trade.pk]),
            {
                "stage": TradeAttachment.Stage.DURING,
                "caption": "Retest hold",
                "file": upload(),
            },
            follow=True,
        )
        self.assertContains(response, "Image attached.")
        self.assertContains(response, "/media/attachments/")
        self.assertContains(response, "Retest hold")
        self.assertContains(response, "During")

        attachment = self.trade.attachments.get()
        self.assertEqual(attachment.stage, TradeAttachment.Stage.DURING)

    def test_disguised_file_is_refused_with_no_file_written(self):
        response = self.client.post(
            reverse("trades:attachment_create", args=[self.trade.pk]),
            {
                "stage": TradeAttachment.Stage.BEFORE,
                "file": upload("chart.png", b"<html>not an image</html>"),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Only PNG, JPEG, GIF and WebP images are supported.")
        self.assertEqual(TradeAttachment.objects.count(), 0)
        self.assertEqual(self.stored_files(), [])

    def test_stages_are_shown_in_order(self):
        create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.AFTER, caption="Exit"
        )
        create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.BEFORE, caption="Plan"
        )

        response = self.client.get(self.detail_url())
        content = response.content.decode()
        self.assertLess(content.index("Before"), content.index("After"))
        self.assertLess(content.index("Plan"), content.index("Exit"))

    def test_delete_page_and_deletion(self):
        attachment = create_trade_attachment(
            self.trade, upload(), stage=TradeAttachment.Stage.BEFORE, caption="Plan"
        )
        url = reverse(
            "trades:attachment_delete", args=[self.trade.pk, attachment.pk]
        )
        path = attachment.file.path

        response = self.client.get(url)
        self.assertContains(response, "Delete this image?")
        self.assertContains(response, "Plan")

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, follow=True)
        self.assertContains(response, "Attachment deleted.")
        self.assertFalse(TradeAttachment.objects.filter(pk=attachment.pk).exists())
        self.assertFalse(os.path.exists(path))

    def test_unknown_attachment_is_404(self):
        response = self.client.get(
            reverse("trades:attachment_delete", args=[self.trade.pk, 9999])
        )
        self.assertEqual(response.status_code, 404)
