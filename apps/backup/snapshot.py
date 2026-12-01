"""Snapshot, validation and restore for a local TradeLedger install.

A snapshot is a directory:

    manifest.json      what was taken, when, and the hash of every file
    db.sqlite3         a consistent copy of the database
    media/attachments/ trade screenshots
    media/imports/     retained import files

The database is copied with SQLite's online backup API rather than a file copy,
so a snapshot taken while the development server is running is still consistent.
Nothing here writes to the live database: restore only runs after
``verify_snapshot`` reports no problems, and the caller takes a safety snapshot
first.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import django

FORMAT_VERSION = 1
MANIFEST_NAME = "manifest.json"
DATABASE_NAME = "db.sqlite3"
MEDIA_DIR = "media"
MEDIA_TREES = ("attachments", "imports")
CHUNK_SIZE = 1024 * 1024


class SnapshotError(Exception):
    """A snapshot could not be created, validated or restored."""


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def file_digest(path: Path) -> tuple[int, str]:
    """Return ``(size, sha256)`` for a file, read in chunks."""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _connect_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)


def _table_names(connection: sqlite3.Connection) -> list[str]:
    rows = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()
    return [row[0] for row in rows]


def _integrity_problem(path: Path) -> str | None:
    """Return a problem description, or ``None`` when the copy is sound."""
    try:
        connection = sqlite3.connect(path)
        try:
            result = connection.execute("PRAGMA integrity_check").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        return f"{path.name} is not a readable SQLite database ({exc})."
    if not result or result[0] != "ok":
        return f"{path.name} failed SQLite's integrity check ({result[0] if result else 'no result'})."
    return None


def copy_database(source: Path, target: Path) -> None:
    """Copy ``source`` through SQLite's backup API into ``target``."""
    source = Path(source)
    if not source.is_file():
        raise SnapshotError(f"No database found at {source}.")
    try:
        live = _connect_read_only(source)
        try:
            copy = sqlite3.connect(target)
            try:
                live.backup(copy)
                copy.execute("PRAGMA journal_mode = DELETE")
                copy.commit()
            finally:
                copy.close()
        finally:
            live.close()
    except sqlite3.Error as exc:
        raise SnapshotError(f"Could not copy the database: {exc}") from exc


def media_files(media_root: Path) -> list[Path]:
    """Every regular file under ``media_root``, in a stable order."""
    media_root = Path(media_root)
    if not media_root.exists():
        return []
    files = [path for path in media_root.rglob("*") if path.is_file()]
    return sorted(files, key=lambda path: path.relative_to(media_root).as_posix())


def create_snapshot(
    destination: Path,
    *,
    database: Path,
    media_root: Path,
) -> dict:
    """Write a snapshot into ``destination`` and return its manifest.

    ``destination`` must be missing or empty: silently merging into an existing
    snapshot would make its manifest describe files it did not take.
    """
    destination = Path(destination)
    if destination.exists() and any(destination.iterdir()):
        raise SnapshotError(f"{destination} is not empty; choose a new directory.")

    database = Path(database)
    media_root = Path(media_root)
    if not database.is_file():
        raise SnapshotError(f"No database found at {database}.")

    destination.mkdir(parents=True, exist_ok=True)

    db_copy = destination / DATABASE_NAME
    copy_database(database, db_copy)
    size, checksum = file_digest(db_copy)
    try:
        connection = sqlite3.connect(db_copy)
        try:
            tables = _table_names(connection)
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise SnapshotError(f"The database copy is unreadable: {exc}") from exc

    media_entries: dict[str, dict] = {}
    for path in media_files(media_root):
        relative = path.relative_to(media_root).as_posix()
        target = destination / MEDIA_DIR / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        media_size, media_checksum = file_digest(target)
        media_entries[relative] = {"size": media_size, "sha256": media_checksum}

    manifest = {
        "format": FORMAT_VERSION,
        "created_at": _now(),
        "django_version": django.get_version(),
        "database": {
            "file": DATABASE_NAME,
            "size": size,
            "sha256": checksum,
            "tables": tables,
        },
        "media": media_entries,
    }
    # The manifest is written last: a snapshot interrupted halfway has no
    # manifest, so verification rejects it instead of trusting a partial copy.
    _write_manifest(destination, manifest)
    return manifest


def _write_manifest(destination: Path, manifest: dict) -> None:
    target = destination / MANIFEST_NAME
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, target)


@dataclass
class SnapshotCheck:
    """The result of validating a snapshot directory."""

    path: Path
    problems: list[str] = field(default_factory=list)
    manifest: dict | None = None

    @property
    def ok(self) -> bool:
        return not self.problems

    @property
    def media_count(self) -> int:
        if not self.manifest:
            return 0
        return len(self.manifest.get("media", {}))


