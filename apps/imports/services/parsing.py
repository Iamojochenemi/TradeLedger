"""Import file reading and CSV structure detection.

This is the shared IO layer for the import parsers. It knows how to read an
uploaded file in chunks, probe its structure without committing to a format,
present normalised rows and columns to a format-specific parser that decides
what the columns mean, and give diagnostics that the UI can render.

No financial interpretation lives here. A row that this module can read but a
parser cannot understand is returned as an unrecognised row, not as a financial
execution or as an error.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from io import StringIO
from typing import List, Optional, Sequence
from datetime import datetime

from django.core.files.uploadedfile import UploadedFile

MAX_ATTEMPT_BYTES = 2 * 1024 * 1024
SNIFF_BYTES = 2048
NEWLINE_NORMALISED = "\n"
BOM_UTF8 = "\ufeff"

EMPTY_ROW = re.compile(r"^\s*$")


@dataclass(frozen=True)
class ReadResult:
    """What we could read from an uploaded file without interpreting it."""

    dialect: Dialect
    header: List[str]
    rows: List[ReadRow]
    encoding: str
    first_bytes_signature: bytes
    total_bytes_read: int
    reached_eof: bool
    size_hint: Optional[int]


@dataclass(frozen=True)
class ReadRow:
    """One normalised row as a list of raw strings."""

    raw: List[str]
    linenumber: int
    file_offset_bytes: int


class EmptyFile(Exception):
    """The uploaded file contained no parseable header line."""


class TruncatedFile(Exception):
    """We reached the byte cap before the file ended."""


class UnreadableFile(Exception):
    """The file could not be read as text under any tried encoding."""


class Dialect:
    """A detected or defaulted CSV dialect and field separator."""

    def __init__(
        self,
        *,
        separator: str,
        quote_char: str,
        double_quote: bool,
        skip_initial_space: bool,
        lineterminator: str,
        has_header: bool,
        encoding: str,
    ):
        self.separator = separator
        self.quote_char = quote_char
        self.double_quote = double_quote
        self.skip_initial_space = skip_initial_space
        self.lineterminator = lineterminator
        self.has_header = has_header
        self.encoding = encoding

    def registry_args(self) -> dict:
        return {
            "delimiter": self.separator,
            "quotechar": self.quote_char,
            "doublequote": self.double_quote,
            "skipinitialspace": self.skip_initial_space,
            "lineterminator": self.lineterminator,
        }


def _strip_bom(text: str) -> str:
    if text.startswith(BOM_UTF8):
        return text[len(BOM_UTF8) :]
    return text


def _normalise_field(value: str) -> str:
    return value.strip()


def _normalise_row(raw: List[str], linenumber: int, file_offset_bytes: int) -> ReadRow:
    cleaned: List[str] = [_normalise_field(v) for v in raw]
    return ReadRow(raw=cleaned, linenumber=linenumber, file_offset_bytes=file_offset_bytes)


def _split_rows(text: str, dialect: "Dialect", start_offset: int = 0):
    io = StringIO(text, newline="")
    csvreader = csv.reader(io, **dialect.registry_args())
    offset = start_offset
    for linenumber, raw in enumerate(csvreader, start=1):
        if raw is None:
            continue
        yield _normalise_row(raw, linenumber, offset)
        for part in raw:
            offset += len(part.encode("utf-8"))
        offset += len(raw) + 1


def _first_line(text: str, dialect: "Dialect") -> List[str]:
    """First non-empty row, so leading blank lines do not hide the header."""
    io = StringIO(text, newline="")
    csvreader = csv.reader(io, **dialect.registry_args())
    for linenumber, raw in enumerate(csvreader, start=1):
        if raw is None:
            continue
        cleaned = _normalise_row(raw, linenumber, 0).raw
        if any(cleaned):
            return cleaned
    return []


def _guess_dialect_from_sample(
    sample: str,
    *,
    known_separators=(",", ";", "\t", "|"),
):
    io = StringIO(sample, newline="")
    try:
        sniffer = csv.Sniffer()
        sniffer_result = sniffer.sniff(io.read(4096), known_separators)
    except csv.Error:
        sniffer_result = None

    if sniffer_result is not None:
        delimiter = sniffer_result.delimiter or ","
        quotechar = sniffer_result.quotechar or '"'
        doublequote = sniffer_result.doublequote
        skipinitialspace = getattr(sniffer_result, "skipinitialspace", False) or False
        lineterminator = sniffer_result.lineterminator or NEWLINE_NORMALISED
    else:
        delimiter = ","
        quotechar = '"'
        doublequote = True
        skipinitialspace = False
        lineterminator = NEWLINE_NORMALISED

    has_header = True
    encoding = "utf-8"
    return Dialect(
        separator=delimiter,
        quote_char=quotechar,
        double_quote=doublequote,
        skip_initial_space=skipinitialspace,
        lineterminator=lineterminator,
        has_header=has_header,
        encoding=encoding,
    )


def probe_uploaded_file(
    uploaded: UploadedFile,
    *,
    max_bytes: int = MAX_ATTEMPT_BYTES,
):
    """Read and structure-probe an uploaded CSV.

    Returns a ReadResult. Raises EmptyFile / TruncatedFile / UnreadableFile for
    conditions that prevent parsing from starting.
    """
    return probe_bytes(uploaded.read(max_bytes), max_bytes=max_bytes)


def probe_bytes(raw: bytes, *, max_bytes: int = MAX_ATTEMPT_BYTES):
    """Structure-probe already-read CSV bytes.

    Shared by uploads, which are probed before being retained, and by the
    retained file, which is re-read on later requests.
    """
    if not raw:
        raise EmptyFile("The uploaded file is empty.")
    if not raw.strip():
        raise EmptyFile("The uploaded file contains no content.")

    first_bytes_signature = raw[:SNIFF_BYTES] if len(raw) >= SNIFF_BYTES else raw

    size_hint: Optional[int]
    raw_size = len(raw)
    if raw_size < max_bytes:
        size_hint = raw_size
    else:
        size_hint = None

    text: Optional[str] = None
    encoding = "utf-8"
    dialect: Optional[Dialect] = None

    candidate_encodings = ["utf-8", "utf-8-sig", "cp1252", "latin-1"]
    for enc in candidate_encodings:
        try:
            candidate_text = raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue

        if enc == "utf-8-sig":
            candidate_text = _strip_bom(candidate_text)

        if not candidate_text or EMPTY_ROW.match(candidate_text[:256]):
            continue

        if "\ufeff" in candidate_text[:64]:
            candidate_text = _strip_bom(candidate_text)

        candidate_dialect = _guess_dialect_from_sample(candidate_text[:8192])

        header = _first_line(candidate_text, candidate_dialect)
        if not header:
            continue

        any_nonempty = any(len(h) for h in header)
        if not any_nonempty:
            continue

        dialect = candidate_dialect
        text = candidate_text
        encoding = enc
        break

    if text is None:
        raise UnreadableFile(
            "The file could not be decoded as text under any supported encoding."
        )

    if not text.strip():
        raise EmptyFile("The file contains no content after decoding.")

    assert dialect is not None
    rows = list(_split_rows(text, dialect))
    while rows and not any(rows[0].raw):
        rows.pop(0)
    if not rows:
        raise EmptyFile("The file contains no parseable rows.")

    header = _first_line(text, dialect)
    if not header:
        raise EmptyFile("The headers row could not be read.")

    any_nonempty = any(len(h) for h in header)
    if not any_nonempty:
        raise EmptyFile("The headers row is empty.")

    if len(rows) == 1:
        data_rows: List[ReadRow] = []
        header = rows[0].raw
    else:
        data_rows = rows[1:]
        header = rows[0].raw

    total_bytes_read = len(raw)
    reached_eof = len(raw) < max_bytes

    if size_hint is not None:
        reached_eof = reached_eof and len(raw) >= size_hint

    if len(raw) >= max_bytes and size_hint is None:
        reached_eof = False

    return ReadResult(
        dialect=dialect,
        header=header,
        rows=data_rows,
        encoding=encoding,
        first_bytes_signature=first_bytes_signature,
        total_bytes_read=total_bytes_read,
        reached_eof=reached_eof,
        size_hint=size_hint,
    )


HEADER_SUFFIXES = ("date", "time", "comment", "1", "2", "3")


def _drop_suffix(value: str, suffix: str) -> str:
    """Return ``value`` without a trailing ``:suffix``, or "" if absent."""
    tail = ":" + suffix
    if value.endswith(tail):
        return value[: -len(tail)]
    return ""


def normalise_headers(headers: Sequence[str]) -> List[str]:
    """Lowercased, stripped header variants for matching against known columns.

    MT5 exports sometimes repeat columns as ``Time:Date`` / ``Comment:Comment``;
    those trailing qualifiers are removed. Callers may match against the result
    without worrying about a leading BOM, whitespace, case or qualifier.
    """
    out: List[str] = []
    for h in headers:
        h = _strip_bom(h or "").strip().lower()
        for suffix in HEADER_SUFFIXES:
            stripped = _drop_suffix(h, suffix)
            if stripped:
                h = stripped
                break
        out.append(h)
    return out
