# TradeLedger — Stage 1 Report

**Database models, migrations and model tests.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 1 — Database models |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §7–§8; approved schema in `STAGE_0_REPORT.md` |
| Next stage | Stage 2 — Core journal services and lifecycle (requires authorisation) |

No views, forms, templates, services, CSV parsing, analytics or UI were
implemented. No dependency was added. `requirements.txt` is unchanged.

---

## 1. What was implemented

### Models

| Model | App | Key rules enforced |
|---|---|---|
| `TradingAccount` | accounts | Case-insensitive unique name, ISO currency whitelist, IANA time zone validation, offset range, non-negative balance, currency frozen once executions exist, `PROTECT` from trades/executions/batches |
| `TradingSetup` | journal | Case-insensitive unique name, required name, `PROTECT` from trades |
| `Trade` | journal | Symbol normalisation, `PLANNED`/`CANCELLED` only, confidence 1–5, positive planned values, risk % ≤ 100, account frozen once executions exist, cancelled trade cannot hold executions, imported executions require `source=IMPORTED` |
| `TradeExecution` | journal | Account must match the trade (derived on save when omitted), account-scoped conditional deal-ticket uniqueness, positive price/volume, direction and classification checks, source/import-batch consistency |
| `TradeEvent` | journal | Full event-type/value-unit matrix in `clean()`, SL/TP price positivity, volume events, `NONE` carries no values, mistake taxonomy + `OTHER` |
| `TradeAttachment` | journal | 10 MiB cap, four allowed image types, SHA-256 checksum length, UUID upload path that ignores user-supplied directories |
| `ImportBatch` | imports | Status whitelist, checksum indexed and non-unique, counters default 0, `errors`/`warnings` JSON lists, `PROTECT` from executions, retained-CSV upload path |

### Migrations

- `apps/accounts/migrations/0001_initial.py`
- `apps/imports/migrations/0001_initial.py`
- `apps/journal/migrations/0001_initial.py`
- `apps/journal/migrations/0002_alter_tradeattachment_options.py` (attachment
  default ordering; `Meta.ordering` changes require a migration)

All four applied to `db.sqlite3`. Created tables: `accounts_tradingaccount`,
`imports_importbatch`, `journal_tradingsetup`, `journal_trade`,
`journal_tradeexecution`, `journal_tradeevent`, `journal_tradeattachment`.

### Tests

64 tests in three modules:

- `apps/accounts/tests/test_models.py` — 13 tests: normalisation, invalid
  currency/balance/name/timezone/offset, fixed offset, case-insensitive
  uniqueness (service-level and raw DB), balance check constraint, currency
  change allowed before and blocked after executions, `PROTECT` deletion,
  deletion of an unused account.
- `apps/journal/tests/test_models.py` — 39 tests: setup name rules and `PROTECT`;
  trade defaults, symbol normalisation, confidence/planned-value validation,
  invalid stored status rejected by the database, cancellation guard (allowed
  without executions, rejected with executions), account immutability after
  executions, source attribution both ways, cascade to executions/events;
  execution account mismatch rejected with and without `full_clean()`, account
  derivation, cancelled trade refusing executions, duplicate ticket within an
  account, same ticket in another account, blank tickets exempt,
  imported-requires-batch, manual-cannot-claim-batch, volume check, `PROTECT` on
  account deletion; the event validation matrix; attachment size, content type,
  checksum, upload-path safety and content-type-derived extensions, cascade.
- `apps/imports/tests/test_models.py` — 12 tests: defaults, blank filename,
  checksum length, status check constraint, checksum index, duplicate checksums
  allowed, `PROTECT` while referenced, generated CSV upload path.

---

## 2. Technical decisions made during implementation

1. **Account-scoped ticket uniqueness is a conditional `UniqueConstraint`**
   (`account`, `external_deal_ticket`) with `condition=~Q(external_deal_ticket="")`.
   Verified against SQLite: duplicate tickets in one account raise
   `IntegrityError`; the same ticket in another account inserts successfully;
   multiple blank manual tickets are allowed.
2. **Source/import-batch consistency is a database check** in addition to
   `clean()`: `MANUAL` implies no batch, `IMPORTED` implies a batch. This makes
   provenance impossible to fake even through a bypassing write path.
3. **Account consistency stays application-level.** `TradeExecution.clean()`
   compares the execution account with the trade's account, and `save()` derives
   the account from the trade when it is omitted. No composite FK was introduced
   (skill §7 permits this on SQLite); service-level enforcement and tests arrive
   in Stage 2.
4. **Currency immutability and the cancellation guard live in `clean()`**, using
   a cheap existence query, because SQLite cannot express them as table
   constraints. This means every write path must call `full_clean()`; the Stage 2
   services will do that inside transactions, and this requirement is already
   documented in the model docstrings.
5. **`Trade.source` rule is one-directional**: a trade holding imported
   executions must be `IMPORTED`. The reverse (an `IMPORTED` trade with no
   executions yet) is allowed because the import commit must be able to create
   the trade before its first execution row. The Stage 0 note was corrected to
   match.
6. **`entry_classification` is `max_length=6`** because `OUT_BY` is six
   characters; the Stage 0 table said 5 and was corrected. `manage.py check`
   caught this (`fields.E009`) before any migration was created.
7. **Attachment ordering is `created_at, id`**, not `stage, sort_order`, because
   ordering by the stage code sorts `AFTER` before `BEFORE`. Stage grouping is a
   presentation concern for Stage 5/11. The `Meta.ordering` change produced the
   small `0002` options-only migration rather than an edit to an applied
   migration.
