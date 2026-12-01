"""Where TradeLedger keeps the things a backup has to cover.

These are read from settings at call time rather than captured at import, so a
test can point them at a temporary directory.
"""

from pathlib import Path

from django.conf import settings


def database_path() -> Path:
    """The SQLite file holding the journal."""
    return Path(settings.DATABASES["default"]["NAME"])


def media_root() -> Path:
    """Uploads: trade attachments and retained import files."""
    return Path(settings.MEDIA_ROOT)


def backup_root() -> Path:
    """Where new snapshots are written unless ``--output`` says otherwise."""
    return Path(settings.BACKUP_ROOT)
