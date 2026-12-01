# TradeLedger — Stage 0 Report

**Foundation audit, architecture confirmation, field-level schema specification,
decision register and implementation plan.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 0 — Foundation audit and implementation plan |
| Status | COMPLETE — awaiting schema approval only |
| Baseline document | `TRADELEDGER_SKILL.md` (authoritative specification, in repo root) |
| Code changed | None. No models, migrations, views or templates created. |
| Authorised stages | Stage 0 only |

This report is the Stage 0 deliverable package. It is not an implementation.
Nothing described here exists in code yet. Stage 1 may not begin until the user
approves the schema and authorises Stage 1 explicitly.

---

## 1. Foundation audit

### 1.1 Method

Every claim below was produced by running commands in
`C:/Users/HP/Desktop/TradeLedger` during this session, not recalled from memory.
Commands and their actual output are quoted.

### 1.2 Environment

```
$ pwd
/c/Users/HP/Desktop/TradeLedger

$ ./.venv/Scripts/python.exe -c "import django,sys;print(sys.version);print(django.get_version())"
3.13.7 (tags/v3.13.7:bcee3c3, Aug 14 2025, 14:15:11) [MSC v.1944 64 bit (AMD64)]
6.0.1

$ cat requirements.txt
Django==6.0.1
```

Python 3.13.7, Django 6.0.1, single pinned dependency. No third-party packages
installed for the project. No requirement conflicts with §4 of the skill.

### 1.3 Structure

```
$ ls -a
.  ..  .gitignore  .venv  apps  config  db.sqlite3  manage.py  media
PROJECT_CONTRACT.md  README.md  requirements.txt  static  templates
```

`templates/`, `static/{css,images,js}/` and `media/` exist and are empty except
for `.gitkeep` markers. `apps/` contains `accounts`, `analytics`, `imports`,
`journal`, each with `__init__.py`, `apps.py`, `models.py`, `migrations/`,
and no `views.py`, `forms.py`, `services.py`, `urls.py` or tests.

### 1.4 Settings (`config/settings.py`)

| Item | Verified value | Assessment |
|---|---|---|
| `INSTALLED_APPS` | Django contrib apps + `apps.accounts`, `apps.journal`, `apps.imports`, `apps.analytics` | Correct app registration, uses `apps.<name>` paths matching `AppConfig.name` |
| `DATABASES` | `django.db.backends.sqlite3`, `BASE_DIR / "db.sqlite3"` | Matches §4 |
| `TEMPLATES` | `DIRS = [BASE_DIR / "templates"]`, `APP_DIRS = True`, `request` context processor | Matches required layout |
| `STATIC_URL` / `STATICFILES_DIRS` / `STATIC_ROOT` | `/static/`, `BASE_DIR / "static"`, `BASE_DIR / "staticfiles"` | Correct for local development |
| `MEDIA_URL` / `MEDIA_ROOT` | `/media/`, `BASE_DIR / "media"` | Local filesystem storage, matches §4 |
| `USE_TZ` | `True` | Required for UTC storage of broker timestamps |
| `TIME_ZONE` | `Africa/Lagos` | Display timezone; storage remains UTC |
| `DEFAULT_AUTO_FIELD` | `BigAutoField` | All seven models use `id` BIGINT |
| `SECRET_KEY` | `DJANGO_SECRET_KEY` env var, insecure dev default | Acceptable for local V1, documented as limitation |
| `DEBUG` | `DJANGO_DEBUG` env var, default `True` | Acceptable for local V1 |
| `ALLOWED_HOSTS` | `DJANGO_ALLOWED_HOSTS`, default `127.0.0.1,localhost` | Local only |
| Auth password validators | Django defaults | No user-facing auth required in V1 |

`config/urls.py` registers `admin/` only, plus `static()` media serving when
`DEBUG`. No application URLs exist yet. No CSRF exemption or security
loosening exists.

### 1.5 Database and migrations

```
$ ./.venv/Scripts/python.exe manage.py check
System check identified no issues (0 silenced).

$ ./.venv/Scripts/python.exe manage.py showmigrations accounts journal imports analytics
accounts   (no migrations)
journal    (no migrations)
imports    (no migrations)
analytics  (no migrations)
```

`db.sqlite3` tables: `auth_group`, `auth_group_permissions`, `auth_permission`,
`auth_user`, `auth_user_groups`, `auth_user_user_permissions`,
`django_admin_log`, `django_content_type`, `django_migrations`,
`django_session`, `sqlite_sequence`. These are Django's own tables only; no
application table exists and no user financial data exists.

### 1.6 Models, tests, version control

- `apps/*/models.py` each contain a single placeholder comment. Unmodified.
- No test modules anywhere in the project. `manage.py test` has never been run.
- Git is **not** initialised: `git status` → `fatal: not a git repository`.
  Per §5 Git initialisation *may* be included in Stage 0 but was **not**
  performed, because the user had previously instructed that nothing be
  created or initialised without approval. It remains a recommended, unapproved
  action (see §13, item G).
- `README.md` describes the foundation only and correctly claims no features.
- `.gitignore` ignores `db.sqlite3`, `.venv/`, `.env`, `media/*` (except
  `media/.gitkeep`) — consistent with the local-first design.

### 1.7 Foundation audit conclusion

The foundation matches §5 of the skill. No foundation repair is required, no
file was changed during the audit, and no dependency needs adding for V1.
There is nothing to migrate and no data at risk.

---

## 2. Architecture confirmation

Modular Django monolith, four apps, unchanged from the skill's division:

| App | Owns | Does not own |
|---|---|---|
| `apps.accounts` | `TradingAccount` model, account forms/views, account-scoped reporting scope selection, broker timezone configuration | Trades, executions, P&L |
| `apps.journal` | `TradingSetup`, `Trade`, `TradeExecution`, `TradeEvent`, `TradeAttachment`, lifecycle service, journal forms/views/templates | CSV parsing, aggregation reporting |
| `apps.imports` | `ImportBatch`, CSV parsers, preview/reconciliation/commit services, import views | Trade lifecycle rules, P&L maths |
| `apps.analytics` | Read-only analytics services and (from Stage 10) dashboard/analytics views | Persistence of analytics results |

