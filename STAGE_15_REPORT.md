# TradeLedger — Stage 15 Report

**Documentation and V1 release.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 15 — Documentation and V1 release |
| Status | COMPLETE — V1 released |
| Basis | `TRADELEDGER_SKILL.md` Stage 15 |
| Version | 1.0.0 (release label; the code has no version constant) |
| Migrations | None added |
| Next stage | None — stage plan complete |

---

## 1. Summary

TradeLedger V1 is a local-first Django forex journal: planned and executed
trades across multiple accounts, executions, events, screenshots, MT5 history
import with preview and atomic commit, financial and behavioural analytics, and
command-line backup and restore. Everything runs on one machine with SQLite and
local files. No account, API key, network connection or paid service is needed.

Stage 15 completed the documentation set, checked it against the code, and ran
the final verification: Django checks, migration state, the full test suite, a
live server smoke test of every page, and a complete backup → verify → restore
cycle on a copy of the real database.

---

## 2. Documentation delivered

| Document | Contents |
|---|---|
| `README.md` | What the app is, stack, project layout, Windows setup, configuration, local execution, documentation index, feature summaries, backup commands, limitations, checks, V1 status |
| `docs/architecture.md` | **New.** Request flow, the five applications and their responsibilities, every service module, data model diagram, cross-cutting rules, templates, configuration |
| `docs/database.md` | **New.** All seven tables with columns, constraints by name, indexes, deletion rules, migration list, derived-not-stored rule, integrity guarantees |
| `docs/troubleshooting.md` | **New.** Startup, database, media/static, import, backup/restore, analytics, CSRF, admin and test problems with concrete fixes |
| `docs/limitations.md` | **New.** Consolidated, grouped limitation list: access and operation, journal, imports, financial/analytics, backup, security, out of scope |
| `docs/import-formats.md` | Existing; still accurate for the parser versions in use |
| `docs/financial-calculations.md` | Existing; matches `apps/analytics/services/financial.py` |
| `docs/analytics.md` | Existing; matches `performance.py` and `behaviour.py` |
| `docs/backup-and-recovery.md` | Existing; updated in Stage 13, still matches the commands |

Each new document was written from the code and the verified behaviour, not from
intent: table and constraint names, commands, settings defaults, route list and
limitations were read or run before being documented.

---

## 3. README changes

- A documentation index linking all eight documents.
- A "Local execution" section covering `runserver`, localhost binding, stopping
  the server, where the data lives and how to start from an empty database.
- A "Limitations" summary linking the full document.
- A "V1 status" statement: approved stages complete, core workflows tested, no
  external service required.
- The checks section now states the suite size and what it covers.

---

## 4. Final verification

| Check | Command | Result |
|---|---|---|
| Django system check | `python manage.py check` | No issues (0 silenced) |
| Schema drift | `python manage.py makemigrations --check --dry-run` | No changes detected |
| Migration state | `python manage.py showmigrations --plan` | All applied ([X]), including the four schema migrations and sessions |
| Dependency consistency | `python -m pip check` | No broken requirements |
| Full test suite | `python manage.py test` | **602 tests, OK** |
| Application starts | `runserver 127.0.0.1:8123 --noreload` | Started; requests logged; stopped cleanly afterwards |
| Core pages | `GET /`, `/trades/`, `/analytics/`, `/analytics/behaviour/`, `/imports/`, `/accounts/`, `/setups/` | 200 for all seven |
| Error page | `GET /nope/` | 404 with the custom page |
| Backup | `manage.py backup` on a copy of `db.sqlite3` + `media/` | Snapshot written, 290,816-byte database, 18 tables, verification passed |
| Verification | `manage.py verify_backup <snapshot>` | Valid |
| Restore | `manage.py restore_backup <snapshot> --yes` | Restored; pre-restore safety snapshot written and valid; a file added after the snapshot was removed from media |
| Isolation | SHA-256 of the project's own `db.sqlite3` before and after | Unchanged |

Test distribution: accounts 47, journal 263, imports 170, analytics 97,
backup 25 — 602 total. All tests use their own database; none reads or writes
the real `db.sqlite3`.

---

## 5. V1 release checklist

