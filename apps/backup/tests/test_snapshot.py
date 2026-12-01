import json
import shutil
import sqlite3
import tempfile
from pathlib import Path

from django.test import SimpleTestCase

from apps.backup import snapshot
from apps.backup.snapshot import SnapshotError


class SnapshotTests(SimpleTestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="tl-backup-"))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.db = self.root / "db.sqlite3"
        self.media = self.root / "media"
        self.destination = self.root / "snapshot"

        connection = sqlite3.connect(self.db)
        connection.execute(
            "CREATE TABLE probe (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        )
        connection.execute("INSERT INTO probe (name) VALUES ('one')")
        connection.commit()
        connection.close()

        (self.media / "attachments").mkdir(parents=True)
        (self.media / "attachments" / "chart.png").write_bytes(b"\x89PNG fake")
        (self.media / "imports").mkdir()
        (self.media / "imports" / "trades.csv").write_bytes(b"symbol,side\nEURUSD,buy\n")

    def create(self):
        return snapshot.create_snapshot(
            self.destination, database=self.db, media_root=self.media
        )

    def names(self, path=None):
        connection = sqlite3.connect(path or self.db)
        try:
            return [row[0] for row in connection.execute("SELECT name FROM probe")]
        finally:
            connection.close()

    def test_snapshot_copies_database_and_media(self):
        manifest = self.create()

        self.assertTrue((self.destination / "db.sqlite3").is_file())
        self.assertTrue(
            (self.destination / "media" / "attachments" / "chart.png").is_file()
        )
        self.assertTrue(
            (self.destination / "media" / "imports" / "trades.csv").is_file()
        )
        self.assertEqual(manifest["format"], snapshot.FORMAT_VERSION)
        self.assertIn("probe", manifest["database"]["tables"])
        self.assertEqual(
            set(manifest["media"]),
            {"attachments/chart.png", "imports/trades.csv"},
        )
        self.assertEqual(self.names(self.destination / "db.sqlite3"), ["one"])

    def test_manifest_records_matching_checksums(self):
        self.create()
        manifest = json.loads(
            (self.destination / "manifest.json").read_text(encoding="utf-8")
        )

        size, checksum = snapshot.file_digest(self.destination / "db.sqlite3")
        self.assertEqual(manifest["database"]["size"], size)
        self.assertEqual(manifest["database"]["sha256"], checksum)

        for relative, entry in manifest["media"].items():
            size, checksum = snapshot.file_digest(self.destination / "media" / relative)
            self.assertEqual(entry["size"], size)
            self.assertEqual(entry["sha256"], checksum)

    def test_fresh_snapshot_verifies(self):
        self.create()
        check = snapshot.verify_snapshot(self.destination)

        self.assertTrue(check.ok, check.problems)
        self.assertEqual(check.media_count, 2)

    def test_verification_reports_missing_media(self):
        self.create()
        (self.destination / "media" / "attachments" / "chart.png").unlink()

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("attachments/chart.png is missing" in p for p in check.problems),
            check.problems,
        )

    def test_verification_reports_changed_media(self):
        self.create()
        target = self.destination / "media" / "imports" / "trades.csv"
        original = target.read_bytes()
        target.write_bytes(b"X" + original[1:])

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("does not match its checksum" in p for p in check.problems),
            check.problems,
        )

    def test_verification_reports_changed_database(self):
        self.create()
        connection = sqlite3.connect(self.destination / "db.sqlite3")
        connection.execute("INSERT INTO probe (name) VALUES ('two')")
        connection.commit()
        connection.close()

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("db.sqlite3" in p for p in check.problems), check.problems
        )

    def test_verification_reports_missing_manifest(self):
        self.create()
        (self.destination / "manifest.json").unlink()

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertIn("manifest.json is missing.", check.problems)

    def test_verification_rejects_unknown_format(self):
        self.create()
        manifest_path = self.destination / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["format"] = 99
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("format 99" in p for p in check.problems), check.problems
        )

    def test_verification_rejects_media_keys_that_escape_the_snapshot(self):
        self.create()
        escaped = self.destination / "escaped.png"
        escaped.write_bytes(b"outside the media directory")
        manifest_path = self.destination / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        size, checksum = snapshot.file_digest(escaped)
        manifest["media"]["../escaped.png"] = {"size": size, "sha256": checksum}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("outside the snapshot" in p for p in check.problems),
            check.problems,
        )

    def test_verification_rejects_absolute_media_keys(self):
        self.create()
        target = self.root / "outside.png"
        target.write_bytes(b"outside the media directory")
        manifest_path = self.destination / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        size, checksum = snapshot.file_digest(target)
        manifest["media"][str(target)] = {"size": size, "sha256": checksum}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("outside the snapshot" in p for p in check.problems),
            check.problems,
        )

    def test_verification_rejects_unlisted_media(self):
        self.create()
        (self.destination / "media" / "attachments" / "sneaky.png").write_bytes(b"x")

        check = snapshot.verify_snapshot(self.destination)

        self.assertFalse(check.ok)
        self.assertTrue(
            any("not listed in the manifest" in p for p in check.problems),
            check.problems,
        )

    def test_create_refuses_a_non_empty_destination(self):
        self.destination.mkdir()
        (self.destination / "keep.txt").write_text("x", encoding="utf-8")

        with self.assertRaises(SnapshotError):
            self.create()

    def test_create_requires_a_database(self):
        self.db.unlink()

        with self.assertRaises(SnapshotError):
            self.create()

    def test_restore_replaces_database_and_media(self):
        self.create()

        connection = sqlite3.connect(self.db)
        connection.execute("INSERT INTO probe (name) VALUES ('two')")
        connection.commit()
        connection.close()
        (self.media / "attachments" / "extra.png").write_bytes(b"x")

        snapshot.restore_snapshot(
            self.destination, database=self.db, media_root=self.media
        )

        self.assertEqual(self.names(), ["one"])
        self.assertFalse((self.media / "attachments" / "extra.png").exists())
        self.assertTrue((self.media / "attachments" / "chart.png").is_file())
        self.assertTrue((self.media / "imports" / "trades.csv").is_file())

    def test_restore_refuses_an_invalid_snapshot(self):
        self.create()
        (self.destination / "media" / "attachments" / "chart.png").unlink()

        connection = sqlite3.connect(self.db)
        connection.execute("INSERT INTO probe (name) VALUES ('two')")
        connection.commit()
        connection.close()

        with self.assertRaises(SnapshotError):
            snapshot.restore_snapshot(
                self.destination, database=self.db, media_root=self.media
            )

        self.assertEqual(self.names(), ["one", "two"])

    def test_restore_refuses_a_manifest_key_outside_the_snapshot(self):
        self.create()
        escaped = self.destination / "escaped.png"
        escaped.write_bytes(b"outside the media directory")
        manifest_path = self.destination / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        size, checksum = snapshot.file_digest(escaped)
        manifest["media"]["../escaped.png"] = {"size": size, "sha256": checksum}
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        connection = sqlite3.connect(self.db)
        connection.execute("INSERT INTO probe (name) VALUES ('two')")
        connection.commit()
        connection.close()

        with self.assertRaises(SnapshotError):
            snapshot.restore_snapshot(
                self.destination, database=self.db, media_root=self.media
            )

        self.assertEqual(self.names(), ["one", "two"])

    def test_restore_creates_missing_media_directories(self):
        self.create()
        shutil.rmtree(self.media)

        snapshot.restore_snapshot(
            self.destination, database=self.db, media_root=self.media
        )

        self.assertTrue((self.media / "imports" / "trades.csv").is_file())