Layering rules that will be enforced in code review:

```
models      persistence, relationships, field-level validation, constraints
services    transactions, lifecycle, financial maths, import commit, deletion
forms       user input validation, field presentation
views       request handling, permission/scope, orchestration, messages
templates   presentation only, no business logic
```

- `apps/journal/services/` will hold `lifecycle.py`, `executions.py`,
  `deletion.py`; `apps/analytics/services/` will hold `financial.py`,
  `performance.py`, `behaviour.py` in their respective stages.
- Cross-app dependencies point one way: `imports → journal` (imports create
  trades/executions through journal services), `analytics → journal + accounts`,
  `journal → accounts`. No reverse imports (avoids circular dependencies).
- Financial maths lives once, in `analytics/services/financial.py`, and is
  called by journal views, import preview and analytics. No duplicate formulas.
- Database access uses the ORM only. No raw SQL except where SQLite requires it
  in the backup stage, and none is expected before Stage 13.
- `Decimal` everywhere for money, price, volume, percentage. No `float`
  arithmetic on financial data, no `F()`/`ExpressionWrapper` arithmetic on
  decimal aggregates where precision could be lost — values are aggregated with
  `Decimal` in Python or `Sum()` returning `Decimal`.
- No analytics persistence models in V1 (skill §7). Everything derived per
  request. If performance later requires caching, it needs approval.

Model placement is fixed:

| Model | App |
|---|---|
| `TradingAccount` | `apps.accounts` |
| `TradingSetup` | `apps.journal` |
| `Trade` | `apps.journal` |
| `TradeExecution` | `apps.journal` |
| `TradeEvent` | `apps.journal` |
| `TradeAttachment` | `apps.journal` |
| `ImportBatch` | `apps.imports` |

`TradeExecution.import_batch` therefore points from `journal` to `imports`,
while `imports` services call into `journal`. `imports.models` importing
`journal.models` is avoided by using a string model reference
(`"imports.ImportBatch"`) on the FK, so module-level imports stay one-way.

---

## 3. Written relationship specification

```
TradingAccount 1 ──< Trade                 (PROTECT)
TradingAccount 1 ──< TradeExecution        (PROTECT, must equal trade.account)
TradingAccount 1 ──< ImportBatch           (PROTECT)

TradingSetup   1 ──< Trade                 (PROTECT, nullable)

Trade          1 ──< TradeExecution        (CASCADE)
Trade          1 ──< TradeEvent            (CASCADE)
Trade          1 ──< TradeAttachment       (CASCADE)

ImportBatch    1 ──< TradeExecution        (PROTECT, nullable; required when source=IMPORTED)
```

Cardinalities and rules:

- One account holds many trades, many executions and many import batches.
- One trade belongs to exactly one account and (optionally) one setup.
- One trade has zero or more executions, events and attachments.
- One execution belongs to exactly one trade and exactly one account, equal to
  the trade's account.
- One imported execution belongs to exactly one import batch; a manual execution
  has no batch.
- One setup is referenced by many trades; setups are never hard-deleted while
  referenced (`PROTECT`), which is how "setup deletion must not silently erase
  historical trade associations" is satisfied — deactivation is the V1 path.
- Accounts are never hard-deleted while they own trades, executions or batches
  (`PROTECT`); deactivation is the V1 path, satisfying "account deletion must
  not silently destroy financial history".
- No self-referencing FKs, no M2M relations, no generic-content-type relations
  in V1. A netting reversal is *not* a relation between trades: it stays one
  trade, per skill §7 Model 3.

---

## 4. Field-level schema specification

Conventions used in every model below:

- `id` = `BigAutoField` primary key.
- Timestamps are `DateTimeField` with `USE_TZ=True`; stored UTC, displayed in
  `TIME_ZONE` unless a broker interpretation is involved.
- `created_at` = `auto_now_add=True`; `updated_at` = `auto_now=True`.
- All decimal fields are `DecimalField`; `null=True` means "unknown / not
  recorded" and is deliberately distinct from `0`.
- `blank=True` on text fields means "may be left empty in a form".
- No field is added beyond the skill's required-field lists. Where the skill
  says "where applicable" or "configuration", the concrete representation is
  proposed below and marked **(needs approval)**.

### 4.1 Decimal precision standard (needs approval, Q3)

| Quantity | Field type | Rationale |
|---|---|---|
| Money / account currency | `DecimalField(max_digits=18, decimal_places=2)` | Account-currency amounts with cents |
| Prices (entry, SL, TP, execution) | `DecimalField(max_digits=18, decimal_places=5)` | FX 3- and 5-decimal quoting, plus indices/metals |
| Lot volume | `DecimalField(max_digits=12, decimal_places=4)` | MT5 lot steps down to 0.0001 |
| Risk percentage | `DecimalField(max_digits=6, decimal_places=3)` | e.g. `0.500`, `100.000` |
| Confidence | `PositiveSmallIntegerField` 1–5 | Ordinal scale, validated |

Present amounts with `quantize(Decimal("0.01"))` for display only; stored
broker values are never re-rounded.

### 4.2 `TradingAccount` (`apps/accounts/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `name` | `CharField(100)` | no | — | Case-insensitively unique |
| `broker` | `CharField(100)` | no | — | Free text |
| `account_identifier` | `CharField(64)` | no | — | Broker login/account number, free text, not unique |
| `account_currency` | `CharField(3)` | no | — | ISO-4217, uppercased on save, validated against a fixed set |
| `account_type` | `CharField(8)` | no | `DEMO` | `DEMO`, `LIVE`, `FUNDED` |
| `initial_balance` | `Decimal(18,2)` | no | — | `>= 0`, validated |
| `broker_timezone` | `CharField(64)` | no | `"Etc/GMT+2"` | IANA name, validated with `zoneinfo.ZoneInfo` |
| `broker_utc_offset_minutes` | `SmallIntegerField` | yes | `null` | When set, overrides `broker_timezone` with a fixed offset |
| `is_active` | `BooleanField` | no | `True` | Deactivate instead of delete |
| `created_at` / `updated_at` | `DateTimeField` | no | auto | |

