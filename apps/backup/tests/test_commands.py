import shutil
import sqlite3
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings

from apps.backup import snapshot


class BackupCommandTests(SimpleTestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="tl-backup-cmd-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.db = self.root / "db.sqlite3"
        self.media = self.root / "media"
        self.backups = self.root / "backups"

        connection = sqlite3.connect(self.db)
        connection.execute(
            "CREATE TABLE probe (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        )
        connection.execute("INSERT INTO probe (name) VALUES ('one')")
        connection.commit()
        connection.close()

        (self.media / "attachments").mkdir(parents=True)
        (self.media / "attachments" / "chart.png").write_bytes(b"\x89PNG fake")

        self.settings_override = override_settings(
            MEDIA_ROOT=self.media, BACKUP_ROOT=self.backups
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)

        self.paths_patch = mock.patch(
            "apps.backup.paths.database_path", return_value=self.db
        )
        self.paths_patch.start()
        self.addCleanup(self.paths_patch.stop)

    def only_snapshot(self):
        directories = sorted(self.backups.iterdir())
        self.assertEqual(len(directories), 1, directories)
        return directories[0]

    def test_backup_creates_a_verified_snapshot(self):
        output = StringIO()
        call_command("backup", stdout=output)

        snapshot_dir = self.only_snapshot()
        self.assertTrue(snapshot.verify_snapshot(snapshot_dir).ok)
        self.assertIn("verification passed", output.getvalue())
        self.assertIn("media:    1 file(s)", output.getvalue())

    def test_backup_honours_an_output_directory(self):
        elsewhere = self.root / "elsewhere"
        call_command("backup", output=elsewhere, stdout=StringIO())

        self.assertTrue(any(elsewhere.iterdir()))
        self.assertFalse(self.backups.exists())

    def test_two_backups_do_not_collide(self):
        call_command("backup", stdout=StringIO())
        call_command("backup", stdout=StringIO())

        self.assertEqual(len(list(self.backups.iterdir())), 2)

    def test_verify_accepts_a_good_snapshot(self):
        call_command("backup", stdout=StringIO())
        output = StringIO()
        call_command("verify_backup", str(self.only_snapshot()), stdout=output)

        self.assertIn("is valid", output.getvalue())

    def test_verify_rejects_a_damaged_snapshot(self):
        call_command("backup", stdout=StringIO())
        snapshot_dir = self.only_snapshot()
        (snapshot_dir / "media" / "attachments" / "chart.png").write_bytes(b"tampered")

        with self.assertRaises(CommandError):
            call_command(
                "verify_backup", str(snapshot_dir), stdout=StringIO(), stderr=StringIO()
            )

    def test_restore_requires_confirmation(self):
        call_command("backup", stdout=StringIO())

        with self.assertRaises(CommandError):
            call_command("restore_backup", str(self.only_snapshot()))

        connection = sqlite3.connect(self.db)
        try:
            count = connection.execute("SELECT COUNT(*) FROM probe").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 1)

    def test_restore_writes_a_safety_snapshot_first(self):
        call_command("backup", stdout=StringIO())
        snapshot_dir = self.only_snapshot()

        connection = sqlite3.connect(self.db)
        connection.execute("INSERT INTO probe (name) VALUES ('two')")
        connection.commit()
        connection.close()

        output = StringIO()
        call_command(
            "restore_backup", str(snapshot_dir), confirmed=True, stdout=output
        )

        connection = sqlite3.connect(self.db)
        try:
            names = [row[0] for row in connection.execute("SELECT name FROM probe")]
        finally:
            connection.close()
        self.assertEqual(names, ["one"])

        safety = [
            path
            for path in self.backups.iterdir()
            if path.name.startswith("pre-restore-")
        ]
        self.assertEqual(len(safety), 1)
        self.assertTrue(snapshot.verify_snapshot(safety[0]).ok)
        self.assertIn("safety snapshot", output.getvalue())

    def test_restore_refuses_a_damaged_snapshot(self):
        call_command("backup", stdout=StringIO())
        snapshot_dir = self.only_snapshot()
        (snapshot_dir / "manifest.json").unlink()

        with self.assertRaises(CommandError):
            call_command(
                "restore_backup",
                str(snapshot_dir),
                confirmed=True,
                stdout=StringIO(),
                stderr=StringIO(),
            )

        connection = sqlite3.connect(self.db)
        try:
            count = connection.execute("SELECT COUNT(*) FROM probe").fetchone()[0]
        finally:
            connection.close()
        self.assertEqual(count, 1)
