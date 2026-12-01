# TradeLedger — Stage 13 Report

**Backup and recovery.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 13 — Backup and recovery |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` Stage 13 |
| Migrations | None — new app with management commands, services, tests and docs only |
| Next stage | Not authorised |

---

## 1. What was built

Three management commands and one service module in a new `apps.backup` app.

**Snapshot.** `python manage.py backup` writes `backups/backup-<timestamp>/`
containing a consistent copy of the SQLite database, the whole `media/` tree
(trade attachments and retained import files under their existing relative
paths) and a `manifest.json` with the snapshot format version, creation time,
Django version, database size and SHA-256, the database's table list, and a
size and SHA-256 for every media file. A snapshot directory is never merged into
and never overwritten; a repeated timestamp gets a numeric suffix.

The database copy uses SQLite's online backup API (`Connection.backup`) through
a read-only connection, not a file copy, so it stays consistent if something
writes while the snapshot is being taken. The copy is switched to
`journal_mode = DELETE` so the snapshot is a single self-contained file. The
manifest is written last, after every file has been copied and hashed.

**Validation.** `verify_backup <path>` checks the manifest (present, parseable,
supported format), the database (present, recorded size, recorded SHA-256,
`PRAGMA integrity_check`, table list matching the manifest) and every media file
(recorded size and hash, plus rejection of files present in the snapshot but
absent from the manifest). Every problem is printed and the command exits
non-zero. `backup` validates the snapshot it just wrote and fails loudly if the
check does not pass.

**Restore.** `restore_backup <path> --yes` refuses to run without `--yes`,
refuses any snapshot that fails validation, and writes a `pre-restore-<stamp>`
safety snapshot of the current state before changing anything. It copies the
snapshot database beside `db.sqlite3`, re-checks its integrity, moves it into
place with `os.replace`, and removes any `-wal`, `-shm` or `-journal` file left
by the replaced database so stale WAL content cannot be replayed over the
restored file. It then replaces the `attachments/` and `imports/` trees under
the media root with the snapshot's copies.

**Documentation.** `docs/backup-and-recovery.md` covers what a snapshot holds,
taking one, validating it, the restore procedure with the "stop the server"
warning, restoring after an older snapshot (`migrate`), and the limits
(retention, encryption, off-site copies, single-process assumption).

---

## 2. Changes

New:

- `apps/backup/__init__.py`, `apps/backup/apps.py` — app config.
- `apps/backup/paths.py` — database, media and backup-root paths read from
  settings at call time.
- `apps/backup/snapshot.py` — `create_snapshot`, `verify_snapshot`,
  `restore_snapshot`, `file_digest`, `copy_database`, `SnapshotCheck`,
  `SnapshotError`.
- `apps/backup/management/commands/backup.py` — snapshot creation.
- `apps/backup/management/commands/verify_backup.py` — validation.
- `apps/backup/management/commands/restore_backup.py` — guarded restore with a
  safety snapshot.
- `apps/backup/tests/test_snapshot.py` — 14 service tests.
- `apps/backup/tests/test_commands.py` — 8 command tests.
- `docs/backup-and-recovery.md` — recovery documentation.

Modified:

- `config/settings.py` — register `apps.backup`, add `BACKUP_ROOT`.
- `.gitignore` — ignore `/backups/`.
- `README.md` — backup section linking the documentation.

No models, migrations, templates, URLs or views were added; the application's
pages and behaviour are unchanged.

---

## 3. Decisions

- **A separate app for three commands.** They need an installed app to be
  discovered. Putting them under `apps.journal` would have mixed a
  whole-installation concern into the trade app; the new app adds no models, so
  it changes no schema.
- **SQLite backup API rather than `shutil.copy`.** A file copy of an active
  database can capture a torn write. The backup API produces a consistent copy
  and works while the server runs, which is when a backup is most likely to be
  taken.
- **Manifest with per-file hashes.** Validation has to answer "is this the
  backup I think it is", not only "does the directory exist". Hashing also
  detects truncated copies and accidental edits.
- **Manifest written last.** A half-finished backup must never look complete;
  without a manifest, validation rejects the directory.
- **Restore replaces only the app's media trees.** `attachments/` and `imports/`
  are wholly owned by the app, so replacing them exactly is correct. Deleting
  the entire media root would destroy files the app did not create.
- **Safety snapshot before restore.** Restore is destructive and irreversible in
  the app; making the pre-restore state a normal, verified snapshot means the
  same commands can undo it. Restore aborts if the safety snapshot cannot be
  written.
- **`--yes` rather than an interactive prompt.** Commands are often run from a
  script or a non-interactive shell; an explicit flag is testable and leaves no
  ambiguity about consent.
- **Database swap via `os.replace`.** Writing the restored file straight over
  `db.sqlite3` would leave a window where the database is truncated. Copy,
  verify, rename keeps the swap atomic.
- **Remove WAL/SHM after the swap.** A leftover write-ahead log belongs to the
  old database and is replayed on the next open; after a restore it would
  corrupt the restored file.
- **No scheduling, compression or encryption.** The stage asks for a backup and
  recovery workflow, not an operations system. Retention and off-site copies are
  documented as manual steps.

---

## 4. Verification

```bat
python manage.py check                 # System check identified no issues
python manage.py makemigrations --check # No changes detected
python manage.py test apps.backup      # 22 tests, OK
python manage.py test                  # 594 tests, OK
```

The full suite was 572 tests before this stage; the 22 new tests are additive and
no existing test was modified.

The 22 tests cover: database and media copied with matching checksums, manifest
contents, a fresh snapshot verifying, missing media, changed media, changed
database, missing manifest, unsupported format, unlisted media, refusing a
non-empty destination, a missing database, restore replacing database and media
(including removing media added after the snapshot), restore refusing a damaged
snapshot and leaving the live database untouched, restore creating missing media
directories, and the three commands: creation, `--output`, non-colliding
timestamps, passing and failing verification, confirmation required, the safety
snapshot being written and valid, and refusing a damaged snapshot.

**End-to-end run on a copy of the project database.** A temporary settings module
pointed `DATABASES`, `MEDIA_ROOT` and `BACKUP_ROOT` at a copy of `db.sqlite3`
and `media/`:

- `backup` wrote a snapshot of the real 18-table database (290,816 bytes) and
  one media file, and reported "verification passed".
- `verify_backup` reported the snapshot valid.
- A `scratch` table was added to the copy and a file was added to
  `media/attachments/`.
- `restore_backup ... --yes` restored the snapshot, reported a valid
  `pre-restore-*` safety snapshot, and afterwards the `scratch` table was gone
  and the added attachment had been removed.
- The project's own `db.sqlite3` checksum was unchanged before and after the
  run, and the temporary directory was deleted.

---

## 5. Known limitations

- No scheduler, retention policy, compression or encryption; old snapshots are
  deleted by hand and copies are moved off the machine by hand.
- Snapshots are as large as the database plus all media (no deduplication).
- Restore assumes no process is writing to the database. It cannot detect a
  running development server, so the documentation requires stopping it first.
- Only `attachments/` and `imports/` are restored under the media root; other
  files there are left untouched by design.
- Restoring a snapshot created by a newer application version is not supported;
  the manifest records the Django version but the restore command does not
  compare it against the running version.
- Validation detects corruption and accidental edits, not deliberate
  replacement: someone who rewrites both a file and its manifest hash produces a
  snapshot that verifies. There is no signing or key material.
- The end-to-end check was a one-off script, not a suite test; the suite's
  restore tests use small temporary SQLite files rather than the full schema.

---

## 6. Roadmap status

- Completed: Stage 0 through Stage 13.
- Current stage: Stage 13 — COMPLETE.
- Next stage: Stage 14 (security, reliability and final audit) — not authorised,
  not started.
- Blockers: none code-side.

---

## 7. Authorization required

Work stops here. No further stage has been started.