Constraints / indexes:

- `UniqueConstraint(Lower("name"), name="uniq_account_name_ci")` — case-insensitive
  name uniqueness on SQLite.
- `CheckConstraint(initial_balance >= 0)`.
- `CheckConstraint(account_type IN (...))` implicitly via choices; explicit check
  added for `broker_utc_offset_minutes` between `-840` and `+840`.
- Index on `(is_active, name)` for listing.

Rationale for timezone representation: the skill requires "broker timezone/offset
configuration" that "must support historical offset changes". An IANA name gives
DST-correct historical offsets for brokers that follow a real zone (most `GMT+2/+3`
brokers). Brokers that hard-switch server time on an arbitrary date cannot be
modelled by one field; V1 handles that by splitting the CSV at the transition and
importing in two batches with the account's offset temporarily configured for
each side (already agreed as D13, and permitted by the skill's §11 timezone
guidance). This is documented as a V1 limitation. A fixed-offset-only design was
rejected because it silently mis-handles DST brokers for half the year.

Currency immutability is **not** a database constraint (it would require a
trigger or a cross-table check). It is enforced in the account form and in
`accounts.services.update_account`, which refuses a currency change when
`TradeExecution.objects.filter(account=...).exists()`, and is covered by tests.

### 4.3 `TradingSetup` (`apps/journal/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `name` | `CharField(100)` | no | — | Unique case-insensitively |
| `description` | `TextField(blank=True)` | no | `""` | |
| `entry_rules` | `TextField(blank=True)` | no | `""` | |
| `confirmation_requirements` | `TextField(blank=True)` | no | `""` | |
| `invalidation_rules` | `TextField(blank=True)` | no | `""` | |
| `is_active` | `BooleanField` | no | `True` | |
| `created_at` / `updated_at` | `DateTimeField` | no | auto | |

Constraints: `UniqueConstraint(Lower("name"))`, `CheckConstraint` for non-blank
name after strip. `Trade.setup` uses `on_delete=PROTECT`, so a referenced setup
cannot be deleted; the UI offers deactivation only.

### 4.4 `Trade` (`apps/journal/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `account` | `FK(TradingAccount)` | no | — | `PROTECT`; immutable once executions exist |
| `setup` | `FK(TradingSetup)` | yes | `null` | `PROTECT`, `blank=True` |
| `symbol` | `CharField(20)` | no | — | Uppercased on save; e.g. `EURUSD` |
| `direction` | `CharField(4)` | no | — | `BUY`, `SELL` |
| `timeframe` | `CharField(3)` | no | — | `M1 M5 M15 M30 H1 H4 D1 W1 MN` **(needs approval, Q1)** |
| `status` | `CharField(9)` | no | `PLANNED` | Stored values only `PLANNED`, `CANCELLED` |
| `source` | `CharField(8)` | no | `MANUAL` | `MANUAL`, `IMPORTED`; a trade holding imported executions must be marked `IMPORTED` |
| `market_direction` | `TextField(blank=True)` | no | `""` | Bias/context narrative |
| `liquidity_context` | `TextField(blank=True)` | no | `""` | |
| `market_structure` | `TextField(blank=True)` | no | `""` | |
| `entry_reason` | `TextField(blank=True)` | no | `""` | |
| `entry_emotion` | `CharField(12)` | yes | `null` | Fixed taxonomy **(needs approval, Q1)** |
| `confidence` | `PositiveSmallIntegerField` | yes | `null` | 1–5 validated |
| `planned_entry` | `Decimal(18,5)` | yes | `null` | `> 0` when present |
| `planned_stop_loss` | `Decimal(18,5)` | yes | `null` | `> 0` when present |
| `planned_take_profit` | `Decimal(18,5)` | yes | `null` | `> 0` when present |
| `planned_risk_percentage` | `Decimal(6,3)` | yes | `null` | `> 0`, `<= 100` |
| `planned_risk_amount` | `Decimal(18,2)` | yes | `null` | `> 0`; sole R denominator |
| `planned_volume` | `Decimal(12,4)` | yes | `null` | `> 0` |
| `exit_reason` | `CharField(12)` | yes | `null` | Fixed taxonomy **(needs approval, Q1)** |
| `plan_followed` | `BooleanField` | yes | `null` | `null` = not yet assessed |
| `reflection` | `TextField(blank=True)` | no | `""` | |
| `lessons_learned` | `TextField(blank=True)` | no | `""` | |
| `created_at` / `updated_at` | `DateTimeField` | no | auto | |

Constraints / indexes:

- `CheckConstraint(direction IN ('BUY','SELL'))`, `CheckConstraint(status IN
  ('PLANNED','CANCELLED'))`, `CheckConstraint(source IN ('MANUAL','IMPORTED'))`.
- `CheckConstraint(confidence IS NULL OR confidence BETWEEN 1 AND 5)`.
- `CheckConstraint(planned_risk_percentage IS NULL OR (planned_risk_percentage > 0
  AND planned_risk_percentage <= 100))`.
- Positivity checks on the four planned price/volume/amount fields.
- Index `(account, created_at)`, `(account, symbol)`, `(status, source)`,
  `(setup)`.
- No stored lifecycle column and no stored P&L column: both are derived
  (skill §7, §10). This is deliberate, not an omission.

`status` semantics: it records *intent*, not lifecycle. `PLANNED` = not cancelled;
`CANCELLED` = abandoned. Whether a `PLANNED` trade is actually a plan, open, or
closed is derived (§5). A trade with executions may not be set to `CANCELLED`;
the service rejects it.

