# TradeLedger — Project Execution Contract & Session Context

> Working record for the TradeLedger build. This file exists so the contract,
> the current stage state and the outstanding blockers survive a lost session.
> It is a reference document, not application code.
>
> Last updated: 2026-11-20
> Current stage: **Stage 15 — Documentation and V1 release — COMPLETE (V1.0.0)**
> Next stage: **none — the approved stage plan is complete**
> Stages authorised so far: **Stage 0, Stage 1, Stage 2, Stage 3, Stage 4, Stage 5, Stage 6, Stage 7, Stage 8, Stage 9, Stage 10, Stage 11, Stage 12, Stage 13, Stage 14, Stage 15**
> Authoritative specification: **`TRADELEDGER_SKILL.md`** (in repo root)
> Stage 0 deliverable package: **`STAGE_0_REPORT.md`**

---

## 1. Roles

- **Project owner (the user):** provides explicit authorization before each stage,
  reviews reports, makes product and architecture decisions.
- **Lead software engineer (the assistant):** technical execution, architecture,
  implementation, testing, debugging and documentation *within the authorised
  stage only*.

---

## 2. Working rules

1. Work on exactly one authorised stage at a time.
2. Do not begin the next stage without explicit authorization.
3. Approval of a completed stage is **not** authorization for the next stage.
4. Do not implement future-stage features prematurely.
5. Do not create unnecessary abstractions, infrastructure, dependencies or features.
6. Make reasonable engineering decisions inside the authorised stage; do not stop
   for technical questions that can be resolved sensibly.
7. If a decision materially affects architecture, data integrity, scope, cost or
   user experience, explain it and stop for approval.
8. Inspect the existing project before changing anything. Never recreate the
   project or overwrite working files unnecessarily.
9. Execute commands, inspect files, run tests and verify changes directly.
10. Never claim tests passed, files created, migrations applied or features
    implemented unless actually verified.
11. Do not leave the project broken at the end of a stage.
12. At the end of a stage: concise report, then **STOP**.

---

## 3. Product vision

TradeLedger is a **local-first personal forex trading journal and
performance-intelligence application**. It helps the owner:

- Record and organise trades.
- Import trading history from MetaTrader 5.
- Understand performance across multiple accounts.
- Track setups and strategies.
- Evaluate execution quality and discipline.
- Identify recurring behavioural mistakes.
- Review trades with notes, events and screenshots.
- Correlate decisions, setups, conditions and behaviours with results.

**Not** a trading bot, signal provider, automated strategy or broker-connected
execution platform. It must not claim to predict profits or guarantee outcomes.
Insights are evidence-based observations from the owner's own history.

---

## 4. Technology and constraints

Use the **existing** project foundation.

**Stack**
- Python, Django, Django Templates, HTML, CSS
- JavaScript only where useful
- SQLite
- Local filesystem for uploaded screenshots/files

**Characteristics**
- Single-user personal application
- Local-first, runs on the owner's Windows laptop
- No recurring infrastructure cost
- No external hosting requirement
- No external API dependency for core functionality

**Forbidden unless a future stage explicitly authorises a change**
- React, Next.js
- Redis, Celery
- Docker
- PostgreSQL
- External AI APIs
- Cloud storage
- Broker APIs
- Unnecessary third-party packages

**Architecture**
- Simple, modular Django monolith
- Separation of business logic, views, templates and analytics
- Business logic out of views where practical
- Service modules for meaningful operations (execution creation/validation,
  import parsing/validation/commit, lifecycle calculations, financial
  calculations, analytics, behavioural insights)
- No service abstraction for trivial operations
- Do not overengineer

---

## 5. Existing foundation (verified)

Project root: `C:\Users\HP\Desktop\TradeLedger` (bash: `/c/Users/HP/Desktop/TradeLedger`)