| Requirement | Status | Evidence |
|---|---|---|
| All approved stages completed | Yes | Stages 0–15; `PROJECT_CONTRACT.md` stage log |
| Tests passed | Yes | 602 tests OK |
| Django checks passed | Yes | `check` clean |
| Migrations are correct | Yes | `makemigrations --check` clean; all migrations applied |
| Application starts | Yes | Live server smoke test |
| Core workflows function | Yes | 602 tests across journaling, import commit, analytics, attachments; seven pages served |
| Backup and recovery work | Yes | Backup → verify → restore exercised end to end |
| Documentation reflects reality | Yes | Written from the code and verified behaviour this stage |
| No unfinished critical functionality | Yes | No placeholder views, TODOs or disabled routes; see audit below |
| No unapproved dependencies | Yes | `Django==6.0.1`, `tzdata==2026.6` only |
| No external service required | Yes | No network calls, no CDN, no API keys; charts are server-rendered SVG |
| Known limitations documented | Yes | `docs/limitations.md` and the Stage 14 risk register |

Final audit points:

- **Placeholders:** a search for `TODO`, `FIXME` and stub views found none in
  application code. The single `NotImplementedError` is the abstract parser
  base's required method, not an unfinished feature.
- **Routes:** every URL in `config/urls.py` resolves and every page renders.
- **Imports:** the only third-party imports are Django and `tzdata` (via
  `zoneinfo`); the rest is the standard library.
- **Network:** no `requests`, `urllib.request`, `http.client` or socket use
  anywhere; `urllib.parse` is used only to build filter query strings.
- **Assets:** no CDN links, no external fonts or scripts; one local CSS file and
  one local JS file.
- **Schema:** no migrations pending, no model without a table, no table absent
  from the documented schema.

---

## 6. Known limitations

Summarised here, detailed in [`docs/limitations.md`](docs/limitations.md) and the
Stage 14 risk register:

- No application login; local HTTP; protection relies on localhost binding and
  the OS account.
- `DEBUG`/secret defaults are local development values.
- Media and static files need `DEBUG` (or a web server) to be served.
- SQLite single-writer; no background jobs; `select_for_update` is a no-op.
- MT5 deals/orders exports only, 2 MiB per file, one timeframe per import.
- No trade/account/setup deletion; imported executions are read-only.
- No mark-to-market, currency conversion or mixed-currency totals; no outcome or
  R for partial exits.
- Drawdown is absolute; charts are static SVG; no exports or period comparison.
- Backups are manual, unencrypted and local; checksums are not signatures;
  restore is not atomic across the media copy (safety snapshot mitigates).

None of these is an unfinished critical path: each is either a deliberate scope
boundary or a documented, accepted risk for a single-user local tool.

---

## 6a. Post-release cleanup (verification pass)

After the release verification, a hygiene pass removed code that no call site
used and fixed imports that referenced nothing. No behaviour changed and no test
was altered:

- `apps/imports/services/parsing.py` — removed the unused `InvalidRow` class,
  `_normalise_line_endings`, `_coerce_int`, `header_matches`,
  `has_any_known_variants`, `pick_columns`, `row_get`, the now-unused
  `CARRIAGE_RETURN` constant, and the unused `Any`, `Dict`, `Tuple`, `Union` and
  `Decimal` imports. `normalise_headers`, `ReadRow`, `ReadResult` and the parser
  API remain untouched.
- `apps/imports/services/parsers/base.py` — removed the unused `_contains_all`.
- `apps/imports/services/parsers/__init__.py` — dropped the unused `BaseParser`
  re-export; parsers import it from `parsers.base`.
- `apps/analytics/services/financial.py` — dropped the unused `field` import.
- Test modules — removed unused imports (`TradingAccount`, `reverse`,
  `dt_timezone`, `datetime`, `Trade`) and corrected a stale "temporary" smoke
  test docstring.
- Removed generated `__pycache__` directories.

Every template and static file is referenced; no template or asset was removed.
Re-verified after the cleanup: `check` clean, `makemigrations --check` no changes,
602 tests OK.

## 7. Release summary

TradeLedger 1.0.0 is ready for local use. The recommended start is the README
setup section, then creating an account under `/accounts/`, importing an MT5
deals export at `/imports/upload/`, and taking a first snapshot with
`python manage.py backup`. Back up before importing or restoring, and run
`python manage.py migrate` after restoring a snapshot from an older version.

---

## 8. Authorization required

The stage plan is complete. Work stops here; nothing beyond V1 has been started.
