"""Stage 6 parsing: read a retained import file and report what a parser understood.

Nothing here creates trades, executions or financial records. The parse result is
recomputed from the retained file on demand, so a redirect never loses it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, List, Optional

from apps.imports.models import ImportBatch
from apps.imports.services.parsing import (
    EmptyFile,
    ReadResult,
    ReadRow,
    TruncatedFile,
    UnreadableFile,
    probe_uploaded_file,
)
from apps.imports.services.parsers import get_registry
from apps.imports.services.timezones import BrokerTimezoneError, resolve_broker_timezone

SAMPLE_LIMIT = 25
WARNING_LIMIT = 100


@dataclass
class StageResult:
    rows_parsed: int = 0
    rows_failed: int = 0
    total_rows: int = 0
    warnings: List[str] = field(default_factory=list)
    first_sample_row: Optional[Dict[str, Any]] = None
    parser_identifier: str = ""
    parser_version: str = ""
    error: Optional[str] = None


def read_batch(batch: ImportBatch) -> ReadResult:
    """Read the batch's retained file, raising the parsing IO exceptions."""
    if not batch.stored_file:
        raise EmptyFile("The retained import file is missing.")
    with batch.stored_file.open("rb") as handle:
        return probe_uploaded_file(handle)


def stage_parsed_rows(
    *,
    batch: ImportBatch,
    parser_hint: Optional[str] = None,
    auto_skip_empty: bool = False,
    auto_skip_duplicates: bool = False,
) -> StageResult:
    """Parse every row of the retained file and report counts and a sample."""
    try:
        read_result = read_batch(batch)
    except (EmptyFile, TruncatedFile, UnreadableFile) as exc:
        return StageResult(error=str(exc))

    try:
        tz = resolve_broker_timezone(batch.account)
    except BrokerTimezoneError as exc:
        return StageResult(error=str(exc))

    registry = get_registry()
    parser = registry.lookup(read_result.header, hint=parser_hint)
    if parser is None:
        return StageResult(
            total_rows=len(read_result.rows),
            error=registry.explain(read_result.header, hint=parser_hint),
        )

    rows_parsed = 0
    rows_failed = 0
    warnings: List[str] = []
    first_sample_row: Optional[Dict[str, Any]] = None
    seen_rows: set = set()

    for row in read_result.rows:
        if auto_skip_empty and _is_empty_row(row):
            rows_failed += 1
            continue

        outcome = parser.parse_row(row, read_result.header, tz=tz)
        if outcome is None:
            rows_failed += 1
            continue

        if auto_skip_duplicates:
            signature = parser.row_identity(outcome)
            if signature in seen_rows:
                rows_failed += 1
                continue
            seen_rows.add(signature)

        rows_parsed += 1
        warnings.extend(outcome.warnings)

        if first_sample_row is None:
            first_sample_row = _json_safe(outcome.fields)

    return StageResult(
        rows_parsed=rows_parsed,
        rows_failed=rows_failed,
        total_rows=len(read_result.rows),
        warnings=warnings[:WARNING_LIMIT],
        first_sample_row=first_sample_row,
        parser_identifier=parser.name,
        parser_version=parser.version,
        error=None,
    )


def render_sample_csv(batch: ImportBatch) -> Optional[str]:
    """Re-parse the retained file and render staged rows as CSV, or None."""
    if batch.status not in (
        ImportBatch.Status.PARSED,
        ImportBatch.Status.PREVIEWED,
        ImportBatch.Status.COMMITTED,
    ):
        return None

    try:
        read_result = read_batch(batch)
        tz = resolve_broker_timezone(batch.account)
    except (EmptyFile, TruncatedFile, UnreadableFile, BrokerTimezoneError):
        return None

    registry = get_registry()
    parser = registry.lookup(read_result.header, hint=batch.parser_identifier or None)
    if parser is None:
        return None

    header = parser.field_header()
    lines: List[str] = [",".join(_csv_field(name) for name in header)]

    rendered = 0
    for row in read_result.rows:
        if rendered >= SAMPLE_LIMIT:
            break
        outcome = parser.parse_row(row, read_result.header, tz=tz)
        if outcome is None:
            continue
        lines.append(
            ",".join(
                _csv_field(_render_value(outcome.fields.get(name, "")))
                for name in header
            )
        )
        rendered += 1

    return "\n".join(lines) + "\n"


def _is_empty_row(row: ReadRow) -> bool:
    return all(value == "" for value in row.raw)


def _json_safe(fields: Dict[str, Any]) -> Dict[str, Any]:
    return {name: _render_value(value) for name, value in fields.items()}


def _render_value(value: Any) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    if value is None:
        return ""
    return str(value)


def _csv_field(value: str) -> str:
    value = value.replace('"', '""')
    if any(ch in value for ch in (",", '"', "\n")):
        return '"' + value + '"'
    return value