```
TradeLedger/
├── .gitignore
├── README.md
├── requirements.txt          # Django==6.0.1
├── manage.py
├── db.sqlite3
├── .venv/                    # Python 3.13.7, Django 6.0.1
├── config/                   # settings.py, urls.py, wsgi.py, asgi.py, __init__.py
├── apps/
│   ├── accounts/             # __init__, apps.py, models.py (placeholder), migrations/
│   ├── journal/
│   ├── imports/
│   └── analytics/
├── templates/                # .gitkeep only
├── static/                   # css/, images/, js/ — .gitkeep only
└── media/                    # .gitkeep only
```

**Verified state**
- `python manage.py check` → `System check identified no issues (0 silenced).` (exit 0)
- Python 3.13.7; Django 6.0.1 (matches `requirements.txt`)
- All four app `models.py` files are one-line placeholders
- `accounts`, `journal`, `imports`, `analytics`: `(no migrations)` — only Django's
  built-in `admin`, `auth`, `contenttypes`, `sessions` migrations applied
- `db.sqlite3` contains only the ten Django system tables
- No test modules exist yet
- **Git is not initialised** (no `.git`); every `git` command fails with
  "not a git repository"
- Settings: SQLite at `BASE_DIR/db.sqlite3`, `USE_TZ=True`,
  `TIME_ZONE="Africa/Lagos"`, `MEDIA_ROOT=BASE_DIR/media` (`/media/` served only
  when `DEBUG`), `STATICFILES_DIRS=[BASE_DIR/static]`,
  `DEFAULT_AUTO_FIELD=BigAutoField`, secret key and `DEBUG` from environment
  variables with local-dev defaults
- `.gitignore` excludes `media/*` except `media/.gitkeep`; also ignores
  `db.sqlite3`, `.venv/`, `.env`, caches and editor/OS files

**Before any work:** confirm working directory, inspect structure, read README,
check settings/app config/dependencies, preserve the foundation.

---

## 6. Core product deliverables (V1)

### A. Trading account management
Multiple independent accounts. Fields such as: account name, broker, account
identifier, account currency, account type (demo/live/funded), initial balance,
active state, broker server timezone/UTC offset where required by imports.
Trades, executions, statistics and import history must remain correctly isolated
per account.

### B. Trading setups
Create/manage custom setups: name, strategy description, entry rules,
confirmation requirements, invalidation rules, active/inactive status. Do not
hardcode the owner's strategy.

### C. Trade journal
Planned and executed trades. Fields such as: account, symbol, BUY/SELL direction,
timeframe, setup, planned entry, stop loss, take profit, risk %, risk amount,
planned volume, market context, market structure, liquidity context, entry
rationale, emotional state, confidence, planned flag, exit rationale,
followed-plan flag, post-trade reflection, lessons learned.
- A planned trade is recordable without execution data.
- A trade can contain multiple executions.
- Trades executed without a prior plan are supported.

### D. Trade execution ledger
Manual and imported execution records. Supports partial entries, partial exits,
multiple executions per trade. Fields: MT5 deal ticket, MT5 order ticket, MT5
position identifier, execution direction, entry classification, price, volume,
commission, swap, fees, profit, timestamp, source, import batch provenance.

- MT5 deal direction (BUY/SELL) and entry classification (IN, OUT, INOUT, OUT_BY)
  are **distinct concepts** and must never be conflated.
- A TradeLedger trade represents a **trade or position episode**, not a single
  MT5 deal.

### E. Trade lifecycle
Distinguish: planned, open, partially entered, partially exited, closed,
cancelled plan. Avoid redundant state fields. Where state is derived from
executions, business logic must be consistent across UI, analytics, filters and
reports.

### F. Trade event history
Stop-loss changes, take-profit changes, position-size changes, manual
interventions, other meaningful events, notes and mistakes tied to decisions.
Capture context: previous/new values, timestamp, reason, event type. Do not
duplicate financial execution records as events.

### G. Screenshots and attachments
BEFORE / DURING / AFTER images stored locally. Validate uploads, file sizes and
content types; never trust browser-supplied MIME types. Unique filenames, safe
filesystem handling. Accessible from the trade's journal page.

