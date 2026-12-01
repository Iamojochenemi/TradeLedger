# Troubleshooting

All commands are run from the project folder with the virtual environment
activated. On Windows with Git Bash the project is at
`/c/Users/<you>/Desktop/TradeLedger`.

## The app does not start

**`python` is not recognised.** Use the virtual environment's interpreter, or
activate it first (`source .venv/Scripts/activate` in Git Bash,
`.venv\Scripts\activate.bat` in Command Prompt).

**`ModuleNotFoundError: No module named 'django'`.** Dependencies are not
installed in the active environment:

```bat
pip install -r requirements.txt
```

**`Port 8000 is already in use`.** Another server is running. Stop it, or use a
different port:

```bat
python manage.py runserver 8001
```

**`ModuleNotFoundError: No module named 'zoneinfo'` / `ZoneInfoNotFoundError`.**
The `tzdata` package (in `requirements.txt`) supplies the timezone database. Run
the install command above.

## Database errors

**`no such table: journal_trade`** (or any other table). Migrations have not been
applied, usually after a fresh clone or a restore from an older snapshot:

```bat
python manage.py migrate
```

**`database is locked`.** Another process is writing to `db.sqlite3`, commonly a
second `runserver`, a database browser holding a write lock, or a copy script.
Close it and retry. Taking a backup does not lock the database for long; it uses
SQLite's online backup API.

**`django.db.utils.OperationalError: unable to open database file`.** The project
folder is read-only or the file is held by another user. Check permissions on
`db.sqlite3` and the folder.

## Pages look wrong

**Screenshots and import links return 404.** Media is served by Django only when
`DEBUG` is on. If `DJANGO_DEBUG=False`, either turn it back on for local use or
serve `media/` with a web server. The application itself is intended to run
locally with `runserver`.

**Styles are missing.** `static/` is served by `runserver` in debug mode. If
`DEBUG=False`, run `python manage.py collectstatic` and serve `staticfiles/`.

**Charts are blank.** The inline SVG needs no JavaScript. If a chart is empty,
check the filters: an account/date range with no closed trades produces an empty
chart, not an error.

## Import problems

**"Only CSV or plain-text files are supported".** The filename must end in
`.csv` or `.txt`. Rename the export; do not paste a spreadsheet into a `.xlsx`.

**"The file is larger than the 2 MiB import limit".** Export a shorter date
range. The limit exists so a bad file cannot exhaust memory.

**"Could not read the file".** The upload is empty, all whitespace, unreadable as
text in any tried encoding, or larger than the 2 MiB read cap. Re-export as CSV
from MT5.

**"No parser recognised this file".** Save the export without the report title
or summary block, so the column header is the first non-empty row, or pick the
parser explicitly on the parse page. Combined orders-and-deals and positions
exports are not supported; use the deals history export.

**"No rows could be parsed".** The header matched a parser but no row was valid.
Confirm the account's broker timezone and that the file is a deals/orders export
rather than an account statement.

**Commit says no groups are selected.** Every group is excluded or duplicate.
Include at least one group, or abandon the import.

**Re-importing the same file created nothing.** That is correct: deal tickets
already in the account are skipped before grouping.

## Backup and restore

**`verify_backup` says the database does not match its checksum.** The snapshot
changed after it was written (a partial copy, a sync tool, antivirus quarantine,
or a manual edit). Take a new snapshot; do not restore this one.

**`restore_backup` says `--yes` is required.** It refuses to replace your data
without explicit confirmation. Stop the server, then re-run with `--yes`.

**Restore refuses the snapshot.** `verify_backup` found a problem; run it to see
the list. A snapshot with a missing manifest, a changed file, a failed SQLite
integrity check, or a media key pointing outside the snapshot is not restorable.

**The app misbehaves after restoring an older snapshot.** Run
`python manage.py migrate`; the snapshot predates schema changes.

**I restored by mistake.** The restore command printed the path of a
`pre-restore-*` safety snapshot. Restore that in the same way.

## Analytics

**Everything is zero or empty.** Analytics only count closed trades. Check the
account and date filters, and that the trades have executions closing them.

**"Mixed currencies" error.** A combined report cannot add accounts with
different currencies. Filter to one account; per-currency summaries are shown
separately where available.

**R-multiple is blank.** R needs a planned entry, stop and volume on the trade
and a completed close; partially closed trades do not get one.

## CSRF and forms

**403 "CSRF verification failed" after changing host or port.** Cookies are tied
to the host. Open the app on the same address the server prints
(`http://127.0.0.1:8000/`), and add any other hostname to
`DJANGO_ALLOWED_HOSTS`.

**A form shows "Working…" and does nothing.** The submit was double-clicked and
the guard stopped the second submission. Reload the page if the first one did not
finish.

## Admin

**I cannot log in to `/admin/`.** The admin needs a superuser, which is separate
from the journal (which has no login). Create one with
`python manage.py createsuperuser`, or reset it with
`python manage.py changepassword <name>`.

## Tests

**Tests fail with database errors.** Tests create their own database; they never
touch `db.sqlite3`. If a test run was interrupted, re-run it. `database is
locked` during tests usually means another `manage.py` command is running
against the same settings.
