# TradeLedger

A local-first personal forex trading journal built with Django.

It records planned and executed trades across multiple accounts, tracks
executions, events and screenshots, imports MT5 history with preview and atomic
commit, and calculates financial, performance and behavioural analytics locally.
No broker connection, cloud service or external AI API is used.

## Stack

- Python and Django
- SQLite (local file database)
- Django templates, HTML, CSS and JavaScript
- Local file storage for trade screenshots

No Docker, no Redis/Celery, no PostgreSQL, no REST API and no external services.

## Project layout

```
TradeLedger/
├── manage.py
├── requirements.txt
├── .gitignore
├── README.md
├── docs/                # Architecture, database, imports, finance, analytics, backup
├── config/              # Project configuration
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── apps/                # Django applications
│   ├── accounts/
│   ├── journal/
│   ├── imports/
│   ├── analytics/
│   └── backup/          # Snapshot, validation and restore commands
├── templates/           # Project-level HTML templates
├── static/              # CSS, JavaScript and images
│   ├── css/
│   ├── js/
│   └── images/
├── backups/             # Snapshots written by 'manage.py backup' (ignored)
└── media/               # Locally stored trade screenshots
```

## Requirements

- Python 3.12 or newer (developed on Python 3.13)

## Setup on Windows

Open PowerShell or Command Prompt in the project folder (`TradeLedger`).

Create a virtual environment:

```bat
python -m venv .venv
```

Activate it (Command Prompt):

```bat
.venv\Scripts\activate.bat
```

Activate it (PowerShell):

```powershell
.venv\Scripts\Activate.ps1
```

Activate it (Git Bash):

```bash
source .venv/Scripts/activate
```

Install dependencies:

```bat
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create the database tables:

```bat
python manage.py migrate
```

Run the development server:

```bat
python manage.py runserver
```

The app is served at <http://127.0.0.1:8000/>, which opens the dashboard. The Django admin is available at
<http://127.0.0.1:8000/admin/>; create a login with:

```bat
python manage.py createsuperuser
```

## Configuration

| Variable              | Default                    | Purpose                          |
| --------------------- | -------------------------- | -------------------------------- |
| `DJANGO_SECRET_KEY`   | insecure local-dev value   | Set a long random value to leave the defaults behind |
| `DJANGO_DEBUG`        | `True`                     | `False` for a production-style run |
| `DJANGO_ALLOWED_HOSTS`| `127.0.0.1,localhost`      | Comma-separated hostnames        |

Local defaults are safe for a single laptop. Timezone is `Africa/Lagos`;
the SQLite database lives at `db.sqlite3` in the project root.

## Documentation

| Document | Covers |
| --- | --- |
| [`docs/architecture.md`](docs/architecture.md) | Applications, services, request flow, data model, cross-cutting rules |
| [`docs/database.md`](docs/database.md) | Tables, constraints, indexes, deletion rules, migrations, derived values |
| [`docs/import-formats.md`](docs/import-formats.md) | MT5 deals and orders columns, encodings, timezones, unsupported exports |
| [`docs/financial-calculations.md`](docs/financial-calculations.md) | Net P&L, VWAPs, realised/partial P&L, R-multiple, costs |
| [`docs/analytics.md`](docs/analytics.md) | Performance, drawdown, streaks, equity, breakdowns, behaviour metrics |
| [`docs/backup-and-recovery.md`](docs/backup-and-recovery.md) | Snapshots, verification, restore procedure, safety snapshot |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | Startup, database, upload, import, analytics and restore problems |
| [`docs/limitations.md`](docs/limitations.md) | Every known limitation and accepted risk |

## Import formats

Imports accept the MT5 deals and orders history exports. Deals can be previewed,
reconciled against the journal and committed atomically; orders are inspection
only. Columns, separators, encodings, timezone rules, grouping behaviour and
current limitations are documented in
[`docs/import-formats.md`](docs/import-formats.md).

## Financial calculations

Net P&L, volume-weighted entries and exits, realised and partial P&L, outcome,
R-multiple and the reversal/currency rules are documented in
[`docs/financial-calculations.md`](docs/financial-calculations.md). All values are
computed by `apps/analytics/services/financial.py`; nothing derived is stored.

Performance, drawdown, streaks, breakdowns, plan adherence and mistake metrics
are documented in [`docs/analytics.md`](docs/analytics.md).

## Journal

The journal at `/trades/` lists every trade with its derived lifecycle state, net
P&L and R multiple. It supports free-text search (symbol, account, setup,
rationale, reflection, deal ticket), account/setup/direction/state filters, a
journal-date range, sortable columns and 25-per-page pagination that keeps the
active filters. The trade page shows the plan, financial summary (VWAPs, costs,
realised P&L, outcome, R, planned R:R), the execution ledger, a chronological
event timeline, attachments and the post-trade review.

## Dashboard and analytics

The dashboard at `/` shows KPI tiles, the equity curve, period results, a
process summary and recent trades. `/analytics/` adds every breakdown (symbol,
setup, direction, timeframe, account, period) and `/analytics/behaviour/` covers
plan adherence, emotions, confidence, exit reasons, mistakes and interventions.
All three pages filter by account, date range and day/week/month grouping. Charts
are inline SVG built in Python, so the pages work without a network connection
and without extra packages.

## Backup and recovery

```bat
python manage.py backup
python manage.py verify_backup backups\backup-20261120-151204
python manage.py restore_backup backups\backup-20261120-151204 --yes
```

A snapshot holds a consistent copy of the database, every trade screenshot and
every retained import file, plus a manifest of sizes and SHA-256 checksums.
`verify_backup` checks the files, checksums and SQLite integrity before anything
is restored, and `restore_backup` takes a safety snapshot of the current state
first. The full workflow, warnings and limits are in
[`docs/backup-and-recovery.md`](docs/backup-and-recovery.md).

## Local execution

After setup, `python manage.py runserver` serves the dashboard at
<http://127.0.0.1:8000/>. The server binds to localhost only and writes to the
console. Stop it with Ctrl+C. Data lives in `db.sqlite3` and `media/` in the
project root; both stay on this machine.

To start with an empty database, stop the server, move `db.sqlite3` aside and run
`python manage.py migrate` again. To inspect the data directly, use
`python manage.py shell` or any SQLite browser (close it before restoring a
backup).

## Limitations

TradeLedger V1 is a local single-user application: no login, local HTTP, SQLite,
MT5 imports only, no currency conversion, no trade deletion and manual backups.
The full list, with the reasons, is in
[`docs/limitations.md`](docs/limitations.md).

## Checks

```bat
python manage.py check
python manage.py makemigrations --check
python manage.py test
```

The test suite currently runs 602 tests, covering accounts, journal services and
views, import parsing and commit atomicity, financial and analytics computation,
backup and restore, and the request-level security properties.

## V1 status

All approved stages (0–14) are complete. Core workflows are implemented and
tested, the schema is migration-clean, and backup and restore are verified. No
external service, API key or network connection is required to use the app.