Cancelled-trade contradiction rule: a cancelled trade may not have executions.
Enforcement is service-level (cross-table), tested in Stage 2, since SQLite
cannot express it as a table constraint.

### 4.5 `TradeExecution` (`apps/journal/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `account` | `FK(TradingAccount)` | no | — | `PROTECT`; must equal `trade.account` |
| `trade` | `FK(Trade)` | no | — | `CASCADE`, related name `executions` |
| `external_deal_ticket` | `CharField(64)` | no | `""` | Blank for manual executions |
| `external_order_ticket` | `CharField(64)` | no | `""` | |
| `external_position_id` | `CharField(64)` | no | `""` | Preserved for reversal/episode traceability |
| `deal_direction` | `CharField(4)` | no | — | `BUY`, `SELL` |
| `entry_classification` | `CharField(6)` | no | — | `IN`, `OUT`, `INOUT`, `OUT_BY` |
| `price` | `Decimal(18,5)` | no | — | `> 0` |
| `volume` | `Decimal(12,4)` | no | — | `> 0` |
| `commission` | `Decimal(18,2)` | no | `0` | Signed, broker-reported, not inverted |
| `swap` | `Decimal(18,2)` | no | `0` | Signed |
| `fee` | `Decimal(18,2)` | no | `0` | Signed |
| `profit` | `Decimal(18,2)` | no | `0` | Signed, broker-reported |
| `executed_at` | `DateTimeField` | no | — | UTC. Manual: user-entered; import: broker time interpreted then stored UTC |
| `source` | `CharField(8)` | no | `MANUAL` | `MANUAL`, `IMPORTED` |
| `import_batch` | `FK(ImportBatch)` | yes | `null` | `PROTECT`, `"imports.ImportBatch"`; required when `source=IMPORTED` |
| `raw_source_data` | `JSONField` | yes | `null` | Original CSV row, values as strings |
| `created_at` / `updated_at` | `DateTimeField` | no | auto | |

Constraints / indexes:

- `UniqueConstraint(fields=["account","external_deal_ticket"],
  condition=~Q(external_deal_ticket=""), name="uniq_execution_account_deal_ticket")`
  — account-scoped, not trade-scoped, blank tickets exempt, same ticket allowed
  in a different account.
- `CheckConstraint(price > 0)`, `CheckConstraint(volume > 0)`.
- `CheckConstraint(source IN ('MANUAL','IMPORTED'))`,
  `CheckConstraint(deal_direction IN ('BUY','SELL'))`,
  `CheckConstraint(entry_classification IN ('IN','OUT','INOUT','OUT_BY'))`.
- `CheckConstraint((source='MANUAL' AND import_batch_id IS NULL) OR
  (source='IMPORTED' AND import_batch_id IS NOT NULL))` — makes "manual must not
  falsely claim import provenance" and "imported must reference a batch" a
  database guarantee rather than a convention.
- Index `(trade, executed_at)`, `(account, executed_at)`, `(import_batch)`.

Account consistency is application-enforced: `clean()` rejects
`account_id != trade.account_id` when `trade_id` is set, and every write path
(manual execution form, import commit, correction) calls the journal execution
service which runs `full_clean()` inside the transaction. Bulk create is used
only by the import commit, which validates the whole batch first and then inserts
rows whose `account_id` is taken from the trade itself rather than from CSV
input. A composite FK is deliberately not added (skill §7 permits application
enforcement on SQLite). Covered by tests in Stages 1, 2 and 7.

### 4.6 `TradeEvent` (`apps/journal/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `trade` | `FK(Trade)` | no | — | `CASCADE`, related name `events` |
| `event_type` | `CharField(24)` | no | — | `SL_CHANGE`, `TP_CHANGE`, `POSITION_SIZE_CHANGE`, `INTERVENTION`, `MISTAKE`, `NOTE` |
| `value_unit` | `CharField(6)` | no | `NONE` | `PRICE`, `VOLUME`, `NONE` |
| `previous_value` | `Decimal(18,5)` | yes | `null` | Meaning depends on unit |
| `new_value` | `Decimal(18,5)` | yes | `null` | |
| `mistake_type` | `CharField(20)` | no | `""` | Required when `event_type=MISTAKE`, else `""` |
| `note` | `TextField(blank=True)` | no | `""` | |
| `occurred_at` | `DateTimeField` | no | — | UTC |
| `created_at` | `DateTimeField` | no | auto | |

Validation matrix, enforced in `clean()` (and therefore in every service):

| `event_type` | Required unit | `new_value` | `previous_value` | `mistake_type` |
|---|---|---|---|---|
| `SL_CHANGE` | `PRICE` | required, `> 0` | optional, `> 0` | must be empty |
| `TP_CHANGE` | `PRICE` | required, `> 0` | optional, `> 0` | must be empty |
| `POSITION_SIZE_CHANGE` | `VOLUME` | required, `> 0` | optional, `> 0` | must be empty |
| `INTERVENTION` | `NONE` | must be null | must be null | must be empty |
| `MISTAKE` | `NONE` | must be null | must be null | required, taxonomy value |
| `NOTE` | `NONE` | must be null | must be null | must be empty |

Constraints / indexes: `CheckConstraint(value_unit IN (...) and event_type IN (...))`,
`CheckConstraint((value_unit='NONE') = (previous_value IS NULL AND new_value IS
NULL))`, index `(trade, occurred_at)`, `(event_type)`.
"SL/TP change new values must be valid" is read as: numeric, positive, and
plausible for the trade's symbol; V1 validates numeric positivity and, when
`trade.planned_stop_loss`/`planned_take_profit` exist, requires the new value to
be on the correct side of the recorded entry for the trade direction (a SL for a
BUY must be below entry). That last rule is a **proposal (Q5)** because the skill
does not state it explicitly; if unapproved, only positivity is enforced.