### H. MT5 CSV imports
Workflow must:
1. Accept supported CSV exports.
2. Identify and validate file structure.
3. Parse records.
4. Validate dates, identifiers, prices, volume, financial fields.
5. Detect duplicates.
6. Detect potential overlap with manually recorded trades.
7. Group records into trade/position episodes.
8. Support partial entries and exits.
9. Handle supported netting reversals.
10. Reject unsupported cross-position OUT_BY with explicit errors.
11. Display an import preview.
12. Show validation errors and warnings.
13. Allow exclusions before commit.
14. Commit financial records atomically.
15. Record import provenance.
16. Preserve journal notes and annotations during reimports.
17. Prevent duplicate deal records.
18. Provide import history.

Imports must never silently create financial inconsistencies. A failed
validation must not partially commit financial records.

### I. Import history
Batch records: account, filename, file checksum, parser version, status,
processing statistics, errors/warnings, timestamp, excluded position groups where
applicable. Retain original import files per the approved schema and retention
policy.

### J. Performance analytics
Where supported by valid data: total trades, wins, losses, breakeven, win rate,
gross profit, gross loss, net P&L, profit factor, average win, average loss,
average reward/risk, expectancy, realised R, average R, largest win, largest
loss, drawdown, win/loss streaks, performance over time, by account, symbol,
setup, timeframe, direction, planned vs unplanned, execution quality, mistake
type, behavioural/emotional patterns.

Respect account isolation and approved financial calculations. Do not fabricate
missing financial data. Do not pretend values are comparable across currencies
if conversion cannot be accurately established.

### K. Behavioural analytics
Deterministic Python only; no external AI APIs. Analyse structured journal data:
emotional state, confidence, planned/unplanned, plan adherence, exit reason,
mistake type, setup, timeframe, outcome, risk, execution quality, reflections.

- Insights must be evidence-based.
- Avoid conclusions from insufficient sample sizes.
- Distinguish financial outcome, process quality and execution discipline.
- A profitable trade can be poorly executed; a losing trade can be well executed.
- Never equate profitability with discipline.

### L. Trade review experience
Open a trade; see its information, executions chronologically, events
chronologically, screenshots, pre-trade context, post-trade reflections,
calculated performance, behavioural flags. Make it easy to understand what
happened, why and how it was executed.

### M. Dashboard
Useful, not cluttered. Performance overview, recent trades, open trades, planned
trades, closed-trade statistics, recent behavioural insights, performance trends,
account summaries. Prioritise useful information over meaningless charts.

### N. Search, filters and navigation
Account, symbol, setup, direction, status, date range, outcome, mistake type,
planned/unplanned, timeframe. Filters must reflect actual data and lifecycle
semantics.

### O. Backup and recovery
Practical local backup of SQLite database, uploaded screenshots/attachments and
relevant configuration/data. Backups must not silently omit media. Recovery
documented and verified.

### P. Documentation
Installation/setup, starting the app, architecture, data model, trade lifecycle,
financial calculations, import workflow and limitations, analytics methodology,
behavioural insight rules, backup/recovery, troubleshooting, known V1 limitations.
Describe implemented behaviour, not imagined functionality.

---

## 7. Engineering standards

### Architecture
Modular Django monolith. Business logic out of views where practical. Service
modules for meaningful operations. No abstractions for trivial operations.

### Data integrity
Foreign keys, appropriate unique/check constraints, `Decimal` (never float) for
money, transactions, validation, account-scoped constraints, appropriate indexes.
Avoid inconsistent duplicated financial data. Derived calculations must have
clear ownership and recalculation rules.

### Testing
Write tests as features are implemented. Cover: model constraints, validation,
services, business rules, financial calculations, import parsing/validation/
atomicity, duplicate detection, partial executions, account isolation, lifecycle
derivation, behavioural analytics, views, forms, file validation, important UI
workflows. Use Django's testing tools. Do not merely assert HTTP 200; verify
meaningful behaviour.

