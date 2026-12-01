# TradeLedger — Stage 14 Report

**Security, reliability and final audit.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 14 — Security, reliability and final audit |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` Stage 14 |
| Migrations | None |
| Next stage | Stage 15 — not authorised |

---

## 1. Method

The audit reviewed the request-handling, storage, upload and recovery paths in
full: settings and URL configuration, every view, forms, models and their
constraints, the attachment service, the import upload/parse/commit path, the
backup and restore services and commands, the one JavaScript file and the base
template. Financial and analytics code was checked by targeted search (Decimal
use, rounding, division guards, float usage) rather than a line-by-line read,
since Stage 8 and Stage 9 already established those formulas and definitions and
97 analytics tests cover them.

Beyond reading, the audit used:

- `python manage.py check --deploy` to surface configuration warnings.
- `python -m pip check` for dependency consistency.
- Searches for `mark_safe`, `|safe`, `autoescape off`, `csrf_exempt`, `.raw(`,
  `extra(`, `RawSQL`, `eval`, `exec`, `subprocess`, `os.system` and outbound
  network imports: no hits anywhere outside comments.
- A count of every `<form>` against `{% csrf_token %}`: the only forms without a
  token are the two GET filter forms, which must not have one.
- New tests written for the properties that had no coverage.

---

## 2. Areas reviewed

| Area | Result |
|---|---|
| Authentication / access | No application login by design; access is local HTTP on 127.0.0.1 behind `ALLOWED_HOSTS`, plus Django admin's own login. Documented as accepted risk R1. |
| CSRF | `CsrfViewMiddleware` active; every POST form carries `{% csrf_token %}`; `commit_import_batch` is `@require_POST`. Previously untested — now covered by `test_security.py`. |
| File uploads | Attachments: 10 MiB cap enforced before buffering, format sniffed from magic bytes, browser MIME ignored, stored name is a UUID, row and file rolled back together. Imports: `.csv`/`.txt` only, 2 MiB cap, stored under a generated UUID name. |
| File paths | The only `open()` calls are on settings-derived paths (`MEDIA_ROOT`, the snapshot directory). No user-supplied path is joined. One weakness found and fixed (F1). |
| Database integrity | No raw SQL in application code. Check constraints on every state field plus money, volume, size and duration limits; `PROTECT` on all history-bearing foreign keys; unique deal ticket per account. |
| Financial integrity | `Decimal` throughout; rounding via `quantize` with an explicit rule; zero-denominator cases guarded. No float arithmetic outside SVG chart geometry. |
| Import integrity | Parsing is stateless and re-derivable from the retained file; commit runs in one transaction with a locked batch, duplicate deal tickets skipped, and a failure rolls back and marks the batch failed. |
| Deletion | No trade, account, setup or batch delete endpoint exists. Execution and attachment deletion are service-guarded; attachment files are removed after commit and a missing file is tolerated. |
| Validation | Models use `full_clean` on service paths; every write path validates through model or service. Untrusted POST values (parser hint, timeframe, exclude keys) are validated or rejected by the service. |
| Errors | Custom 404 and 500 pages, no exception text on either; 405 for GET on POST-only endpoints (tested); failed image/import uploads show a message rather than a traceback. |
| Logging | Django's default console logging only; no log file. Accepted as R9 for a local single-user app. |
| Data leakage | No outbound network calls in the codebase; no CDN assets; templates autoescape everywhere (`|safe`/`mark_safe` absent); 500 page leaks nothing; `DEBUG` is documented as a local-only switch. |
| Dependency security | `Django==6.0.1`, `tzdata==2026.6`, nothing else; `pip check` reports no broken requirements. Offline environment, so no CVE database lookup (R13). |
| Configuration | `SecurityMiddleware`, `XFrameOptionsMiddleware`, `SECURE_CONTENT_TYPE_NOSNIFF=True`, `SECURE_REFERRER_POLICY=same-origin`, `X_FRAME_OPTIONS=DENY`, `SESSION_COOKIE_HTTPONLY=True`, SameSite Lax, password validators configured, `ALLOWED_HOSTS` defaults to localhost. |
| Destructive operations | Restore requires `--yes`, refuses invalid snapshots and takes a safety snapshot first; no destructive HTTP endpoint; toggles are POST-only. |
| Recovery | Verified end-to-end in Stage 13; hardened here against a hostile manifest. |
| Test coverage of critical paths | 602 tests, 97 of them analytics, 170 import, 263 journal, 47 accounts, 25 backup. Critical paths covered: upload validation and rollback, parse/commit atomicity, duplicate tickets, lifecycle and financial edge cases, restore refusal and success, CSRF and lookup scoping (new). |

---

## 3. Findings and fixes

### F1 — Snapshot verification followed media keys outside the snapshot (fixed)

**Severity: medium.** `verify_snapshot` joined a manifest's media key onto
`<snapshot>/media/`. A key such as `../../x.png` or an absolute Windows path
resolved outside the snapshot directory, so verification would read and hash an
arbitrary file on the machine and report the snapshot as valid if the hash
matched. `restore_backup` trusts verification, so a snapshot built by hand could
pass the gate before restore.

**Fix:** `apps/backup/snapshot.py` now resolves every media key through
`_media_target()`, which rejects keys that are absolute, contain a drive letter,
use a backslash separator, or contain an empty, `.` or `..` component. Such a
snapshot is reported as invalid ("points outside the snapshot") and restore
refuses it.

**Regression tests:** three — rejection during verification (relative escape),
rejection of an absolute key, and restore refusing the same snapshot while
leaving the live database unchanged.

### F2 — Uploaded file names (verified, no defect)

The audit suspected a long filename could reach `ImportBatch.full_clean()` and
raise an uncaught `ValidationError` (a 500 instead of a form error). A 304
character filename was posted through the upload view: Django truncates the name
to 255 characters while preserving the extension, and the upload succeeds.
**No code change**; a regression test now pins that behaviour
(`test_very_long_filename_is_trimmed_instead_of_erroring`).

### F3 — CSRF protection was never exercised (test gap, closed)

The Django test client skips CSRF by default, so no test proved the middleware
was live on state-changing endpoints. `apps/journal/tests/test_security.py` now
posts without a token (403, nothing written) and with a token (302, execution
created) using `enforce_csrf_checks=True`.

### F4 — Cross-trade attachment access (verified)

Attachment views look the attachment up through the trade's own relation, so an
attachment id belonging to another trade 404s and is not deleted. Covered by a
new test.

### Accepted configuration warnings

`check --deploy` reports six warnings, all deployment-over-HTTPS concerns: HSTS,
SSL redirect, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, the development
secret key and `DEBUG=True`. TradeLedger is served over plain HTTP on the local
machine only; the secret key and debug flag are environment-driven with
documented safe defaults. These are recorded in the risk register rather than
"fixed", because enabling them would break local access without adding
protection on a machine the owner already controls.

---

## 4. Changes

New:

- `apps/journal/tests/test_security.py` — 4 tests (CSRF enforcement, lookup
  scoping, delete requires POST).

Modified:

- `apps/backup/snapshot.py` — `_media_target()` guard used by `_verify_media`.
- `apps/backup/tests/test_snapshot.py` — 3 traversal/restore tests.
- `apps/imports/tests/test_views.py` — 1 long-filename regression test.

No models, migrations, templates, URLs, settings or dependencies changed. The
application's behaviour is unchanged for valid input.

---

## 5. Verification

```bat
python manage.py check                    # System check identified no issues
python manage.py makemigrations --check   # No changes detected
python -m pip check                       # No broken requirements found
python manage.py test                     # 601 -> 602 tests, OK
```

Per application after the fixes:

| App | Tests |
|---|---|
| accounts | 47 |
| journal | 263 |
| imports | 170 |
| analytics | 97 |
| backup | 25 |
| **Total** | **602** |

The new traversal tests were run against the unfixed code first and failed
(`check.ok` was `True` for a `../` key), so they genuinely cover the fix.

---

## 6. Remaining risk register

| ID | Risk | Severity | Status |
|---|---|---|---|
| R1 | No application login. Anything that can reach the port can read and change the journal; protection relies on localhost binding, the OS account and the router. | Medium | Accepted for a single-user local app. Optional local login is a reasonable future addition. |
| R2 | `DEBUG` defaults to on and `SECRET_KEY` has an insecure default unless environment variables are set. Exposing the app with these defaults would leak debug pages and weaken sessions. | Medium | Documented; defaults are for the local machine only. |
| R3 | With `DEBUG=False` the built-in media route is removed, so attachment links and uploaded images stop resolving. | Medium | Accepted while the app is run locally with `runserver`; needs a static/media server before any non-debug deployment. |
| R4 | Snapshot validation is checksum-based, not signed. Someone who rewrites a file and its manifest together produces a snapshot that verifies. | Low | Accepted; snapshots are the owner's own files. |
| R5 | Restore is atomic for the database but not across the media copy; an interruption can leave media partly restored. | Low | Mitigated by the pre-restore safety snapshot and documented recovery steps. |
| R6 | `select_for_update()` is a no-op on SQLite; concurrency safety rests on transactions and unique constraints. | Low | Accepted; single-user workload. |
| R7 | Image uploads are signature-checked but not fully decoded (no Pillow), so a corrupt file with a valid header is stored. | Low | Accepted; the file is inert and served as its sniffed type with `nosniff`. |
| R8 | Sample CSVs opened in a spreadsheet could execute a formula present in imported text. | Low | Accepted; the data originates from the owner's own broker export. |
| R9 | No log file or error monitoring; a failure outside the console leaves no record. | Low | Accepted; the 500 page is safe and Django logs to the console. |
| R10 | Backups are unencrypted and on the same disk unless copied elsewhere. | Medium | Documented in `docs/backup-and-recovery.md`; off-site copies are manual. |
| R11 | SQLite is a single-writer database without the durability controls of a server; no WAL, default 5 s busy timeout. | Low | Accepted; matches the local-first constraint. |
| R12 | The admin site is enabled and exposes all models to staff users. | Low | Only a superuser the owner creates can reach it. |
| R13 | Dependency vulnerability checking is limited to `pip check`; the environment is offline, so no advisory lookup was possible. | Low | Accepted; only Django and `tzdata` are installed, pinned in `requirements.txt`. |

No open critical or high findings.

---

## 7. Roadmap status

- Completed: Stage 0 through Stage 14.
- Current stage: Stage 14 — COMPLETE.
- Next stage: Stage 15 (documentation and V1 release) — not authorised, not
  started.
- Blockers: none.

---

## 8. Authorization required

Work stops here. No further stage has been started.
