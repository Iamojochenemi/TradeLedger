# Database

TradeLedger uses one SQLite file, `db.sqlite3` in the project root. The schema is
created by Django migrations; nothing else creates or alters tables.

## Tables

### `TradingAccount` (`accounts_tradingaccount`)

| Column | Type | Notes |
|---|---|---|
| `id` | integer | primary key |
| `name` | text | unique, case-insensitive |
| `broker` | text | |
| `account_identifier` | text | broker's account number |
| `account_currency` | text | ISO code; analytics never converts |
| `account_type` | text | `DEMO` or `REAL` |
| `initial_balance` | decimal(18,2) | ≥ 0 |
| `broker_timezone` | text | IANA zone name |
| `broker_utc_offset_minutes` | smallint | derived offset, −840…840 |
| `is_active` | boolean | retired accounts stay listed |
| `created_at`, `updated_at` | datetime | UTC |

### `TradingSetup` (`journal_tradingsetup`)

`id`, `name` (unique, case-insensitive), `description`, `entry_rules`,
`confirmation_requirements`, `invalidation_rules`, `is_active`, timestamps. Free
text on purpose: no strategy is hardcoded.

### `Trade` (`journal_trade`)

`id`, `account` (FK, `PROTECT`), `setup` (FK, `PROTECT`, nullable), `symbol`,
`direction` (`BUY`/`SELL`), `timeframe`, `status` (`OPEN`/`CANCELLED`),
`source` (`MANUAL`/`IMPORTED`), the plan fields (`market_direction`,
`liquidity_context`, `market_structure`, `entry_reason`, `entry_emotion`,
`confidence` 1–5, `planned_entry`, `planned_stop_loss`, `planned_take_profit`,
`planned_risk_percentage`, `planned_risk_amount`, `planned_volume`), the review
fields (`exit_reason`, `plan_followed`, `reflection`, `lessons_learned`) and
timestamps.

Positive-value and range checks apply to every planned number. `status` is
deliberately limited to what is stored: open/closed/partial are derived from
executions by the lifecycle service, not written here.

### `TradeExecution` (`journal_tradeexecution`)

`id`, `account` (FK, `PROTECT`), `trade` (FK, `CASCADE`), `external_deal_ticket`,
`external_order_ticket`, `external_position_id`, `deal_direction`, `entry_classification`
(`IN`/`OUT`), `price`, `volume`, `commission`, `swap`, `fee`, `profit`,
`executed_at`, `source` (`MANUAL`/`IMPORTED`), `import_batch` (FK, `PROTECT`,
nullable), `raw_source_data` (JSON), timestamps.

Constraints: unique `(account, external_deal_ticket)` for non-empty tickets,
positive price and volume, valid enums, and a source/import-batch pairing rule
(`execution_source_matches_import_batch`) so an execution cannot claim to be
imported without a batch, or manual with one.

### `TradeEvent` (`journal_tradeevent`)

`id`, `trade` (FK, `CASCADE`), `event_type` (stop/target change, size change,
intervention, mistake, note), `value_unit` (`PRICE`/`VOLUME`/`NONE`),
`previous_value`, `new_value`, `mistake_type`, `note`, `occurred_at`,
`created_at`. A `NONE` event must have no values; a priced or sized event must
carry them.

### `TradeAttachment` (`journal_tradeattachment`)

`id`, `trade` (FK, `CASCADE`), `stage` (`BEFORE`/`DURING`/`AFTER`), `file`
(upload path `attachments/<uuid>.<ext>`), `original_filename`, `content_type`
(one of the four supported image types), `file_size` (1 B – 10 MiB), `checksum`
(SHA-256), `caption`, `sort_order`, `created_at`.

### `ImportBatch` (`imports_importbatch`)

`id`, `account` (FK, `PROTECT`), `original_filename`, `stored_file`
(`imports/<uuid>.csv`), `checksum`, `parser_identifier`, `parser_version`,
`status` (`PENDING`/`PARSED`/`PREVIEWED`/`COMMITTED`/`FAILED`/`ABANDONED`),
counts (`records_processed`, `executions_created`, `trades_created`,
`duplicates_skipped`, `failed_records`), `errors`, `warnings`, the staging fields
(`header_preview`, `encoding`, `total_rows`, `rows_parsed`, `rows_failed`,
`first_sample_row`), the two skip flags, and `created_at`.

## Deletion rules

| Relation | On delete | Reason |
|---|---|---|
| account → trades, executions, batches | `PROTECT` | account history must survive |
| setup → trades | `PROTECT` | setups are deactivated, never removed |
| trade → executions, events, attachments | `CASCADE` | nothing outlives its trade |
| batch → executions | `PROTECT` | an import audit row cannot vanish under imported trades |

There is no delete endpoint for trades, accounts, setups or batches. Attachment
and manual-execution deletion go through services; attachment files are removed
after the row commits.

## Indexes

Account name, setup name, trade `created_at`, `symbol`, `account + created_at`,
execution `(trade, executed_at)`, deal ticket (`account, ticket`) uniqueness,
event `(trade, occurred_at)` and `event_type`, attachment
`(trade, stage, sort_order)`, batch `(account, created_at)` and `status`.

## Migrations

| App | Migrations |
|---|---|
| accounts | `0001_initial` |
| journal | `0001_initial`, `0002_alter_tradeattachment_options` |
| imports | `0001_initial`, `0002_add_batch_staging_fields`, `0003_remove_importbatch_imports_imp_batch_s_95e43b_idx_and_more` |
| analytics | none (no models) |
| backup | none (no models) |

`python manage.py makemigrations --check` reports "No changes detected" on the
current schema. Apply with `python manage.py migrate`.

## Derived, not stored

Trade lifecycle state, open/closed volume, VWAP entry and exit, net P&L, outcome,
R-multiple, drawdown, streaks, equity curve and every analytics metric are
computed from the stored rows on each request. No aggregate or snapshot table
exists, so a correction to an execution immediately changes every report.

## Integrity

- SQLite runs with foreign keys enforced by Django, and every write path
  validates through models or services (`full_clean`).
- `check` constraints back all enum, range and pairing rules; they are enforced
  by the database, not only by Python.
- Multi-row writes (executed-trade logging, import commit, attachment creation)
  run in transactions; an import commit failure leaves no trades or executions.
- `PRAGMA integrity_check` is part of snapshot verification, so a damaged
  database cannot be restored silently.

The database file is backed up and restored by the commands in
[`backup-and-recovery.md`](backup-and-recovery.md). Do not copy `db.sqlite3` while
the server is writing: that is why the backup command uses SQLite's online backup
API instead of a file copy.
