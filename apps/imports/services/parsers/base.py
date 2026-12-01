from __future__ import annotations

from dataclasses import dataclass, field
from datetime import tzinfo
from typing import Any, Dict, List, Optional, Sequence

from apps.imports.services.parsing import ReadRow
from apps.imports.services.parsing import normalise_headers as _normalise_headers

# Kept importable from this module; there is one implementation, in parsing.py.
normalise_headers = _normalise_headers


@dataclass
class ParseOutcome:
    fields: Dict[str, Any]
    warnings: Sequence[str] = field(default_factory=tuple)


class BaseParser:
    """A format-aware parser that maps CSV columns to a common staged-record shape.

    Subclasses describe one supported export format. They recognise their own
    headers, map columns, validate what they can and produce ParseOutcome objects
    or None for rows they cannot interpret.
    """

    name: str = ""
    version: str = ""
    header_patterns: List[List[str]] = []
    required_headers: List[str] = []
    # Columns that mark a file as belonging to this format, used for diagnostics.
    identifying_headers: List[str] = []
    field_names: List[str] = []

    def recognises(self, headers: Sequence[str]) -> bool:
        normalised = set(normalise_headers(headers))
        return any(
            set(pattern).issubset(normalised) for pattern in self.header_patterns
        )

    def missing_headers(self, headers: Sequence[str]) -> List[str]:
        normalised = set(normalise_headers(headers))
        return [name for name in self.required_headers if name not in normalised]

    def parse_row(
        self,
        row: ReadRow,
        headers: Sequence[str],
        *,
        tz: tzinfo,
    ) -> Optional[ParseOutcome]:
        raise NotImplementedError

    def row_identity(self, outcome: ParseOutcome) -> tuple:
        """Fields that identify a repeated row for the duplicate-skip option."""
        return tuple(
            str(value) for _, value in sorted(outcome.fields.items())
        )

    def field_header(self) -> List[str]:
        """Staged-record fields this parser can produce, in output order."""
        return list(self.field_names)


class ParserRegistry:
    """Look up the parser whose header patterns match, optionally narrowed to a hint."""

    def __init__(self):
        self._entries: List[type[BaseParser]] = []

    def register(self, parser_cls: type[BaseParser]) -> type[BaseParser]:
        self._entries.append(parser_cls)
        return parser_cls

    def get(self, name: str) -> Optional[type[BaseParser]]:
        for entry in self._entries:
            if entry.name == name:
                return entry
        return None

    def lookup(
        self,
        headers: Sequence[str],
        *,
        hint: Optional[str] = None,
    ) -> Optional[BaseParser]:
        for entry in self._entries:
            if hint and entry.name != hint:
                continue
            parser = entry()
            if parser.recognises(headers):
                return parser
        return None

    def explain(
        self,
        headers: Sequence[str],
        *,
        hint: Optional[str] = None,
    ) -> str:
        """Explain why no parser matched, using the format the file resembles."""
        normalised = set(normalise_headers(headers))
        candidates: List[type[BaseParser]] = []
        if hint:
            entry = self.get(hint)
            if entry is not None:
                candidates.append(entry)
        else:
            candidates = [
                entry
                for entry in self._entries
                if any(name in normalised for name in entry.identifying_headers)
            ]
            if not candidates and len(self._entries) == 1:
                candidates = list(self._entries)

        for entry in candidates:
            missing = entry().missing_headers(headers)
            if missing:
                return "Required column(s) missing: " + ", ".join(missing) + "."
        if candidates:
            return "The selected parser does not match this file's columns."
        return (
            "Could not identify a supported parser for this file. "
            "Choose a parser from the list and try again, or use a different export."
        )


class FieldMap:
    """Map normalised column names to staged-record field names.

    When several source columns map to one target (for example close/bid/ask),
    the first source present in the mapping wins.
    """

    def __init__(self, mapping: Dict[str, str], *, required: Sequence[str] = ()):
        self._mapping = {k.lower().strip(): v for k, v in mapping.items()}
        self._required = {r.lower().strip() for r in required}

    def apply(self, row: ReadRow, *, headers: Sequence[str]) -> Dict[str, Any]:
        normalised = normalise_headers(headers)
        positions = {name: idx for idx, name in enumerate(normalised)}
        out: Dict[str, Any] = {}
        missing: List[str] = []
        for source, target in self._mapping.items():
            idx = positions.get(source)
            if idx is None:
                continue
            if target not in out:
                out[target] = _row_get(row, idx)
        for name in self._required:
            if name not in positions:
                missing.append(name)
        if missing:
            raise _MissingColumns(missing)
        return out


class _MissingColumns(ValueError):
    def __init__(self, missing: List[str]):
        super().__init__(
            "Required column(s) not found: " + ", ".join(sorted(set(missing)))
        )
        self.missing = missing


def _row_get(row: ReadRow, index: int) -> str:
    if index < 0 or index >= len(row.raw):
        return ""
    return row.raw[index]
