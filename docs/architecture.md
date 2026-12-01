# Architecture

TradeLedger is a single Django project with five local applications. It has no
background workers, queues, caches, APIs or external services: a request is read,
validated, written to SQLite and rendered as HTML.

## Request flow

1. `config/urls.py` routes to `accounts`, `journal` (`/setups/`), `trades`
   (`/trades/`), `imports`, `analytics` (dashboard at `/`), or admin.
2. A view reads the request, builds a form or a filter, and calls a service.
3. The service validates, enforces the business rules and writes inside a
   transaction. Views never calculate money, lifecycle state or analytics.
4. The view renders a template with the result. Templates escape every value;
   there is no `|safe` or `mark_safe` in the project.
5. `static/js/app.js` is the only JavaScript: it blocks double form submissions.

## Applications

### `apps.accounts`

`TradingAccount` — the broker account a trade belongs to: name, broker,
identifier, currency, demo/real, initial balance, broker timezone and a derived
UTC offset, active flag. Accounts are deactivated rather than deleted because
trades, executions and import batches reference them with `PROTECT`.

### `apps.journal`

The journal: plans, executions, events, screenshots and setups.

- `models.py` — `Trade`, `TradeExecution`, `TradeEvent`, `TradeAttachment`,
  `TradingSetup`. Constraints live here, so invalid state cannot be written even
  by a future caller that forgets a service.
- `services/trades.py` — create, update and cancel a trade.
- `services/executions.py` — create an execution; one account per trade, one
  deal ticket per account, volume and price rules.
- `services/journaling.py` — the combined "log an executed trade", manual
  execution add/edit/delete and review updates, each in a transaction with a
  lifecycle guard.
- `services/lifecycle.py` — position and state derived from executions:
  planned, open, partially closed, closed, cancelled. Nothing derived is stored.
- `services/events.py`, `services/attachments.py` — event rules; image
  validation, storage, grouping and safe deletion.
- `views.py`, `views_trades.py`, `views_events.py` — setup management, the trade
  list with search/filters/sorting/pagination, trade detail, planning,
  execution, review, cancellation, events and attachments.

### `apps.imports`

The MT5 history pipeline, split so each step is testable on its own:

- `services/parsing.py` — reads bytes under a hard cap, detects encoding and
  dialect, produces normalised rows.
- `services/parsers/` — `mt5_deals` and `mt5_orders` parsers, registered in a
  registry that explains why a file was not recognised.
- `services/staging.py` — parse a batch, count outcomes, keep a sample.
- `services/import_rows.py`, `grouping.py` — typed deals and position grouping.
- `services/reconciliation.py` — preview: what would be created, what is already
  in the journal, what is invalid, what is excluded.
- `services/commit.py` — the only writer: one transaction, locked batch,
  duplicate tickets skipped, failure rolls everything back.
- `services/timezones.py` — broker-local times to UTC using the account's zone.
- `models.py` — `ImportBatch`, the audit trail: retained file, checksum, parser
  and version, status, counts, errors and warnings.

The retained upload is re-read on demand instead of storing intermediate rows, so
the batch can be re-parsed and a bad commit cannot leave half an import behind.

### `apps.analytics`

- `services/financial.py` — net P&L, VWAPs, realised and partial P&L, outcome,
  R-multiple, planned R:R. Every value is `Decimal`.
- `services/performance.py` — loading trades for a filter, per-trade evaluation,
  totals, drawdown, streaks, equity curve, breakdowns, per-currency analysis.
- `services/behaviour.py` — plan adherence, emotions, confidence, exit reasons,
  mistakes, interventions.
- `services/metrics.py` — rate helper that keeps "not applicable" distinct from
  zero.
- `charts.py` — inline SVG line and bar charts built in Python.
- `views.py`, `forms.py`, `urls.py` — dashboard, analytics, behaviour, filters.

Analytics are computed per request from the journal; no aggregate table, cache or
snapshot exists, so numbers cannot drift from the underlying trades.

### `apps.backup`

- `snapshot.py` — create, verify and restore a snapshot (database via SQLite's
  online backup API, media trees, hashed manifest).
- `management/commands/` — `backup`, `verify_backup`, `restore_backup`.
- `paths.py` — database, media and backup-root paths read from settings.

## Data model

Seven tables, all in `db.sqlite3`:

```
TradingAccount 1─* Trade 1─* TradeExecution
                     │ 1─* TradeEvent
                     │ 1─* TradeAttachment
                     *─1 TradingSetup
TradingAccount 1─* ImportBatch 1─* TradeExecution (imported ones)
```

`TradeExecution` belongs to both a trade and its account; the service refuses a
mismatch. An imported execution points at the batch that created it and keeps the
parser's raw row in `raw_source_data`.

## Cross-cutting rules

- Business rules in services and model constraints, not templates or JavaScript.
- Derived values (lifecycle, P&L, metrics) are computed, never stored.
- All money is `Decimal`; no float arithmetic outside SVG geometry.
- Every write validates before it commits, and multi-row writes are atomic.
- Uploaded files never keep a user-supplied path: attachment and import file
  names are generated, and the original name is display-only.
- Delete-by-deactivation for anything history depends on; no destructive HTTP
  endpoint exists.
- The journal is the only source of truth; backups copy it and media, and
  analytics read it.

## Templates and styling

`templates/base.html` holds the header, navigation, skip link, messages and
footer. Per-app directories hold pages; shared form markup is in
`templates/includes/`. `static/css/app.css` is the only stylesheet, with
accessible contrast and focus styles, and `templates/404.html`/`500.html` are the
error pages.

## Configuration

`config/settings.py` reads `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` and
`DJANGO_ALLOWED_HOSTS` from the environment with local defaults. Paths are
relative to `BASE_DIR`: `db.sqlite3`, `media/` and `backups/`. Timezone is
`Africa/Lagos` with `USE_TZ=True`, so stored times are UTC.
