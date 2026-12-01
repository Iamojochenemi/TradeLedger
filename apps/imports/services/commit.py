"""Atomic commit of a reconciled deals import.

Everything a batch creates is written in one transaction: either every selected
position group becomes a trade with its executions, or nothing is written and the
batch is marked failed. Re-importing an already committed file creates nothing
because duplicate deal tickets are skipped before grouping.

The timeframe is supplied per import because MT5 deal exports do not carry one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Sequence

from django.db import transaction

from apps.imports.models import ImportBatch
from apps.imports.services.reconciliation import build_preview
from apps.journal.models import Trade
from apps.journal.services.executions import create_execution
from apps.journal.services.trades import create_trade

COMMITTABLE_STATUSES = (ImportBatch.Status.PARSED, ImportBatch.Status.PREVIEWED)


class CommitError(Exception):
    """A commit that was refused before writing, with a user-facing message."""

    def __init__(self, message: str, errors: Sequence[str] = ()):
        self.errors = list(errors)
        super().__init__(message)


@dataclass
class CommitResult:
    trades_created: int = 0
    executions_created: int = 0
    duplicates_skipped: int = 0
    warnings: List[str] = field(default_factory=list)


def commit_preview(
    *,
    batch: ImportBatch,
    timeframe: str,
    excluded_keys: Sequence[str] = (),
) -> CommitResult:
    """Create trades and executions for the selected groups of a parsed batch."""
    if batch.status not in COMMITTABLE_STATUSES:
        raise CommitError(
            "This batch is not ready to commit. Parse it again or start a new "
            "import."
        )

    if timeframe not in Trade.Timeframe.values:
        raise CommitError("Choose the timeframe for this import.")

    preview = build_preview(batch, excluded_keys)
    if preview.error:
        raise CommitError(preview.error)

    duplicate_only = bool(preview.valid_records) and (
        preview.duplicate_records == preview.valid_records
    )
    if preview.nothing_selected and not duplicate_only:
        raise CommitError(
            "No position groups are selected for commit. Include at least one "
            "group or cancel the import."
        )

    warnings = list(preview.warnings)
    for key in sorted(excluded_keys):
        warnings.append(f"Excluded from this commit: {key}.")

    result = CommitResult(
        trades_created=preview.trades_expected,
        executions_created=preview.executions_expected,
        duplicates_skipped=preview.duplicate_records,
        warnings=warnings,
    )

    try:
        with transaction.atomic():
            locked = ImportBatch.objects.select_for_update().get(pk=batch.pk)
            if locked.status not in COMMITTABLE_STATUSES:
                raise CommitError(
                    "This batch changed while it was being committed. Reload "
                    "the import and try again."
                )

            for group_preview in preview.executable_groups:
                group = group_preview.group
                trade = create_trade(
                    account=locked.account,
                    symbol=group.symbol,
                    direction=group.direction,
                    timeframe=timeframe,
                    source=Trade.Source.IMPORTED,
                )
                for deal in group.deals:
                    create_execution(
                        trade=trade,
                        deal_direction=deal.direction,
                        entry_classification=deal.classification,
                        price=deal.price,
                        volume=deal.volume,
                        executed_at=deal.executed_at,
                        commission=deal.commission,
                        swap=deal.swap,
                        profit=deal.profit,
                        external_deal_ticket=deal.ticket,
                        external_order_ticket=deal.order_ticket,
                        external_position_id=deal.position_id,
                        import_batch=locked,
                        raw_source_data=deal.raw_data(),
                    )

            locked.status = ImportBatch.Status.COMMITTED
            locked.records_processed = preview.records_detected
            locked.trades_created = result.trades_created
            locked.executions_created = result.executions_created
            locked.duplicates_skipped = result.duplicates_skipped
            locked.failed_records = (
                preview.invalid_records
                + sum(
                    group_preview.group.deal_count
                    for group_preview in preview.unsupported_groups
                )
            )
            locked.errors = []
            locked.warnings = warnings
            locked.save()
    except CommitError:
        raise
    except Exception as exc:
        ImportBatch.objects.filter(pk=batch.pk).update(
            status=ImportBatch.Status.FAILED,
            errors=[f"{exc.__class__.__name__}: {exc}"],
            warnings=warnings,
        )
        batch.refresh_from_db()
        raise CommitError(
            "The import failed and was rolled back. No trades or executions were "
            "created.",
            errors=[str(exc)],
        ) from exc

    return result