def verify_snapshot(path: Path) -> SnapshotCheck:
    """Check a snapshot's structure, hashes and database integrity."""
    path = Path(path)
    check = SnapshotCheck(path=path)
    manifest_path = path / MANIFEST_NAME

    if not path.is_dir():
        check.problems.append(f"{path} is not a directory.")
        return check
    if not manifest_path.is_file():
        check.problems.append(f"{MANIFEST_NAME} is missing.")
        return check

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        check.problems.append(f"{MANIFEST_NAME} cannot be read: {exc}.")
        return check
    if not isinstance(manifest, dict):
        check.problems.append(f"{MANIFEST_NAME} is not a JSON object.")
        return check
    check.manifest = manifest

    if manifest.get("format") != FORMAT_VERSION:
        check.problems.append(
            f"Snapshot format {manifest.get('format')!r} is not supported "
            f"(expected {FORMAT_VERSION})."
        )

    database = manifest.get("database")
    if not isinstance(database, dict):
        check.problems.append("The manifest has no database entry.")
    else:
        _verify_database(path, database, check)

    media = manifest.get("media")
    if not isinstance(media, dict):
        check.problems.append("The manifest has no media listing.")
        media = {}
    _verify_media(path, media, check)
    return check


def _verify_database(path: Path, entry: dict, check: SnapshotCheck) -> None:
    db_path = path / DATABASE_NAME
    if not db_path.is_file():
        check.problems.append(f"{DATABASE_NAME} is missing.")
        return

    size, checksum = file_digest(db_path)
    if entry.get("size") != size:
        check.problems.append(
            f"{DATABASE_NAME} is {size} bytes, the manifest says {entry.get('size')}."
        )
    if entry.get("sha256") != checksum:
        check.problems.append(f"{DATABASE_NAME} does not match its recorded checksum.")

    problem = _integrity_problem(db_path)
    if problem:
        check.problems.append(problem)
        return

    try:
        connection = sqlite3.connect(db_path)
        try:
            tables = _table_names(connection)
        finally:
            connection.close()
    except sqlite3.Error as exc:
        check.problems.append(f"{DATABASE_NAME} cannot be opened: {exc}.")
        return

    recorded = entry.get("tables")
    if isinstance(recorded, list) and sorted(recorded) != tables:
        check.problems.append(
            "The database tables do not match the manifest (expected "
            f"{len(recorded)}, found {len(tables)})."
        )


def _media_target(snapshot: Path, relative: object) -> Path | None:
    """Resolve a manifest media key under the snapshot's media directory.

    Manifest keys are POSIX-style relative paths written by ``create_snapshot``.
    A key that is absolute, carries a drive letter, uses backslashes or contains
    an empty, ``.`` or ``..`` component cannot have been written by this format
    and must not be joined onto the media directory: ``../../x`` would otherwise
    make verification read a file outside the snapshot.
    """
    if not isinstance(relative, str) or not relative or "\\" in relative:
        return None
    if relative.startswith("/"):
        return None
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if ":" in parts[0]:
        return None
    return snapshot / MEDIA_DIR / Path(*parts)


def _verify_media(path: Path, media: dict, check: SnapshotCheck) -> None:
    for relative, entry in sorted(media.items()):
        if not isinstance(entry, dict):
            check.problems.append(f"Media entry {relative!r} is malformed.")
            continue
        target = _media_target(path, relative)
        if target is None:
            check.problems.append(
                f"Media entry {relative!r} points outside the snapshot."
            )
            continue
        if not target.is_file():
            check.problems.append(f"Media file {relative} is missing.")
            continue
        size, checksum = file_digest(target)
        if entry.get("size") != size:
            check.problems.append(f"Media file {relative} has the wrong size.")
        elif entry.get("sha256") != checksum:
            check.problems.append(f"Media file {relative} does not match its checksum.")

    snapshot_media = path / MEDIA_DIR
    if not snapshot_media.exists():
        return
    listed = set(media)
    for found in media_files(snapshot_media):
        relative = found.relative_to(snapshot_media).as_posix()
        if relative not in listed:
            check.problems.append(f"Media file {relative} is not listed in the manifest.")


def restore_snapshot(
    snapshot: Path,
    *,
    database: Path,
    media_root: Path,
) -> SnapshotCheck:
    """Replace the live database and app media with a verified snapshot.

    The caller is responsible for taking a safety snapshot first. Only the
    ``attachments`` and ``imports`` trees are replaced; other files under the
    media root are left alone.
    """
    snapshot = Path(snapshot)
    check = verify_snapshot(snapshot)
    if not check.ok:
        raise SnapshotError(
            "The snapshot did not pass validation: " + "; ".join(check.problems)
        )

    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    temporary = database.with_name(database.name + ".restore-tmp")
    shutil.copyfile(snapshot / DATABASE_NAME, temporary)
    problem = _integrity_problem(temporary)
    if problem:
        temporary.unlink(missing_ok=True)
        raise SnapshotError(f"The snapshot database is not sound: {problem}")
    os.replace(temporary, database)

    # A stale write-ahead log belonging to the replaced database would be
    # replayed over the restored file, so it must not survive the swap.
    for suffix in ("-wal", "-shm", "-journal"):
        database.with_name(database.name + suffix).unlink(missing_ok=True)

    media_root = Path(media_root)
    media_root.mkdir(parents=True, exist_ok=True)
    for tree in MEDIA_TREES:
        target = media_root / tree
        if target.exists():
            shutil.rmtree(target)
        source = snapshot / MEDIA_DIR / tree
        if source.exists():
            shutil.copytree(source, target)

    return check
