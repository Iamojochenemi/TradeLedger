# TradeLedger — Stage 6 Report

**MT5 import foundation.**

| | |
|---|---|
| Date | 2026-11-19 |
| Stage | Stage 6 — MT5 import foundation |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` (Stage 6), `STAGE_0_REPORT.md` §7 import rules |
| Migrations | `imports/0003` added (repairs `0002`) |
| Next stage | Stage 7 — import preview, reconciliation and commit (requires authorisation) |

Stage 6 was previously left mid-refactor: the model had two competing state
machines, the views used field names from an abandoned schema, parsed results
lived only in a runtime attribute, and ten import tests failed. It also parsed an
unspecified "closing prices" stub rather than the export the approved
specification names. This report covers finishing that work, aligning it with the
specification, adding the MT5 orders parser, and verifying the flow on a live
server. No Stage 7 scope was started.

---

## 1. Completed

### Upload and retention (`/imports/upload/`)

- Upload requires a trading account and a `.csv`/`.txt` file of at most 2 MiB,
  matching the parser's read limit.
- The uploaded bytes are hashed with SHA-256 and retained through the model's
  FileField, which stores a generated UUID name under `media/imports/`.
- The file is structure-probed immediately: encoding, dialect, header columns,
  header preview and data-row count are persisted on the batch.
- A file whose content cannot be read is stored with status `FAILED` and the
  reason in `errors`; the batch remains visible in the import history.
- An entirely empty file is rejected by the form before a batch is created.

### Real-world file handling

- Dialect is detected and then used for both the header read and every row, so
  comma, semicolon, tab and pipe exports parse correctly.
- UTF-8 (with or without BOM), Windows-1252 and Latin-1 are tried in order;
  accents in comments survive.
- Leading blank lines before the header are skipped, which is common in exported
  reports.
- Quoted comments containing the delimiter survive intact.
- Required columns are checked before parsing. A missing column rejects the file
  with a message naming every missing column, and no rows are staged.

### Format detection

- A deals file is never reinterpreted as orders: the presence of `Deal` or
  `Direction` reserves the file for the deals parser.
- An orders file (Order/Ticket, no Deal/Direction) selects the orders parser.
- When no parser matches, the error is attributed to the format the header
  resembles and names that format's missing columns where possible.

### MT5 deals parser (`mt5_deals`, version `1.0.0`)

- Maps columns by normalised header name, not position, and accepts MT5
  qualifiers such as `Time:Date` and `Comment:Comment`.
- `Type` maps `buy`/`sell` to BUY/SELL; `Direction` maps `in`, `out`,
  `in/out` and `out by` to IN, OUT, INOUT and OUT_BY. Unknown values are
  unsupported rows, never guessed. `balance` rows are skipped, so deposits are
  not invented as trades.
- Numbers accept `.` or `,` decimals and thousands separators; a bad value
  invalidates the row. Volume and price must be greater than zero. Blank
  commission/swap/profit mean zero.
- Timestamps are broker-local and converted to UTC using the account's fixed
  `broker_utc_offset_minutes` when set, otherwise its IANA `broker_timezone`.
  An unresolvable timezone fails the file; a local time skipped by a DST
  transition fails that row. The raw broker timestamp is kept alongside UTC.
- Out-by deals are accepted with a warning; their opposing position is a
  preview concern (Stage 7).
- Duplicate skipping uses the deal ticket.

### MT5 orders parser (`mt5_orders`, version `1.0.0`)

- Handles the exported orders report's repeated columns: the first `Time` is the
  setup time and the second the done time; the first `Price` is the requested
  price and the second the executed price. Descriptive aliases (`Open Time`,
  `Ticket`, `Close Price`, …) are also accepted.
- Maps market, limit, stop and stop-limit types to `BUY`, `SELL`,
  `BUY_LIMIT`, `SELL_LIMIT`, `BUY_STOP`, `SELL_STOP`, `BUY_STOP_LIMIT` and
  `SELL_STOP_LIMIT`; unknown types are unsupported rows.
- An order is never staged as an execution. Pending order types and
  cancelled/rejected states produce warnings.
- `Market` prices and zero/blank S/L or T/P are treated as unset; an
  unparseable number invalidates the row.
- Timestamps follow the same broker-timezone rules as deals.

### Parsing (`/imports/<id>/parse/`)

- Re-reads the retained file on every request, so a redirect or a later visit
  never loses the parse result.
- Empty-row and duplicate-row skipping are opt-in, persisted on the batch and
  counted as skipped rows.
- The parse writes the parser name and version, row totals, parsed/failed
  counts, the first staged row as JSON-safe strings, and any warnings.
- A missing parser, a mismatched parser, missing required columns, an
  unresolvable account timezone or a parse that yields no rows marks the batch
  `FAILED` with an explicit error.
- Parsed batches can be re-parsed, and `FAILED` batches can be retried with a
  corrected parser; committed/abandoned batches cannot.

### Sample output (`/imports/<id>/sample/`)

- Renders staged rows from the retained file in the parser's declared field
  order and downloads them as CSV.
- Returns 404 rather than an empty file when the batch is not parsed or the
  sample cannot be rebuilt.

### Import history (`/imports/`, `/imports/<id>/`)

- Batch list with account, status, row counts and created time.
- Batch detail with file metadata, checksum fragment, header preview, parser and
  version, row counts, first staged row, errors and warnings.
- Statuses use the project's pill styling, and the section is linked in the site
  navigation.

### Documentation

- `docs/import-formats.md` documents both exports: columns, optional fields,
  duplicate-column rules, separators, encodings, size limit, value rules,
  timezone behaviour, parser versions and what is not supported yet.

---

## 2. Files created or modified

**Created**

- `apps/imports/services/parsers/mt5_deals.py`
- `apps/imports/services/parsers/mt5_orders.py`
- `apps/imports/services/timezones.py`
- `apps/imports/tests/support.py`
- `apps/imports/tests/test_parsing.py`
- `apps/imports/tests/test_orders_parser.py`
- `apps/imports/tests/test_views.py`
- `apps/imports/migrations/0003_remove_importbatch_imports_imp_batch_s_95e43b_idx_and_more.py`
- `docs/import-formats.md`
- `screenshots/stage6/upload.png`, `parse.png`, `detail.png`, `list.png`
- `STAGE_6_REPORT.md`

**Modified**

- `apps/imports/models.py`
- `apps/imports/forms.py`
- `apps/imports/views.py`
- `apps/imports/services/parsing.py`
- `apps/imports/services/staging.py`
- `apps/imports/services/parsers/base.py`
- `apps/imports/services/parsers/__init__.py`
- `apps/imports/tests/test_parsers.py`
- `apps/imports/tests/test_staging.py`
- `apps/imports/templates/imports/list.html`
- `apps/imports/templates/imports/upload.html`
- `apps/imports/templates/imports/upload_failed.html`
- `apps/imports/templates/imports/parse.html`
- `apps/imports/templates/imports/detail.html`
- `static/css/app.css` (import status pills and the sample block)
- `templates/base.html` (Imports navigation link)
- `README.md` (documents the `docs/` directory)
- `requirements.txt` (`tzdata`, required by `zoneinfo` on Windows)
- `PROJECT_CONTRACT.md`

**Deleted**

- `apps/imports/services/parsers/mt5_closing_prices.py` (unspecified stub format)
- `apps/imports/templates/imports/base.html` (divergent shell, missing stylesheet)
- `apps/imports/templates/imports/_state_badge.html` (unreachable badge logic)

---

## 3. Technical decisions

- **Deals first, then orders.** The specification names the deals export. Orders
  are a second parser, added on request. They are registered after deals because
  a deals file also carries an `Order` column; `recognises()` additionally
  reserves `Deal`/`Direction` files for deals so a malformed deals export is
  never silently read as orders.
- **Duplicate columns are resolved explicitly.** The orders parser uses column
  occurrences and descriptive aliases rather than a generic name→index map,
  because the real report repeats `Time` and `Price`.
- **One state machine.** `ImportBatch.status` is the only state field, as
  approved in Stage 1. The competing `batch_state` field, its enum, its index and
  the unused `samples_parsed` counter were removed, and the
  `importbatch_status_valid` check constraint was restored in migration `0003`,
  which follows the broken `0002` rather than rewriting applied history.
- **The retained file is the source of truth.** Parse results are recomputed from
  the stored file instead of a `read_result` attribute that died with the
  request. `first_sample_row` persists JSON-safe strings.
- **Timezone resolution is explicit.** `resolve_broker_timezone()` prefers the
  account's fixed offset and falls back to its IANA zone. A bad configuration is
  a file-level error. A round-trip check rejects local times that do not exist in
  a DST gap; the ambiguous repeated hour is taken as its first occurrence.
- **One header normaliser, one dialect.** `normalise_headers` lives in
  `parsing.py`; the detected dialect is used for headers and rows alike.
- **Preamble handling is limited to blank lines.** Report title/summary blocks
  above the header are still rejected; silently guessing which row is the header
  would risk mis-reading data.
- **No staging table yet.** Stage 6 reports what would be staged; persisting
  staged records and turning them into executions belongs to Stage 7.
- **`tzdata` is now declared.** `zoneinfo` needs it on Windows; the package was
  already installed locally but missing from `requirements.txt`.

---

## 4. Tests

`apps.imports` → **128 tests, OK** (was 29 with 7 failures and 3 errors).

- `test_parsers` (44): header normalisation, registry matching, deals mapping,
  direction mapping, numeric and time validation, JSON-safe values,
  duplicate-skip identity.
- `test_parsing` (8): comma/semicolon/tab dialects, leading blank lines, header
  only, blank file, BOM, Windows-1252 comments.
- `test_orders_parser` (26): duplicate Time/Price resolution, alias headers,
  order types, pending/cancelled warnings, market/zero prices, validation,
  parser selection precedence.
- `test_staging` (21): row counts, skipping options, parser errors, missing
  columns, timezone override/failure, out-by warnings, tab/semicolon/decimal
  comma, BOM+semicolon+quoted-comment integration, sample rendering.
- `test_views` (21): upload form and retention, rejection cases, deals and
  orders parse flows, UTC metadata, auto-skip, zero-row failure, failed-batch
  retry, blocked states, sample download, list/detail.
- `test_models` (8): status constraint, checksum rules, PROTECT, upload paths.

Full suite → **398 tests, OK** (278 from Stages 1–5 + 120 net new).

---

## 5. Verification

```
manage.py test apps.imports
  Ran 128 tests
  OK                                                      exit 0