### 4.7 `TradeAttachment` (`apps/journal/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `trade` | `FK(Trade)` | no | — | `CASCADE`, related name `attachments` |
| `stage` | `CharField(6)` | no | — | `BEFORE`, `DURING`, `AFTER` |
| `file` | `FileField(upload_to=...)` | no | — | `attachments/YYYY/MM/<uuid4hex>.<ext>` |
| `original_filename` | `CharField(255)` | no | — | Sanitised basename only |
| `content_type` | `CharField(100)` | no | — | Detected from signature, not from the browser |
| `file_size` | `BigIntegerField` | no | — | Bytes, `> 0`, `<= 10485760` |
| `checksum` | `CharField(64)` | no | — | SHA-256 hex of stored bytes |
| `caption` | `CharField(255, blank=True)` | no | `""` | |
| `sort_order` | `PositiveIntegerField` | no | `0` | Ordering within stage |
| `created_at` | `DateTimeField` | no | auto | |

Constraints / indexes: `CheckConstraint(stage IN (...))`,
`CheckConstraint(file_size > 0 AND file_size <= 10485760)`,
`CheckConstraint(content_type IN ('image/png','image/jpeg','image/gif','image/webp'))`,
index `(trade, stage, sort_order)`.

Upload handling (implemented in Stage 5, specified now): the uploaded stream is
read once, size-capped before reading past the limit, signature-sniffed from the
first bytes (PNG `\x89PNG\r\n\x1a\n`, JPEG `\xFF\xD8\xFF`, GIF `GIF87a/GIF89a`,
WebP `RIFF....WEBP`), hashed, then saved under a UUID filename with the extension
derived from the detected type. No Pillow. No user-supplied path component is
ever used in the storage path. Deletion removes the file after the row is
deleted, inside `transaction.on_commit`, and tolerates an already-missing file.

### 4.8 `ImportBatch` (`apps/imports/models.py`)

| Field | Type | Null | Default | Notes |
|---|---|---|---|---|
| `account` | `FK(TradingAccount)` | no | — | `PROTECT` |
| `original_filename` | `CharField(255)` | no | — | Sanitised basename |
| `stored_file` | `FileField(upload_to=...)` | no | — | `imports/YYYY/MM/<uuid4hex>.csv` |
| `checksum` | `CharField(64)` | no | — | SHA-256, `db_index=True`, not unique |
| `parser_identifier` | `CharField(64)` | no | — | e.g. `mt5_history_deals` |
| `parser_version` | `CharField(16)` | no | — | e.g. `1.0.0` |
| `status` | `CharField(10)` | no | `PENDING` | `PENDING`, `PARSED`, `PREVIEWED`, `COMMITTED`, `FAILED`, `ABANDONED` |
| `records_processed` | `PositiveIntegerField` | no | `0` | |
| `executions_created` | `PositiveIntegerField` | no | `0` | |
| `trades_created` | `PositiveIntegerField` | no | `0` | |
| `duplicates_skipped` | `PositiveIntegerField` | no | `0` | |
| `failed_records` | `PositiveIntegerField` | no | `0` | |
| `errors` | `JSONField` | no | `list` | `[{"row": n, "message": "..."}]` |
| `warnings` | `JSONField` | no | `list` | Same shape |
| `created_at` | `DateTimeField` | no | auto | |

Constraints / indexes: `CheckConstraint(status IN (...))`, index `(account,
-created_at)`, index `(checksum)` (already `db_index`), index `(status)`.

Stage 7 note: per-group exclusions are decided in the preview request, not stored
as a new model. The preview is re-derived deterministically from the retained CSV
plus the current database, and committed rows keep `import_batch` attribution, so
an excluded group is reconstructible as "present in the file, absent from the
batch's created rows". If a persisted exclusion record turns out to be necessary
for the audit trail, that is a Stage 7 schema change and will be requested
explicitly rather than slipped in.

---

## 5. Lifecycle rules (derived, no stored state)

Let `entries` = executions with `entry_classification` in {`IN`, `INOUT`} and
`exits` = executions in {`OUT`, `INOUT`, `OUT_BY`}. Signed entry volume is
`+volume` for `deal_direction=BUY`, `-volume` for `SELL`. Net position is the
running sum of signed volumes in `executed_at` order (ties broken by `id`).

| Derived state | Rule |
|---|---|
| `CANCELLED` | `trade.status = CANCELLED`. Requires zero executions. |
| `PLANNED` | `status = PLANNED`, zero entries and zero exits |
| `OPEN` | `status = PLANNED`, entries exist, no exit executed, `exit_volume = 0` |
| `PARTIALLY_ENTERED` | no exits and `entry_volume < planned_volume` when `planned_volume` is recorded |
| `FULLY_ENTERED` | no exits and `planned_volume` recorded and `entry_volume >= planned_volume` |
| `PARTIALLY_EXITED` | `0 < closed_volume < entry_volume` |
| `CLOSED` | `entry_volume > 0` and `closed_volume >= entry_volume` (and net position returned to zero, or explicitly closed by `OUT_BY`) |
| `INVALID` | execution sequence cannot be reconciled (e.g. exit volume exceeds entry volume, or net position sign flips unexpectedly) — surfaced for correction, never reported as a valid state |

Deliberate choices:

- `OPEN` and `PARTIALLY_ENTERED` are distinguished only when `planned_volume`
  exists; without a planned size, `OPEN` is used for "entered, nothing exited".
  The skill lists both states and says exact semantics belong to the lifecycle
  service; this is that definition.
- When `planned_volume` is absent, a full-vs-partial *entry* judgement is
  impossible and is never guessed.
- `CLOSED` uses executed volumes, not a broker "closed" flag and not a single
  row. A position closed by an opposite `INOUT`/`OUT_BY` deal counts as closed.