### Security and reliability
Django protections, validate all input, protect uploads, no unsafe filesystem
operations, CSRF protection, appropriate local authentication, no unnecessary
exposure of sensitive data, no unsafe database operations.

### UI quality
Usable, coherent, clean, responsive. Django Templates, CSS and minimal JS.
Clarity, readable data, intuitive navigation. No frontend frameworks.

---

## 8. Execution roadmap (sequential — each stage separately authorised)

| Stage | Name | Scope summary |
|---|---|---|
| 0 | Project verification and schema approval | Verify root/foundation; read approved schema; review relationships, fields, constraints, deletion rules, indexes, invariants; identify inconsistencies; confirm schema, architecture and sequence; optionally establish Git. **No models or features.** |
| 1 | Database models | `TradingAccount`, `TradingSetup`, `Trade`, `TradeExecution`, `TradeEvent`, `TradeAttachment`, `ImportBatch`; relationships, fields, constraints, indexes, deletion rules, validation, migrations, model tests. No full import workflow or analytics. |
| 2 | Core journal services and lifecycle | Lifecycle calculations, execution creation service, account consistency, trade/execution validation, financial summaries, trade event handling, service tests. |
| 3 | Trading account and setup management | Account create/edit/activate/deactivate/details/validation; setup create/edit/management. |
| 4 | Manual trade journaling | Planned trades, manual recording, manual executions, partial entries/exits, approved editing rules, cancellation, validation, tests. |
| 5 | Trade events, notes, attachments | Event recording, structured event types, mistake categorisation, notes, screenshot upload, image validation, attachment display, deletion safeguards, tests. |
| 6 | MT5 import foundation | File handling, CSV parsing, parser validation, field mapping, date/time handling, financial validation, error reporting, parser tests. No final commits yet. |
| 7 | Import preview, reconciliation, commit | Position grouping, deal uniqueness, duplicates, manual overlap, exclusions, netting reversals, OUT_BY rejection, preview UI, atomic import transaction, batch tracking, reimport behaviour, import history, comprehensive tests. |
| 8 | Financial calculation engine | Realised P&L, gross/net, costs, average entry/exit, partial executions, R-multiple, outcomes, drawdown, streaks, account summaries; validated against known scenarios. |
| 9 | Analytics engine | General, account, symbol, setup, timeframe, direction, behavioural, plan adherence, risk, time-based; tests and sample-size safeguards. |
| 10 | Dashboard and analytics interface | Dashboard, charts, statistics, account summaries, behavioural insights, performance filters — all backed by verified analytics. |
| 11 | Trade journal interface and review | Trade list, filters, search, individual review, chronological executions, events, attachments, reflections, lifecycle visibility, navigation. |
| 12 | Quality and usability pass | UI consistency, responsiveness, usability, forms, validation feedback, empty/error states, navigation, accessibility basics, performance, query efficiency. No new scope. |
| 13 | Backup and recovery | Local backup, database, media, restore workflow, documentation, recovery verification. |
| 14 | Security, reliability and final audit | Data integrity, file handling, input validation, Django security, DB consistency, import reliability, financial calculations, coverage, performance, configuration, error handling. Fix verified issues in scope. |
| 15 | Final documentation and release | README, installation, architecture, data model, analytics, import, backup/recovery, known limitations, final test report, final audit. |

---

## 9. Stage execution protocol

1. **Scope verification** — identify the authorised stage; review scope and
   dependencies; inspect relevant files; implement nothing unrelated.
2. **Plan** — brief plan for that stage only: files likely changed, main tasks,
   tests, acceptance criteria. Do not seek approval for the internal plan unless
   it contains a significant architectural decision or scope change.
3. **Execute** — implement the stage systematically; complete implementations,
   no placeholders disguised as functionality.
4. **Test** — run relevant tests and checks; fix problems caused by the stage.
5. **Audit** — check acceptance criteria, broken functionality, unnecessary
   dependencies, unrelated changes, incomplete implementations, data-integrity
   and migration problems, unverified claims.
