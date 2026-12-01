"""Trade attachment services: image validation, storage and safe deletion.

The browser's MIME type is never trusted. The uploaded bytes are read once (with
a hard cap before reading past the limit), the format is detected from the file
signature, and the stored filename is a UUID whose extension comes from the
detected type. No part of the user-supplied name reaches the storage path.

Deletion is row-first and file-after-commit, and a file that is already missing
is not an error: the database row is the record of truth.
"""

import hashlib

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction

from apps.journal.models import (
    ATTACHMENT_EXTENSIONS,
    MAX_ATTACHMENT_BYTES,
    TradeAttachment,
)

MAX_ATTACHMENT_LABEL = "10 MiB"
ALLOWED_LABEL = "PNG, JPEG, GIF and WebP images"


def sniff_image_type(data):
    """Detect a supported image format from its leading bytes, or ``None``."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _read_upload(uploaded_file):
    """Read the upload once, enforcing the size cap before buffering more."""
    if uploaded_file is None:
        raise ValidationError({"file": "Choose an image to upload."})

    declared_size = getattr(uploaded_file, "size", None)
    if declared_size is not None and declared_size > MAX_ATTACHMENT_BYTES:
        raise ValidationError(
            {"file": f"Images may not exceed {MAX_ATTACHMENT_LABEL}."}
        )

    data = uploaded_file.read(MAX_ATTACHMENT_BYTES + 1)
    if not data:
        raise ValidationError({"file": "The uploaded file is empty."})
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValidationError(
            {"file": f"Images may not exceed {MAX_ATTACHMENT_LABEL}."}
        )
    return data


def safe_original_filename(name):
    """Return a basename safe to display, without directories or control chars."""
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = "".join(char for char in name if char.isprintable()).strip()
    return name[:255] or "image"


def create_trade_attachment(
    trade,
    uploaded_file,
    *,
    stage,
    caption="",
    sort_order=0,
):
    """Validate an uploaded image and store it against a trade."""
    if stage not in TradeAttachment.Stage.values:
        raise ValidationError({"stage": "Choose before, during or after."})

    data = _read_upload(uploaded_file)
    content_type = sniff_image_type(data)
    if content_type is None:
        raise ValidationError(
            {"file": f"Only {ALLOWED_LABEL} are supported."}
        )
    if content_type not in ATTACHMENT_EXTENSIONS:
        raise ValidationError({"file": f"Only {ALLOWED_LABEL} are supported."})

    attachment = TradeAttachment(
        trade=trade,
        stage=stage,
        original_filename=safe_original_filename(uploaded_file.name),
        content_type=content_type,
        file_size=len(data),
        checksum=hashlib.sha256(data).hexdigest(),
        caption=(caption or "").strip(),
        sort_order=sort_order,
    )
    # ``upload_to`` builds the name (UUID + extension from the detected type);
    # the placeholder name passed here is deliberately ignored by it.
    attachment.file.save("upload", ContentFile(data), save=False)

    try:
        with transaction.atomic():
            attachment.full_clean()
            attachment.save()
    except Exception:
        # Never leave a file behind when the row was not written.
        attachment.file.delete(save=False)
        raise
    return attachment


def delete_trade_attachment(attachment):
    """Delete the row, then the file once the transaction commits."""
    storage = attachment.file.storage
    name = attachment.file.name

    with transaction.atomic():
        attachment.delete()
        if name:

            def remove_file():
                try:
                    storage.delete(name)
                except FileNotFoundError:
                    # Already gone: the row was the record of truth.
                    pass

            transaction.on_commit(remove_file)


def attachment_groups(trade):
    """Attachments grouped in stage order, each group sorted for display."""
    grouped = {stage: [] for stage in TradeAttachment.Stage.values}
    for attachment in trade.attachments.order_by("sort_order", "created_at", "id"):
        grouped.setdefault(attachment.stage, []).append(attachment)
    return [
        (label, grouped[value])
        for value, label in TradeAttachment.Stage.choices
        if grouped.get(value)
    ]