- Reversal episode: a trade is a reversal episode when the cumulative signed
  volume changes sign at any point (position flips through zero). It is
  **derived**, not stored, and is excluded from directional analytics by default
  while its realised P&L remains in total performance. The count of excluded
  episodes is always shown.
- A trade with more than one symbol or more than one account is impossible by
  schema; a trade with executions on both sides that never flattens is `OPEN`
  with a reversal flag, not `INVALID`.
- Cancellation is only ever set by an explicit service call; it never happens
  automatically from execution data.

Stage 2 implements `derive_lifecycle(trade) -> LifecycleState` plus
`derive_position(trade) -> PositionSummary` in `apps/journal/services/lifecycle.py`,
with tests for every row above plus empty, mixed, sequence-broken and
reversal cases. Views never compute state themselves.

---

## 6. Financial calculation definitions

Implemented in Stage 8 in `apps/analytics/services/financial.py`; used by the
journal views and the import preview. All values `Decimal`, no floats.

**Per execution contribution**

```
net_contribution = profit + commission + swap + fee
```

Sign convention: values are taken exactly as recorded/reported; MT5 reports costs
as negative numbers, so no sign inversion is applied anywhere. Manual entry uses
the same convention and the form labels state it. If a future export is found to
report costs as positive, the parser detects and rejects it rather than silently
negating (Stage 6).

**Aggregation** (`TradeFinancials` value object)

- `entry_volume = Σ volume of entries`; `exit_volume = Σ volume of exits`.
- `vwap_entry = Σ(price·volume)/entry_volume` (entries).
- `vwap_exit = Σ(price·volume)/exit_volume` (exits).
- `gross_profit = Σ profit` (all executions of the trade).
- `commission`, `swap`, `fee` = separate sums, plus `net_pnl = Σ net_contribution`.
- `realised_pnl` = net P&L attributed to closed volume (equals `net_pnl` when
  `CLOSED`; partial when `PARTIALLY_EXITED`).
- `outcome`: `WIN` if `net_pnl > 0`; `LOSS` if `net_pnl < 0`; `BREAKEVEN` if
  `quantize(net_pnl, "0.01") == 0`. Tolerance is exactly one cent in account
  currency — the smallest representable money unit — because inventing a wider
  "near breakeven" band would change reported win rate without authority.
- `r_multiple = net_pnl / planned_risk_amount` only when
  `planned_risk_amount` is present and `> 0` and the risk is the initial planned
  risk. Otherwise `r_multiple = None` and the UI states why. Realised loss is
  never substituted as the denominator.
- `planned_rr = |planned_take_profit - planned_entry| /
  |planned_entry - planned_stop_loss|` when all three are present and
  `planned_entry != planned_stop_loss`, else `None`.
- `duration = last(executed_at) - first(executed_at)` for the trade's executions.

**Reversal economics**: broker `profit` per deal stays authoritative and is never
split or duplicated. A reversal trade reports its broker-reported net P&L in
overall performance and is excluded from directional win-rate/R aggregation by
default; the exclusion count is displayed. No synthetic profit allocation is
persisted.

**Drawdown, streaks, expectancy, profit factor** (Stage 9): computed on
chronologically ordered closed trades using running cumulative net P&L;
`profit_factor = gross_profit / |gross_loss|` returning `None` when
`gross_loss == 0`; `expectancy = net_pnl / closed_trade_count` with count shown;
`average_r` / `total_r` only over trades that have a defined R. Every metric
returns a `value` plus `sample_size` and a `reason` when `None`.

**Currency**: all per-account maths stays in `account_currency`. Cross-account
aggregation compares currencies and, when more than one currency is present,
returns per-currency totals and refuses a single blended number rather than
inventing a conversion rate.

---

## 7. Import rules

Formats to support in Stage 6: MT5 "History" exports of deals — both the
tab-separated and comma/semicolon-separated variants, with the standard columns
`Time, Deal, Symbol, Type, Direction, Volume, Price, Order, Commission, Swap,
Profit, Balance, Comment`. Exact header sets and variants are finalised against a
real export supplied by the user at Stage 6; the parser detects by header
signature, not by file extension or by assuming one layout.

Rules that Stage 6/7 must satisfy (from skill §11):

1. Required headers present, else reject the file with an explicit message.
2. Numeric fields parsed with `Decimal` after normalising locale separators;
   a bad value invalidates that row, never the whole file silently.
3. Timestamps parsed in the account's broker timezone/offset, converted to UTC.
   Unknown/invalid offsets fail the row.
4. Account context is chosen by the user, never inferred from the CSV.
5. Currency: ambiguous or mixed-currency exports are rejected.
6. Deal tickets unique per account; duplicates skipped and counted.
7. `IN/OUT/INOUT/OUT_BY` mapped from the broker's Type/Direction semantics;
   unknown values are unsupported rows.
8. Cross-position `OUT_BY` that would require duplicate deal rows is rejected at
   preview with the offending rows named.
9. Preview reports file info, parser, counts, duplicates, overlaps, conflicts,
   warnings, position groups, and expected created records — and creates nothing.
10. Overlap = exact time-interval intersection on the same account and symbol
    between an imported position group and an existing manual trade's execution
    span; no tolerance.
11. Commit is one `transaction.atomic()` block; any failure rolls back rows and
    marks the batch `FAILED` with errors, increments nothing, and is not reported
    as success.
12. Re-import of the same file is safe: ticket uniqueness plus checksum-based
    batch lookup makes it a no-op apart from a new batch record.
13. The uploaded CSV is retained on disk and the batch row is the audit trail.

---

## 8. Deletion and correction policy (V1)

This is the "safe V1 policy for mixed-source records" the skill requires before
destructive operations are enabled. Proposed for approval (Q4).

- **Imported executions are never edited or deleted individually.** There is no
  UI path to do so, and the service rejects it.