6. **Report** — (1) stage completed, (2) what was implemented, (3) files changed,
   (4) tests/checks executed with actual results, (5) important technical
   decisions, (6) known limitations/unresolved issues, (7) acceptance criteria
   status, (8) project stability at checkpoint, (9) next stage name without
   executing it.
7. **STOP** — do nothing else; never auto-advance.

---

## 10. Authorization rules

Explicit authorization looks like: "Authorize Stage 1.", "Proceed to Stage 2.",
"I approve Stage 4. Execute it."

**Not** authorization: "Looks good.", "Okay.", "Thanks.", asking implementation
questions, reviewing a report, requesting an explanation.

Corrections to a completed stage are corrections to *that* stage — never
authorization for the next. After a correction: complete it, retest, report, stop.

---

## 11. Failure and interruption handling

On failure: do not conceal it; do not claim completion; diagnose; attempt
reasonable fixes within scope; avoid destructive changes; preserve existing data;
if it cannot be resolved safely, explain and stop.

On interruption: do not assume planned work completed. Verify the filesystem,
the current project state, migrations and test results. Resume only within the
previously authorised stage. Never advance automatically. If context is lost, use
project files and previous stage reports as evidence — never invent prior work.

---

## 12. Project completion criteria (V1)

V1 is complete only when the app can reliably: manage multiple accounts; manage
setups; record planned and executed trades; record manual executions; import
supported MT5 history; handle partial entries/exits; maintain financial integrity;
maintain event history; store and display screenshots; review individual trades;
calculate verified performance; analyse behaviour deterministically; provide
useful dashboard and analytics UIs; filter and search; back up and restore; run
locally without recurring infrastructure; pass relevant tests; and have accurate
documentation.

Do not declare V1 complete merely because models, endpoints or screens exist.

---

## 13. Stage 0 record (completed verification, 2026-11-18)

**Verified baseline**
- Root: `/c/Users/HP/Desktop/TradeLedger`
- Python 3.13.7, Django 6.0.1, `manage.py check` clean (0 issues, exit 0)
- All required markers present: `manage.py`, `config/`, `apps/`, `templates/`,
  `static/`, `media/`, `README.md`, `.gitignore`
- Four apps registered via `AppConfig`; models are placeholders; no app migrations
- `db.sqlite3` contains only Django system tables
- No tests exist
- Git not initialised (and not authorised to initialise)

**Deliverable status** (updated after the master specification arrived)
- Verified project baseline: **complete**
- Final approved schema: **proposed and awaiting owner approval — `STAGE_0_REPORT.md` §4**
- Architecture summary / lifecycle / financial / import rules / decision register /
  implementation plan: **complete — `STAGE_0_REPORT.md`**
- Baseline Git state: not created (not authorised)

### 13.1 BLOCKER — missing schema specification (RESOLVED 2026-11-18)

The owner supplied the complete master specification in conversation; it is now
persisted verbatim as `TRADELEDGER_SKILL.md` in the repo root, so recovery no
longer depends on chat history. The blocker below is retained as history.

The original finding: no schema document existed in the project or in available
conversation attachments. A full search for `*schema*`, `*spec*`, `*decision*`, `*.pdf`,
`*.docx`, `*.txt`, `*.json`, `*.yaml`, `*.yml`, `*.csv` and documentation
directories returned only `requirements.txt`; `README.md` is a setup guide with no
data model.

**Required before Stage 0 can be completed:**

1. Entity definitions and field lists for `TradingAccount`, `TradingSetup`,
   `Trade`, `TradeExecution`, `TradeEvent`, `TradeAttachment`, `ImportBatch`, and
   any import-row / excluded-position models.
2. Field types, nullability, `choices`, defaults, decimal precision/scale, units.
3. Unique, check and account-scoped constraints; indexes.
4. Deletion rules (`on_delete`, `PROTECT`/`SET_NULL`/cascade) per relationship.
5. Version-tag map (V1 … Vn) and affected sections — so stale tags can be fixed
   and the whole document swept.
