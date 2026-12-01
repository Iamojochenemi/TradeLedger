import hashlib

from django.contrib import messages
from django.core.files.base import ContentFile
from django.http import HttpResponse, HttpResponseNotFound
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView

from apps.accounts.models import TradingAccount
from apps.imports.forms import ImportUploadForm
from apps.imports.models import ImportBatch
from apps.imports.services.commit import CommitError, commit_preview
from apps.imports.services.parsing import (
    EmptyFile,
    TruncatedFile,
    UnreadableFile,
    probe_bytes,
)
from apps.imports.services.reconciliation import build_preview
from apps.imports.services.staging import render_sample_csv, stage_parsed_rows
from apps.journal.models import Trade

PARSERS = [
    ("", "Auto-detect"),
    ("mt5_deals", "MT5 deals history export"),
    ("mt5_orders", "MT5 orders history export"),
]

PARSABLE_STATUSES = (
    ImportBatch.Status.PENDING,
    ImportBatch.Status.PARSED,
    ImportBatch.Status.PREVIEWED,
    ImportBatch.Status.FAILED,
)

PREVIEWABLE_STATUSES = (
    ImportBatch.Status.PARSED,
    ImportBatch.Status.PREVIEWED,
)

SAMPLE_STATUSES = (
    ImportBatch.Status.PARSED,
    ImportBatch.Status.PREVIEWED,
    ImportBatch.Status.COMMITTED,
)


class ImportListView(ListView):
    model = ImportBatch
    template_name = "imports/list.html"
    context_object_name = "batches"
    paginate_by = 25

    def get_queryset(self):
        return ImportBatch.objects.select_related("account").order_by(
            "-created_at", "-id"
        )


class ImportBatchDetailView(DetailView):
    model = ImportBatch
    template_name = "imports/detail.html"
    context_object_name = "batch"
    pk_url_kwarg = "batch_pk"

    def get_queryset(self):
        return ImportBatch.objects.select_related("account")


def upload_import(request):
    has_accounts = TradingAccount.objects.exists()

    if request.method == "POST":
        form = ImportUploadForm(request.POST, request.FILES)
        if not has_accounts:
            messages.error(
                request, "Create a trading account before importing history."
            )
        elif form.is_valid():
            return _handle_upload(request, form)
        else:
            messages.error(request, "Please fix the upload errors below.")
        return render(
            request,
            "imports/upload.html",
            {"form": form, "has_accounts": has_accounts},
        )

    return render(
        request,
        "imports/upload.html",
        {"form": ImportUploadForm(), "has_accounts": has_accounts},
    )


def _handle_upload(request, form):
    uploaded = form.cleaned_data["file"]
    account = form.cleaned_data["account"]
    filename = uploaded.name or "unknown.csv"
    raw = uploaded.read()

    batch = _create_batch(account, filename, raw)

    try:
        read_result = probe_bytes(raw)
    except (EmptyFile, TruncatedFile, UnreadableFile) as exc:
        batch.status = ImportBatch.Status.FAILED
        batch.errors = [str(exc)]
        batch.save(update_fields=["status", "errors"])
        messages.error(request, f"Could not read the file: {exc}")
        return render(request, "imports/upload_failed.html", {"batch": batch})

    batch.total_rows = len(read_result.rows)
    batch.encoding = read_result.encoding
    batch.header_preview = _header_preview(read_result.header)
    batch.save(update_fields=["total_rows", "encoding", "header_preview"])

    messages.success(
        request,
        "File uploaded. Detected {} header columns and {} data rows.".format(
            len(read_result.header), len(read_result.rows)
        ),
    )
    return redirect("imports:parse", batch_pk=batch.pk)


def _create_batch(account, filename, raw):
    batch = ImportBatch(
        account=account,
        original_filename=filename,
        stored_file=ContentFile(raw, name=filename),
        checksum=hashlib.sha256(raw).hexdigest(),
    )
    batch.full_clean()
    batch.save()
    return batch


def _header_preview(header):
    preview = ", ".join(header[:12])
    if len(header) > 12:
        preview += " ..."
    return preview


