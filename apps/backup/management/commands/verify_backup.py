from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.backup import snapshot


class Command(BaseCommand):
    help = "Check a snapshot's files, checksums and database integrity."

    def add_arguments(self, parser):
        parser.add_argument("path", type=Path, help="Snapshot directory to check.")

    def handle(self, *args, **options):
        path = Path(options["path"])
        check = snapshot.verify_snapshot(path)

        if not check.ok:
            for problem in check.problems:
                self.stderr.write(f"  - {problem}")
            raise CommandError(
                f"Backup at {path} failed verification "
                f"({len(check.problems)} problem(s))."
            )

        manifest = check.manifest or {}
        database = manifest.get("database", {})
        self.stdout.write(
            self.style.SUCCESS(
                f"Backup at {path} is valid.\n"
                f"  taken:    {manifest.get('created_at', 'unknown')}\n"
                f"  database: {database.get('size', 0):,} bytes, "
                f"{len(database.get('tables', []))} tables\n"
                f"  media:    {check.media_count} file(s)"
            )
        )