6. Trade lifecycle section: stored statuses, derivation rules, post-first-
   execution behaviour.
7. Append-only correction section: delete semantics for mixed imported/manual
   executions, protection of manual notes/events/attachments, approved V1 policy.
8. Final `D1`–`D16` decision table.
9. Import specification: supported CSV structure, timezone/offset handling,
   netting reversal rules, OUT_BY rejection, overlap rule, duplicate detection,
   exclusions, reimport behaviour.
10. Financial calculation rules: P&L composition, cost allocation, R-multiple
    denominator, currency handling, drawdown/streak definitions.

---

## 14. Outstanding schema corrections (APPLIED 2026-11-18)

All six correction groups below are now reflected in `TRADELEDGER_SKILL.md`
(which already specified them) and are given concrete schema/rule form in
`STAGE_0_REPORT.md` §4–§8 and §9. Retained here as the audit trail:

1. **Version references**
   - Trade account immutability is **V1**, not V3.
   - `TradingAccount.currency` immutability is **V1**, not V8.
   - Sweep the entire specification for other stale version tags.
2. **Trade lifecycle semantics**
   - Stored status limited to `PLANNED` and `CANCELLED`.
   - Explain derivation of OPEN, partially entered, partially exited, CLOSED from
     executions.
   - Define behaviour of a planned trade after its first execution.
   - Ensure analytics, views and filters distinguish these states without
     contradictory stored statuses.
3. **Append-only correction behaviour**
   - Explain consequences of deleting a trade containing both imported and manual
     executions.
   - Do not silently destroy manually recorded notes, events or attachments.
   - Recommend a safe V1 correction policy; do not implement a complex correction
     system.
4. **D2 — netting reversal**
   - A netting reversal stays within one `TradeLedger` trade even if MT5 assigns
     a new position identifier.
   - Preserve individual source position identifiers on executions.
   - Explain the UI representation.
5. **Confirm remaining decisions**
   - D12: Manual SL/TP events only in V1.
   - D13: Split imports at non-standard broker offset transitions.
   - D14: Delete and reimport for an incorrect time rule, with safeguards against
     accidental loss of manual journal data.
   - D15: Exact overlap intersection; same account and symbol; no configurable
     tolerance.
   - D16: Show the import batch associated with previously excluded positions.
6. Recheck the entire affected specification for contradictions.

### 14.1 Known decision fragments

| ID | Status | Content |
|---|---|---|
| D1 | **unknown** | Not recorded anywhere accessible. |
| D2 | resolved in discussion, not yet written into spec | Netting reversal remains one TradeLedger trade across MT5 position-ID changes; source position IDs preserved on executions; UI must represent this. |
| D3–D11 | **unknown** | Not recorded. |
| D12 | confirmed in discussion | Manual SL/TP events only in V1. |
| D13 | confirmed in discussion | Split imports at non-standard broker offset transitions. |
| D14 | confirmed in discussion | Delete and reimport for an incorrect time rule, with safeguards against loss of manual journal data. |
| D15 | confirmed in discussion | Exact overlap intersection; same account and symbol; no configurable tolerance. |
| D16 | confirmed in discussion | Show the import batch associated with previously excluded positions. |

D1–D16 are now resolved or explicitly proposed in `STAGE_0_REPORT.md` §9,
by the master specification. The fragment table above is superseded by that
decision register.

---

## 15. Next action

1. Stage 0 schema package was approved; Stage 1 implemented the seven models,
   their migrations and model tests (`STAGE_1_REPORT.md`); Stage 2 implemented the
   derived lifecycle and write services (`STAGE_2_REPORT.md`); Stage 3 added the
   account and setup interface (`STAGE_3_REPORT.md`); Stage 4 added the   manual journal — planned and executed trade creation, execution entry with partial
   entries/exits, correction safeguards, cancellation, review, UI and 73 new
   tests (238 total, `STAGE_4_REPORT.md`). The stage was then reviewed; five
   issues found in that review were fixed and are recorded in the report's
   review addendum.