8. **No derived columns were added.** Lifecycle state, reversal flag, aggregates
   and P&L remain absent from the schema; they are computed by later services.
9. **Upload paths are generated by callables** (`attachment_upload_path`,
   `import_file_upload_path`) using UUID names and sanitised/forced extensions, so
   a crafted filename cannot escape `MEDIA_ROOT` through the path builder.
   Signature sniffing and the actual file writes remain Stage 5/6 work; the model
   only stores and validates the recorded size, type and checksum.

---

## 3. Verification actually run

```
manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0

manage.py test
  Ran 64 tests in 0.685s
  OK                                                        exit 0

manage.py migrate
  accounts.0001_initial ... OK
  imports.0001_initial  ... OK
  journal.0001_initial  ... OK
  journal.0002_alter_tradeattachment_options ... OK         exit 0

manage.py showmigrations accounts journal imports
  [X] 0001_initial (all three)
  [X] 0002_alter_tradeattachment_options (journal)
```

One test failure occurred during development (the case-insensitive uniqueness
test expected `IntegrityError`, but `full_clean()` raises `ValidationError` for
constraint violations). The test was corrected to assert both behaviours — the
model-level `ValidationError` and the raw-insert `IntegrityError` — rather than
weakening the constraint or skipping the test.

---

## 3a. Re-audit after completion (2026-11-18)

The stage was re-checked against the committed files, the real SQLite schema and
a fresh test run. Three defects were found and fixed; none of them required a
schema change, and the full suite passes after the fixes.

1. **Account consistency was only enforced by `full_clean()`.** A direct
   `TradeExecution.objects.create(account=<other account>)` would have written a
   mismatched row. `save()` now resolves the trade's account and raises
   `ValidationError` on a mismatch, so the rule holds on every write path that
   uses the ORM instance API. Test added.
2. **A cancelled trade could receive executions.** `Trade` blocked cancelling a
   trade that already had executions, but the reverse direction was unguarded.
   `TradeExecution.save()` and `clean()` now reject any execution for a
   `CANCELLED` trade. Test added.
3. **Attachment extensions came from the uploaded filename.** A file named
   `chart.html` would have been stored as `.html` and served by the media view
   with an HTML content type. The upload path now derives the extension from the
   detected `content_type` (`.png/.jpg/.gif/.webp`, otherwise `.bin`), so the
   stored name cannot become active content. Two tests added.

Schema inspection confirmed the intended database objects exist:

```
uniq_execution_account_deal_ticket :: UNIQUE INDEX ... (account_id, external_deal_ticket)
                                     WHERE NOT ("external_deal_ticket" = '')
uniq_tradingaccount_name_ci        :: UNIQUE INDEX ... ((LOWER("name")))
uniq_tradingsetup_name_ci          :: UNIQUE INDEX ... ((LOWER("name")))
CHECK constraints present on accounts_tradingaccount, imports_importbatch,
journal_trade, journal_tradeexecution, journal_tradeevent, journal_tradeattachment
All 7 application tables empty; media/ contains only .gitkeep.
```

Stage 5 requirement noted: the upload service must set `content_type` **before**
assigning the file, because the storage path is derived from it; if it does not,
the file is stored as `.bin` — safe, but not directly displayable.

## 4. Files created or modified

Created:
- `apps/accounts/models.py` (replaced placeholder)
- `apps/journal/models.py` (replaced placeholder)
- `apps/imports/models.py` (replaced placeholder)
- `apps/accounts/migrations/0001_initial.py`
- `apps/imports/migrations/0001_initial.py`
- `apps/journal/migrations/0001_initial.py`
- `apps/journal/migrations/0002_alter_tradeattachment_options.py`
- `apps/accounts/tests/__init__.py`, `apps/accounts/tests/test_models.py`
- `apps/journal/tests/__init__.py`, `apps/journal/tests/test_models.py`
- `apps/imports/tests/__init__.py`, `apps/imports/tests/test_models.py`
- `STAGE_1_REPORT.md`

Modified:
- `STAGE_0_REPORT.md` (two accuracy corrections: `entry_classification` length,
  `Trade.source` rule)
- `PROJECT_CONTRACT.md` (stage status and next action)

Unchanged: `config/settings.py`, `config/urls.py`, `requirements.txt`,
`apps/analytics/models.py`, `.gitignore`, templates, static, media.

---

## 5. Known limitations carried forward

- Currency immutability, trade source attribution and the `Trade`-side
  cancellation guard still rely on `full_clean()`; execution account consistency
  and cancelled-trade rejection are additionally enforced in `save()`. Stage 2
  services will centralise writes and Stage 14 will audit for bypasses.
- `TradeEvent` "SL/TP new value must be valid" is currently numeric positivity
  plus the type/unit matrix; the side-of-entry plausibility check is deferred to
  Stage 5, where trade context is available in the form/service.
- No attachment content is sniffed yet (Stage 5); `content_type` is constrained
  to the allowed set but the bytes are not yet proven to match it. The stored
  extension already derives from that field, not the filename.
- `Trade.source` cannot be validated at creation time for imported trades; the
  import commit service must set it correctly, and the rule is enforced once
  executions exist.
- `README.md` still describes the project as foundation-only; documentation is
  Stage 15 work.

---

## 6. Roadmap status

- Completed: Stage 0, Stage 1.
- Next: **Stage 2 — Core journal services and lifecycle** (trade lifecycle
  derivation, execution validation, account consistency, planned/cancelled
  handling, partial execution and closure state, service tests).
- Blockers: none. Awaiting explicit authorisation.
