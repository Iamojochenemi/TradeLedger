# Backup and recovery

TradeLedger keeps everything on the local machine: the SQLite database, trade
screenshots and the retained CSV files from imports. A backup has to cover all
three, and it has to be checkable before you rely on it.

## What a snapshot contains

`python manage.py backup` writes a timestamped directory under `backups/`:

```
backups/backup-20261120-151204/
    manifest.json          when it was taken, hashes of every file, table list
    db.sqlite3             a consistent copy of the journal database
    media/attachments/     every trade screenshot, same relative paths
    media/imports/         every retained import file
```

The database is copied with SQLite's online backup API rather than a plain file
copy, so the snapshot stays consistent even if the server is running and
something is being saved at that moment. The manifest is written last: an
interrupted backup has no manifest and is rejected by validation instead of
being mistaken for a complete one.

`backups/` is ignored by Git, like `media/`, `db.sqlite3` and `staticfiles/`.

## Taking a backup

```bat
python manage.py backup
```

The command prints where the snapshot went, how large the database is, how many
media files it copied, and whether the new snapshot passed its own verification.
Snapshots never overwrite each other; a second backup in the same second gets a
`-2` suffix.

To write somewhere else (for example an external drive), pass a directory:

```bat
python manage.py backup --output D:\TradeLedger-backups
```

Take one before anything risky (restores, migrations, bulk imports) and keep a
copy off the machine. Nothing here encrypts the snapshot: it holds your whole
journal, so treat the directory like the database itself.

## Checking a backup

```bat
python manage.py verify_backup backups\backup-20261120-151204
```

Validation checks that:

- `manifest.json` exists, parses and has a supported format version;
- `db.sqlite3` exists, matches its recorded size and SHA-256, passes SQLite's
  `PRAGMA integrity_check`, and its table list matches the manifest;
- every listed media file exists and matches its recorded size and SHA-256;
- no file was added to `media/` that the manifest does not mention.

Any problem is printed and the command exits non-zero, so a damaged snapshot is
never restored by accident. `backup` runs the same validation on the snapshot it
just wrote and fails if it does not pass.

## Restoring

Restoring replaces the live database and the `attachments/` and `imports/`
trees. Stop the development server first — an open connection would keep
writing to the file that is being replaced.

1. Check the snapshot you intend to use:

   ```bat
   python manage.py verify_backup backups\backup-20261120-151204
   ```

2. Run the restore. It refuses to continue unless the snapshot validates:

   ```bat
   python manage.py restore_backup backups\backup-20261120-151204 --yes
   ```

3. Start the server again with `python manage.py runserver` and open the journal
   to confirm the trades and screenshots are the ones you expected.

Before touching anything, `restore_backup` writes its own safety snapshot of the
current state next to the others (`pre-restore-<timestamp>`). If the restore
fails, or if you restored the wrong snapshot, restore that safety snapshot the
same way.

The database swap is atomic: the snapshot is copied beside `db.sqlite3`, checked
again, then moved into place with a single rename. Any `db.sqlite3-wal`,
`db.sqlite3-shm` or `db.sqlite3-journal` belonging to the replaced database is
removed, because replaying it over the restored file would corrupt it.

`--yes` is required because the command is destructive. There is no undo in the
application itself; the safety snapshot is the undo.

## After restoring an older snapshot

If the snapshot predates a schema change, run:

```bat
python manage.py migrate
```

Migrations created after the snapshot are not in the restored database, so this
brings it up to the current schema. Data created after the snapshot is gone;
that is what the safety snapshot is for.

Restoring a snapshot taken by a newer version of the application is not
supported — the manifest records the Django version so you can tell.

## Limits

- There is no scheduler, retention policy or off-site upload. Delete old
  `backups/` directories yourself, and copy snapshots somewhere else.
- Snapshots are not encrypted or compressed.
- Only the `attachments/` and `imports/` trees under `media/` are restored;
  other files in the media directory are left untouched.
- Restore assumes one application process. Do not restore while the server, a
  second management command or a database browser is writing to `db.sqlite3`.
- A snapshot is only as good as its last verification. Run
  `verify_backup` on the copy you actually intend to rely on, not just the one
  you made.