2. Stage 5 added append-only trade events (SL/TP/position-size changes, manual
   interventions, mistakes, notes) with derived value units, BEFORE/DURING/AFTER
   image attachments with signature-sniffed validation, checksums and safe
   deletion, event and attachment workflows, templates, CSS and 40 new tests
   (278 total, `STAGE_5_REPORT.md`).
3. Stage 6 added the MT5 import foundation: retained-file upload, SHA-256
   checksum, CSV structure probing, the parser registry, the MT5 deals and
   orders parsers, duplicate-column handling in orders, required-column
   validation, decimal and locale-number parsing, broker-timezone-to-UTC
   timestamps, OUT_BY classification, warnings and errors, parse and sample
   pages, the import batch list/detail, real-world file handling (BOM,
   Windows-1252, tab/semicolon exports, leading blank lines) and
   `docs/import-formats.md`. It was left mid-refactor and has now been repaired:
   one `status` state machine with its check constraint restored, the retained
   file used as the source of truth instead of a runtime `read_result`, dialect-
   consistent row reading, header-aware mapping, templates rebuilt on the shared
   layout, and the pytest-based staging tests replaced with Django tests.
   `apps.imports` now runs 128 tests OK and the full suite 398 tests OK; the
   live upload/parse/sample flow was walked on a throwaway server with
   screenshots in `screenshots/stage6/` (`STAGE_6_REPORT.md`).
4. Stage 7 added import preview, reconciliation and commit: typed deal loading,
   position grouping with partial fills and immediate netting reversals,
   account-scoped duplicate detection, exact manual-overlap detection, group
   exclusions, OUT_BY and orphan-sequence rejection, the preview and commit UI,
   an atomic all-or-nothing commit with batch attribution and result counters,
   safe re-import as a no-op, and a per-import timeframe choice (the owner's
   decision: MT5 deals have no timeframe and no schema change was made).
   `apps.imports` now runs 169 tests OK and the full suite 439 tests OK; the
   live upload → parse → preview → commit flow, exclusions and re-import were
   walked on a throwaway server with screenshots in `screenshots/stage7/`
   (`STAGE_7_REPORT.md`).
5. Stage 8 added the financial calculation engine: per-execution net
   contribution, entry/exit aggregation with volume-weighted prices, partial
   entries and exits, gross/net and realised P&L, one-cent outcome, planned-risk
   R-multiple, planned RR, duration, reversal volume/cost decomposition, invalid
   sequence validation and currency-grouped summaries. It is read-only and adds
   no schema. `docs/financial-calculations.md` records the formulas and the
   closed-trade/partial-exit interpretations; `apps.analytics` now runs 28 tests,
   and the full suite 467 tests OK (`STAGE_8_REPORT.md`). A seeded smoke exercised
   all 24 main application routes and calculated both manual and imported trades.
6. Stage 9 added the analytics engine: reporting queryset, win rate, gross/net
   P&L, profit factor, expectancy, R metrics, drawdown, streaks, duration,
   performance by symbol/setup/direction/timeframe/account/period, reversal
   exclusions, plan adherence, setup adherence, mistake/intervention counts and
   journal-field distributions. It is read-only and adds no schema;
   `docs/analytics.md` records every definition and limitation. `apps.analytics`
   runs 54 tests and the full suite 493 tests OK (`STAGE_9_REPORT.md`); a
   post-completion audit added regression coverage for duplicate unsaved
   executions and blank mistake notes.
7. Stage 10 added the dashboard and analytics UI: the dashboard at `/`, the
   analytics overview at `/analytics/` and the behaviour page at
   `/analytics/behaviour/`, all with account/date/granularity filters, server-
   rendered SVG bar and equity charts, KPI tiles, breakdown tables and recent
   activity. Stage 9 services gained an equity curve and an opt-in activity-date
   filter (last execution time, falling back to the journal date). Charts and
   filters are template/CSS only — no JavaScript library, CDN or new dependency.
   `apps.analytics` runs 96 tests and the full suite 535 tests OK
   (`STAGE_10_REPORT.md`).