- **Correction is delete-and-reimport at batch scope.** Correcting a bad
  timezone/offset import means: revert the affected import, then import the file
  again with corrected account timezone settings. Reverting is allowed only when
  every trade created by that batch contains nothing except that batch's
  executions — no manual executions, no events, no attachments, no reflection,
  lessons, `plan_followed` or `exit_reason` written after the import. If any such
  manual journal content exists, the revert is refused and the user is told which
  trades block it and what manual content they hold.
- **Trade deletion** is permitted only for trades with no imported executions.
  Deleting such a trade cascades to its own executions, events and attachments;
  attachment files are removed on commit; the operation is one transaction and
  requires typed confirmation.
- **Accounts and setups are never hard-deleted** while referenced (`PROTECT`);
  the UI offers deactivation. An account with no trades, executions or batches
  may be deleted.
- **Attachments** delete row-first, file-after-commit, tolerating missing files.
- Nothing in V1 performs silent destructive correction of mixed-source records.

---

## 9. Decision register

The skill resolves the decisions that were previously unknown. Status legend:
**Resolved** = answered by the skill text; **Proposed** = my concrete
recommendation, needs the user's approval before Stage 1.

| # | Decision | Status | Outcome |
|---|---|---|---|
| D1 | Delete policy for accounts/setups/trades | Resolved (skill §8) + policy proposed (§8 above) | `PROTECT` on accounts/setups/batches; cascade on trade children; batch-scoped revert only |
| D2 | Netting reversal identity | Resolved (skill §7) | One trade per episode; one row per deal ticket; source position IDs preserved; reversal derived from signed-volume sign change |
| D3 | Stored trade status values | Resolved | Only `PLANNED` and `CANCELLED` stored; everything else derived |
| D4 | Lifecycle state machine | Resolved + defined | See §5, including `INVALID` handling |
| D5 | Partial entry/exit representation | Resolved | Multiple `TradeExecution` rows; volume aggregation in services |
| D6 | Deal-ticket uniqueness scope | Resolved | `(account, external_deal_ticket)` conditional, blank exempt |
| D7 | Account consistency enforcement | Resolved | Application-level validation in services + `clean()`, tested; no composite FK |
| D8 | Financial values sign convention | Resolved + documented | Broker values preserved verbatim, summed; no inversion |
| D9 | R-multiple denominator | Resolved | `planned_risk_amount` only; `None` when absent |
| D10 | Outcome tolerance | Proposed | `WIN`/`LOSS`/`BREAKEVEN` at one-cent quantisation |
| D11 | Attachment validation without Pillow | Resolved + specified | Signature sniffing, 10 MiB cap, UUID names, whitelist of 4 image types |
| D12 | SL/TP events | Resolved | Manually recorded only; never fabricated from MT5 data |
| D13 | Historical broker offset changes | Resolved + specified | IANA zone or fixed offset on account; split imports across hard transitions |
| D14 | Import correction | Resolved | Controlled delete/reimport with manual-data protection |
| D15 | Overlap detection | Resolved | Exact interval intersection, same account + symbol, no tolerance |
| D16 | Excluded group attribution | Resolved | Excluded groups keep batch attribution; nothing created for them |

Corrections agreed earlier and now reflected in this specification:

- Trade immutability is **V1**, not a later version: trade journal fields remain
  editable at all times; only `account` freezes once executions exist, per skill §7.
- The currency field is `TradingAccount.account_currency`, V1 (skill §7), not a
  later addition.
- Append-only deletion never destroys manual notes, events or attachments (§8).
- The D2 netting reversal stays one trade with source position IDs preserved.

New questions requiring approval (each has a recommended answer):

| # | Question | Recommendation | Consequence if different |
|---|---|---|---|
| Q1 | Fixed taxonomies for `entry_emotion`, `exit_reason`, `mistake_type`, `timeframe` | `entry_emotion`: `CALM, CONFIDENT, FEARFUL, GREEDY, FOMO, REVENGE, HESITANT, NEUTRAL, OTHER`. `exit_reason`: `TP_HIT, SL_HIT, MANUAL, TRAILING_STOP, TIME_BASED, NEWS, OTHER`. `mistake_type`: `OVERSIZED_RISK, NO_STOP, MOVED_STOP, EARLY_EXIT, PREMATURE_ENTRY, CHASED_ENTRY, REVENGE_TRADE, FOMO, OFF_PLAN, IGNORED_SETUP, POOR_RR, NEWS_TRADE, OTHER`. `timeframe`: `M1 M5 M15 M30 H1 H4 D1 W1 MN` | These are user-visible analytics dimensions. Changing them after data exists needs a data migration, so they must be settled now |
| Q2 | Timezone representation (`broker_timezone` + optional `broker_utc_offset_minutes`) | As specified in §4.2 | A fixed-offset-only design mis-times DST brokers; a per-date offset table would add a model outside the approved seven |
| Q3 | Precision set in §4.1 | As specified | Too few price decimals corrupts JPY/index prices; changing later needs a migration and re-import |
| Q4 | Deletion/correction policy in §8 | As specified | Without it, mixed-source correction is unsafe; the skill forbids enabling destructive operations first |
| Q5 | Extra SL/TP plausibility rule (SL below entry for BUY, above for SELL) | Enforce it, warn-only when no entry is recorded | Stricter validation may reject legitimately unusual interventions; if declined, only positivity is checked |
| Q6 | Reversal flag storage | Derive from executions; do not store a flag | A stored flag would be a derived field requiring justification and backfill; derivation keeps one source of truth |
| Q7 | Is a "breakeven tolerance" band wanted? | No: exact one-cent quantisation | A band would silently reclassify trades and change win rate |

---

