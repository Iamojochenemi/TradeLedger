from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.backup import paths, snapshot
from apps.backup.management.commands.backup import unique_directory


class Command(BaseCommand):
    help = (
        "Replace the database and app media with a verified snapshot. "
        "Stop the development server first."
    )

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path, help="Snapshot directory to restore.")
        parser.add_argument(
            "--yes",
            action="store_true",
            dest="confirmed",
            help="Confirm that the current database and media will be replaced.",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not options["confirmed"]:
            raise CommandError(
                "Restoring replaces the current database and media. "
                "Stop the server, then re-run with --yes."
            )

        check = snapshot.verify_snapshot(path)
        if not check.ok:
            for problem in check.problems:
                self.stderr.write(f"  - {problem}")
            raise CommandError(
                f"Refusing to restore: the backup at {path} is not valid "
                f"({len(check.problems)} problem(s))."
            )

        root = Path(paths.backup_root())
        root.mkdir(parents=True, exist_ok=True)
        safety = unique_directory(root, "pre-restore")
        try:
            snapshot.create_snapshot(
                safety,
                database=paths.database_path(),
                media_root=paths.media_root(),
            )
        except snapshot.SnapshotError as exc:
            raise CommandError(
                f"Could not write a safety snapshot, so nothing was restored: {exc}"
            ) from exc

        try:
            snapshot.restore_snapshot(
                path,
                database=paths.database_path(),
                media_root=paths.media_root(),
            )
        except (snapshot.SnapshotError, OSError) as exc:
            raise CommandError(
                f"Restore failed: {exc}. The pre-restore snapshot is at {safety}"
            ) from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Restored {path} into the live database and media.\n"
                f"  safety snapshot: {safety}\n"
                "  restart the server; run 'python manage.py migrate' if the "
                "backup came from an older version."
            )
        )