8. Stage 11 completed the journal experience: search across symbol, account,
   setup, rationale, reflection and deal ticket; account/setup/direction/state
   filters with a journal-date range; sortable columns that reverse on click;
   25-per-page pagination preserving filters; per-row net P&L and R; and a trade
   page with a financial summary panel (VWAPs, costs, realised P&L, outcome, R,
   planned R:R, duration), the chronological event timeline, attachments and the
   review workflow. Lifecycle-state filtering runs in Python because the state
   is derived. 24 new tests; a post-completion audit fixed the truncated-period
   caption and added a 28-page route smoke test. `apps.journal` runs 249 tests
   and the full suite 562 tests OK (`STAGE_11_REPORT.md`).
9. Stage 12 was a UX and usability pass with no new features: a skip link and
   `aria-current` navigation state, accessible form fields (required markers,
   help/error ids matching Django's `aria-describedby`, a linked error summary on
   every form), custom 404/500 pages, accessible chart names and descriptions,
   small-screen layout fixes, clearer destructive confirmations and a 1.4 KB
   vanilla script that blocks double submission and marks a form busy. Shared
   form markup moved to `templates/includes/`. A follow-up pass added an equity
   data table, raised control-border and focus-ring contrast to 3:1, and checked
   focus order and the double-submit guard in headless Chrome. 10 new tests; the
   full suite is 572 tests OK (`STAGE_12_REPORT.md`).
10. Stage 13 added backup and recovery: a new `apps.backup` app with `backup`
    (database + attachments + import files into a timestamped directory with a
    hashed manifest), `verify_backup` (manifest, checksums, SQLite integrity)
    and `restore_backup` (validation, safety snapshot, atomic database swap,
    media restore, requires `--yes`). Snapshots live in `backups/`
    (`BACKUP_ROOT`, Git-ignored); `docs/backup-and-recovery.md` documents the
    workflow and limits. 22 new tests; the full suite is 594 tests OK
    (`STAGE_13_REPORT.md`).
11. Stage 14 audited authentication/access, CSRF, uploads, file paths, database
    and financial integrity, import integrity, deletion, validation, errors,
    logging, data leakage, dependencies, configuration, destructive operations,
    recovery and test coverage. One defect was fixed: snapshot verification
    followed manifest media keys that escaped the snapshot directory, so
    `verify_snapshot` now rejects absolute, backslash, drive-letter and `..`
    keys and restore refuses such snapshots. CSRF enforcement (previously
    untested because the test client skips it) and cross-trade attachment
    scoping now have regression tests. `check --deploy` warnings are all
    HTTPS/debug concerns accepted for a local HTTP app and are recorded with the
    rest of the register. 8 new tests; the full suite is 602 tests OK
    (`STAGE_14_REPORT.md`).
12. Stage 15 completed the documentation and the V1 release: `docs/architecture.md`
    (applications, services, request flow, data model), `docs/database.md`
    (tables, constraints, indexes, deletion rules, migrations),
    `docs/troubleshooting.md` and `docs/limitations.md`, plus README sections for
    local execution, a documentation index, limitations and V1 status. The final
    verification passed: `check` clean, `makemigrations --check` no changes, all
    migrations applied, `pip check` clean, 602 tests OK, a live server smoke test
    of all seven pages (200) and the custom 404, and a full backup → verify →
    restore cycle on a copy of the real database with the project database
    unchanged. Release summary, checklist, audit points and limitations are in
    `STAGE_15_REPORT.md`.
13. The approved stage plan is complete. Await explicit authorisation before
    adding any new feature, export, review report or platform change; none is
    started.

**No stage beyond Stage 15 is authorised. The V1 stage plan is complete; do not
start any new scope without explicit authorisation.**
