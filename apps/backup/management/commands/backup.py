import contextlib
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.backup import paths, snapshot


def timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def unique_directory(root: Path, prefix: str) -> Path:
    stamp = timestamp()
    candidate = root / f"{prefix}-{stamp}"
    counter = 2
    while candidate.exists():
        candidate = root / f"{prefix}-{stamp}-{counter}"
        counter += 1
    return candidate


class Command(BaseCommand):
    help = "Write a verified snapshot of the database, attachments and import files."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            type=Path,
            default=None,
            help=(
                "Directory to hold the snapshot "
                "(default: the BACKUP_ROOT setting, normally ./backups)."
            ),
        )

    def handle(self, *args, **options):
        root = Path(options["output"] or paths.backup_root())
        root.mkdir(parents=True, exist_ok=True)
        destination = unique_directory(root, "backup")

        try:
            manifest = snapshot.create_snapshot(
                destination,
                database=paths.database_path(),
                media_root=paths.media_root(),
            )
        except snapshot.SnapshotError as exc:
            # Leave a partial directory out of the way of future backups.
            with contextlib.suppress(OSError):
                if destination.is_dir() and not any(destination.iterdir()):
                    destination.rmdir()
            raise CommandError(str(exc)) from exc

        check = snapshot.verify_snapshot(destination)
        if not check.ok:
            raise CommandError(
                f"Snapshot written to {destination} but it failed verification: "
                + "; ".join(check.problems)
            )

        database = manifest["database"]
        self.stdout.write(
            self.style.SUCCESS(
                f"Snapshot written to {destination}\n"
                f"  database: {database['size']:,} bytes, "
                f"{len(database['tables'])} tables\n"
                f"  media:    {len(manifest['media'])} file(s)\n"
                "  verification passed"
            )
        )