## 10. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Reversal detection from volume signs may misfire on unusual `INOUT`/`OUT_BY` exports | Wrong exclusion from directional analytics | Detect and surface `INVALID`/ambiguous episodes in preview; counts always displayed; tests built from real exports |
| MT5 export variants unknown until a real file arrives | Stage 6 parser may not match the user's export | Parser detects by header signature; Stage 6 requires a sample CSV; unsupported files rejected explicitly |
| Cross-table rules (cancelled-with-executions, account consistency, currency immutability) cannot be DB constraints in SQLite | Data corruption if a write path bypasses services | All writes go through services calling `full_clean()`; tested in Stages 1, 2, 7 |
| Derived lifecycle/P&L per request may be slow with many trades | Slow journal and analytics pages | Indexed access paths; measure at Stage 9/10; caching only with approval |
| Attachment orphans if a file delete fails | Disk clutter | Delete file on commit, tolerate missing files, `check`-style orphan audit in Stage 14 |
| `DEBUG=True` default with insecure key | Exposes debug pages if ever exposed beyond localhost | Binds to localhost, documented, flagged in Stage 14 |
| Re-import with different offsets could double-count if tickets differ | Inflated P&L | Batch checksum visibility, duplicate reporting, overlap detection, delete/reimport workflow |
| Backup snapshot inconsistency if the DB is copied while in use | Unrecoverable backup | Stage 13 uses SQLite's online backup API, not a file copy; restore tested |
| No Git repository | No rollback or diff history for a multi-stage build | Recommend initialising Git (unapproved) |

---

## 11. Conventions to be used from Stage 1 onward

- **Naming**: models singular `PascalCase`; fields `snake_case`; choice constants
  are class-level `TextChoices` (`Trade.Direction.BUY`); services are verb-first
  functions/modules (`derive_lifecycle`, `commit_import`); templates live in
  `templates/<area>/<name>.html` with a shared `base.html`.
- **Migrations**: one migration per model group per stage, descriptive names
  (`0001_initial_accounts`, `0001_initial_journal`), never hand-edited after
  being applied; `makemigrations --check --dry-run` must be clean at the end of
  each stage.
- **Testing**: `TestCase`/`TransactionTestCase` from Django; one test module per
  model/service; test names read as behaviour (`test_execution_rejects_account_
  different_from_trade`); every stage runs its own tests plus the full suite
  plus `manage.py check`.
- **Transactions**: every write that touches more than one row uses
  `transaction.atomic()`; `select_for_update` is not relied on (SQLite); import
  commit is a single atomic block.
- **Files**: `default_storage` only, never raw `open()` on user paths.

---

## 12. Implementation plan

Stage 1 (next, if authorised):

- `apps/accounts/models.py`: `TradingAccount` + `clean()` (currency code format,
  offset range, name strip) + Meta constraints/indexes.
- `apps/journal/models.py`: `TradingSetup`, `Trade`, `TradeExecution`,
  `TradeEvent`, `TradeAttachment` + `clean()` rules from §4 and §5 prerequisites.
- `apps/imports/models.py`: `ImportBatch`.
- Migrations `accounts/0001`, `journal/0001`, `imports/0001` (no migration is
  needed in `analytics`).
- Tests: constraints, conditional unique ticket, account/trade mismatch rejection,
  event validation matrix, attachment size/type validation, PROTECT behaviour,
  cascade behaviour, decimal round-trips.
- Deliberately not in Stage 1: lifecycle derivation, P&L, forms, views,
  templates, CSV parsing, analytics.

Then, unchanged from the skill's roadmap: Stage 2 lifecycle services; Stage 3
accounts/setups UI; Stage 4 manual journaling; Stage 5 events/attachments;
Stage 6 import parsing; Stage 7 preview/commit; Stage 8 financial engine;
Stage 9 analytics services; Stage 10 dashboard; Stage 11 journal/review UI;
Stage 12 UX pass; Stage 13 backup/restore; Stage 14 security audit;
Stage 15 documentation and release. Each stage ends with a report in the skill's
§19 format and a stop.

Testing conventions and the coverage list in skill §16 are adopted verbatim; each
stage's tests target the behaviours that stage introduces, and the full suite
runs before the stage report.

---

## 13. Blockers and approvals required

Stage 0 itself has no remaining blocker: the specification arrived and the
foundation is verified.

Outstanding items that need the user's decision:

- **A. Schema approval** — approve or amend §4 (field types, nullability,
  choices, constraints), §5 lifecycle rules, §6 financial definitions, §7 import
  rules, §8 deletion policy.
- **B. Q1 taxonomies** — the four fixed choice lists must be settled before
  Stage 1, because they are persisted and user-visible.
- **C. Q2 timezone model, Q3 precision, Q4 deletion policy, Q5 SL/TP rule,
  Q6 derived reversal flag, Q7 no breakeven band** — all have recommendations
  above; silence will be read as no objection only if the user approves the
  package as a whole.
- **D. Stage 6 input dependency** — a real MT5 CSV export will be needed when
  Stage 6 begins. Not needed for Stage 1.
- **E. Git** — still not initialised; recommended before Stage 1 so each stage is
  a reviewable diff. Requires explicit approval.
- **F. `TRADELEDGER_SKILL.md`** — added to the repo root this stage so recovery
  does not depend on chat history (skill §17, §20). It is the specification text,
  not code.

No business model, migration, view, template, test or dependency was created in
Stage 0.

---

## 14. Approval checklist

Approve Stage 1 only if all of the following are acceptable:

1. The seven models, their apps and their relationships in §3 and §4.
2. The conditional account-scoped deal-ticket unique constraint.
3. Account consistency and other cross-table rules enforced in services, not DB.
4. Only `PLANNED`/`CANCELLED` stored on `Trade`; all other states derived.
5. The lifecycle table in §5, including `INVALID`.
6. The financial definitions in §6, including one-cent outcome tolerance and
   `None` R-multiple when planned risk is absent.
7. The deletion/correction policy in §8.
8. The Q1 taxonomies, Q2 timezone fields, Q3 precision, Q5 SL/TP rule.
9. `PROTECT` on accounts, setups and import batches.
10. `TRADELEDGER_SKILL.md` and this report remaining the authoritative baseline.

Once approved and Stage 1 is explicitly authorised, implementation begins with
the seven models and their model tests, and stops there.