manage.py test
  Ran 398 tests
  OK                                                      exit 0

manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0
```

### Real-server walkthrough

A throwaway settings module, SQLite database and media directory were used, then
deleted. `db.sqlite3` and the normal media directory were untouched.

```
GET  /imports/upload/          200
POST /imports/upload/          302  -> /imports/1/parse/
POST /imports/1/parse/         302  -> /imports/1/
GET  /imports/1/               200
GET  /imports/1/parse/         200
GET  /imports/1/sample/        200  (text/csv, 6 rows)
GET  /imports/                200
```

The walkthrough file had a leading BOM, two blank lines, semicolon separators,
comma decimals, quoted comments, a position column, and a trailing `balance`
row. The server reported **5 of 6 rows parsed**, the balance row skipped, and the
sample CSV carried UTC timestamps:

```
2024-05-02T06:15:00+00:00,EURUSD,BUY,IN,0.50,1.07250,-2.50,0.00,0.00,1000000001,900001,,London breakout,2024.05.02 08:15:00
```

Screenshots of the live upload, parse/sample, detail and list pages are in
`screenshots/stage6/`.

### Real broker export

No MT5 export supplied by a broker exists in this repository, so the parser was
verified against the documented header set, real-world variants listed above, and
a realistic fixture — not a customer file. A real export remains the final
sign-off step; Stage 7 will exercise it more thoroughly.

---

## 6. Known limitations

- Only the MT5 deals and orders history exports are supported. Combined
  orders+deals exports, positions exports and manual trade CSVs are rejected.
- Orders are staged for inspection only; nothing links an order to an execution
  yet. That mapping is Stage 7 work (if it is used at all).
- `Balance` is accepted in a deals file but not staged; account balance
  reconstruction is out of scope.
- Out-by deals are staged with a warning. Cross-position resolution remains
  Stage 7 work.
- Parse results are not persisted row by row. Re-parsing happens on demand from
  the retained file; Stage 7 needs persisted staged records and duplicate
  detection across batches.
- The comma heuristic treats a lone comma followed by exactly three digits as a
  thousands separator (`1,234` → 1234). A three-decimal comma value would be
  misread; MT5 volumes and prices do not require three decimals.
- Ambiguous local times in a DST fall-back repeat are read as their first
  occurrence.
- `rows_failed` counts unparseable rows together with rows skipped by the
  empty/duplicate options; the UI labels it "Failed or skipped".
- Warnings are capped at 100 per parse; counts stay exact.
- The upload limit is 2 MiB, matching the probe limit.
- Only the first staged row is persisted for display; the sample is limited to
  25 rows.
- Report title/summary blocks above the header are not skipped; the header must
  be the first non-empty row.
- No import commit, preview, exclusion, overlap or reimport behaviour — those
  are Stage 7 and were not started.
- Imports are reachable without login, consistent with earlier stages; the
  Stage 14 audit owns access control.

---

## 7. Roadmap status

- Completed: Stage 0, Stage 1, Stage 2, Stage 3, Stage 4, Stage 5, Stage 6.
- Current stage: Stage 6 — COMPLETE.
- Next stage: **Stage 7 — import preview, reconciliation and commit**.
- Blockers: none code-side. A broker-supplied export is still wanted for final
  parser sign-off; fixtures cover the documented format and its row rules.

---

## 8. Authorization required

Work stops here. Stage 7 is not authorised and has not been started.