def parse_import_batch(request, batch_pk):
    batch = get_object_or_404(
        ImportBatch.objects.select_related("account"), pk=batch_pk
    )

    if batch.status not in PARSABLE_STATUSES:
        messages.error(request, "This batch cannot be parsed in its current state.")
        return redirect("imports:detail", batch_pk=batch.pk)

    if request.method == "POST":
        selected_parser = request.POST.get("parser", "").strip() or None
        auto_skip_empty = request.POST.get("auto_skip_empty") == "on"
        auto_skip_duplicates = request.POST.get("auto_skip_duplicates") == "on"

        result = stage_parsed_rows(
            batch=batch,
            parser_hint=selected_parser,
            auto_skip_empty=auto_skip_empty,
            auto_skip_duplicates=auto_skip_duplicates,
        )

        batch.auto_skip_empty_rows = auto_skip_empty
        batch.auto_skip_duplicate_rows = auto_skip_duplicates

        if result.error:
            batch.status = ImportBatch.Status.FAILED
            batch.errors = [result.error]
            batch.save(
                update_fields=[
                    "status",
                    "errors",
                    "auto_skip_empty_rows",
                    "auto_skip_duplicate_rows",
                ]
            )
            messages.error(request, result.error)
            return redirect("imports:detail", batch_pk=batch.pk)

        batch.parser_identifier = result.parser_identifier
        batch.parser_version = result.parser_version
        batch.total_rows = result.total_rows
        batch.rows_parsed = result.rows_parsed
        batch.rows_failed = result.rows_failed
        batch.first_sample_row = result.first_sample_row or {}
        batch.warnings = result.warnings

        if not result.rows_parsed:
            batch.status = ImportBatch.Status.FAILED
            batch.errors = [
                "No rows could be parsed. Check the selected parser and the file, "
                "then parse again."
            ]
            batch.save()
            messages.error(request, batch.errors[0])
            return redirect("imports:detail", batch_pk=batch.pk)

        batch.status = ImportBatch.Status.PARSED
        batch.errors = []
        batch.save()

        messages.success(
            request,
            "Parsed {} of {} rows. {} rows could not be parsed.".format(
                result.rows_parsed, result.total_rows, result.rows_failed
            ),
        )
        return redirect("imports:detail", batch_pk=batch.pk)

    return render(
        request,
        "imports/parse.html",
        {
            "batch": batch,
            "sample_csv": render_sample_csv(batch),
            "parsers": PARSERS,
        },
    )


def download_parse_sample(request, batch_pk):
    batch = get_object_or_404(ImportBatch.objects.all(), pk=batch_pk)

    if batch.status not in SAMPLE_STATUSES:
        return HttpResponseNotFound("No parsed sample is available for this batch.")

    sample_csv = render_sample_csv(batch)
    if sample_csv is None:
        return HttpResponseNotFound(
            "The parsed sample could not be rebuilt from the retained file."
        )

    response = HttpResponse(sample_csv, content_type="text/csv; charset=utf-8")
    filename = f"parsed_sample_{batch.pk}.csv"
    response["Content-Disposition"] = (
        "attachment; filename*=utf-8''" + filename.replace("'", "%27")
    )
    return response


def preview_import_batch(request, batch_pk):
    batch = get_object_or_404(
        ImportBatch.objects.select_related("account"), pk=batch_pk
    )

    if batch.status not in PREVIEWABLE_STATUSES:
        messages.error(
            request, "Parse this batch before previewing a commit."
        )
        return redirect("imports:detail", batch_pk=batch.pk)

    preview = build_preview(batch)

    if not preview.error and batch.status == ImportBatch.Status.PARSED:
        batch.status = ImportBatch.Status.PREVIEWED
        batch.save(update_fields=["status"])

    return render(
        request,
        "imports/preview.html",
        {
            "batch": batch,
            "preview": preview,
            "timeframes": Trade.Timeframe.choices,
        },
    )


@require_POST
def commit_import_batch(request, batch_pk):
    batch = get_object_or_404(
        ImportBatch.objects.select_related("account"), pk=batch_pk
    )

    if batch.status not in PREVIEWABLE_STATUSES:
        messages.error(request, "This batch cannot be committed in its current state.")
        return redirect("imports:detail", batch_pk=batch.pk)

    try:
        result = commit_preview(
            batch=batch,
            timeframe=request.POST.get("timeframe", "").strip(),
            excluded_keys=request.POST.getlist("exclude"),
        )
    except CommitError as exc:
        messages.error(request, str(exc))
        for error in exc.errors:
            messages.error(request, error)
        batch.refresh_from_db()
        if batch.status in PREVIEWABLE_STATUSES:
            return redirect("imports:preview", batch_pk=batch.pk)
        return redirect("imports:detail", batch_pk=batch.pk)

    messages.success(
        request,
        "Committed {} trade(s) with {} execution(s); {} duplicate deal(s) "
        "skipped.".format(
            result.trades_created,
            result.executions_created,
            result.duplicates_skipped,
        ),
    )
    return redirect("imports:detail", batch_pk=batch.pk)
