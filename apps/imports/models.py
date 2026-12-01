"""Import audit persistence for TradeLedger.

The batch row is the audit trail for one CSV import attempt: the retained source
file, the parser that read it, what it produced and what it rejected. Parsing and
committing are implemented by services in later stages.

Stage 6 reads a retained file and reports what it could parse. It never creates
trades or executions; that is the Stage 7 commit workflow.
"""

from pathlib import Path
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models

from apps.accounts.models import TradingAccount

CHECKSUM_LENGTH = 64


def import_file_upload_path(instance, filename):
    """Store the retained CSV under a generated name, never a user path."""
    extension = Path(filename).suffix.lower()
    if extension != ".csv":
        extension = ".csv"
    return f"imports/{uuid4().hex}{extension}"


class ImportBatch(models.Model):
    """One import attempt, successful or not.

    ``status`` is the only state field. ``parser_identifier`` and
    ``parser_version`` are blank until a parser has actually run.
    """

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        PARSED = "PARSED", "Parsed"
        PREVIEWED = "PREVIEWED", "Previewed"
        COMMITTED = "COMMITTED", "Committed"
        FAILED = "FAILED", "Failed"
        ABANDONED = "ABANDONED", "Abandoned"

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "import batch"
        verbose_name_plural = "import batches"
        indexes = [
            models.Index(fields=["account", "-created_at"]),
            models.Index(fields=["status"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=[
                        "PENDING",
                        "PARSED",
                        "PREVIEWED",
                        "COMMITTED",
                        "FAILED",
                        "ABANDONED",
                    ]
                ),
                name="importbatch_status_valid",
            ),
        ]

    account = models.ForeignKey(
        TradingAccount,
        on_delete=models.PROTECT,
        related_name="import_batches",
    )
    original_filename = models.CharField(max_length=255)
    stored_file = models.FileField(upload_to=import_file_upload_path, max_length=255)
    checksum = models.CharField(max_length=CHECKSUM_LENGTH, db_index=True)
    parser_identifier = models.CharField(max_length=64, blank=True, default="")
    parser_version = models.CharField(max_length=16, blank=True, default="")
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
    )
    records_processed = models.PositiveIntegerField(default=0)
    executions_created = models.PositiveIntegerField(default=0)
    trades_created = models.PositiveIntegerField(default=0)
    duplicates_skipped = models.PositiveIntegerField(default=0)
    failed_records = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list, blank=True)
    warnings = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # What the file probe found. Persisted so later requests can describe the
    # file without reading it again.
    header_preview = models.TextField(blank=True, default="")
    encoding = models.CharField(max_length=32, blank=True, default="")
    total_rows = models.PositiveIntegerField(default=0)
    rows_parsed = models.PositiveIntegerField(default=0)
    rows_failed = models.PositiveIntegerField(default=0)
    first_sample_row = models.JSONField(default=dict, blank=True)
    auto_skip_empty_rows = models.BooleanField(default=False)
    auto_skip_duplicate_rows = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.original_filename} ({self.get_status_display()})"

    def clean(self):
        super().clean()
        self.original_filename = (self.original_filename or "").strip()
        errors = {}
        if not self.original_filename:
            errors["original_filename"] = "The original file name is required."
        if not self.checksum or len(self.checksum) != CHECKSUM_LENGTH:
            errors["checksum"] = "A SHA-256 checksum is required."
        if self.status not in self.Status.values:
            errors["status"] = "Choose a valid import status."
        if errors:
            raise ValidationError(errors)
