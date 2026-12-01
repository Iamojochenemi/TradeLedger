# TradeLedger — Stage 7 Report

**Import preview, reconciliation and commit.**

| | |
|---|---|
| Date | 2026-11-19 |
| Stage | Stage 7 — import preview, reconciliation and commit |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` (Stage 7), `STAGE_0_REPORT.md` §4.8 and §7 import rules |
| Migrations | None — no model or schema change |
| Next stage | Stage 8 (requires authorisation) |

Stage 7 turns a parsed deals export into journal records. Every commit is
all-or-nothing, duplicate deal tickets are skipped per account, manual trades are
never merged or edited, and a reviewer can exclude individual position groups.
The preview is rebuilt from the retained file and current database on every
request, so no staged rows or exclusion selections are stored between requests.

---

## 1. Decisions taken before implementation

### Ownership decisions

- **Timeframe for imported trades.** MT5 deal exports carry no timeframe, and
  `Trade.timeframe` is required. The owner chose to select one timeframe per
  import rather than add an `UNKNOWN` choice or make the field nullable. The
  preview page asks for it; the commit is refused without a valid choice. No
  schema change was needed.

### Engineering decisions inside the approved scope

- **No exclusion model.** Stage 0 §4.8 remains authoritative: exclusions are keys
  posted by the reviewer and re-derived at commit. The retained file plus the
  committed rows reconstruct what was excluded, and the batch's warnings record
  the excluded group keys.
- **Grouping.** MT5 position identifiers are preferred. When a file has none, a
  running signed-volume episode per symbol is used. Partial fills and multiple
  exits stay in one group.
- **Netting reversals (D2).** When a position flattens and the next position on
  the same symbol opens at the exact same timestamp in the opposite direction,
  the two position identifiers are merged into one reversed episode.
- **Unsupported sequences are never guessed.** Out-by deals, exits without an
  opening deal in the file, and exits larger than entries mark the group
  unsupported. Unsupported groups cannot be checked for commit; the reason is
  shown per group and the offending rows stay visible.
- **Orders are not committable.** `mt5_orders` files still parse for inspection,
  but the preview explains that orders are intent and asks for a deals export.
- **Overlap is advisory.** An exact interval intersection on the same account and
  symbol against manual trades is shown as a conflict; the reviewer decides
  whether to exclude the group. Nothing is merged or modified.
- **Duplicates are skipped, not errors.** A ticket that already exists in the
  account is removed before grouping and counted. Re-importing a whole file is a
  successful no-op commit with zero new trades.

---

## 2. Completed

### Position grouping (`apps/imports/services/grouping.py`)

- Groups by `external_position_id` when every deal has one; otherwise by symbol
  and running signed volume, so interleaved symbols do not split an episode.
- Entry/exit volumes, start/end timestamps, direction, open/closed state and a
  reversal flag are derived per group.
- Immediate cross-position reversals are merged; a reversal after a gap remains
  two groups.
- OUT_BY, orphan exits and exit-volume overflow produce an explicit unsupported
  reason instead of a fabricated trade.

### Typed deal loading (`apps/imports/services/import_rows.py`)

- Re-reads the retained file, resolves the parser and timezone, and converts
  staged fields into typed `Deal` objects with aware UTC timestamps and
  `Decimal` amounts.
- Refuses to load an orders export for commit.
- Keeps a JSON-safe source snapshot per deal for `TradeExecution.raw_source_data`.

### Reconciliation preview (`apps/imports/services/reconciliation.py`)

- Duplicate detection is account-scoped on `external_deal_ticket`; a ticket
  repeated inside the same file keeps its first row and is counted once.
- Existing-ticket lookups are chunked so a large export cannot exceed SQLite's
  parameter limit.
- Manual overlap uses each manual trade's execution span on the same account and
  symbol with exact, tolerance-free interval intersection.
- Produces counts for rows, valid deals, invalid rows, duplicates, groups,
  expected trades and expected executions.
- Applies exclusion keys and reports excluded, unsupported and overlapping
  groups separately.
- Warnings name unsupported groups, overlapping manual trade ids and duplicate
  tickets.

### Atomic commit (`apps/imports/services/commit.py`)

- Validates batch state (`PARSED`/`PREVIEWED`) and the selected timeframe.
- Rebuilds the preview inside the request; client counts are never trusted.
- Creates one `Trade` per selected group with `source=IMPORTED` and the chosen
  timeframe, then one `TradeExecution` per deal through the existing write
  service, carrying the import batch and the raw source row.
- The batch status, counters and warnings are updated in the same transaction.
- Any exception rolls back every trade and execution, marks the batch `FAILED`
  and records the error. Nothing is partially imported.
- Re-imports create nothing and still record the batch as `COMMITTED` with the
  duplicates-skipped count.
- Excluded group keys are appended to the batch warnings as the audit record.
- The review page posts excluded keys only (Stage 0 §4.8), so a preview with many
  groups cannot hit Django's form-field limit.

### UI

- New preview page at `/imports/<pk>/preview/` with file summary, warnings,
  timeframe selector, per-group include checkboxes, volume/state/overlap columns
  and a commit button.
- Detail page gains the preview/commit action, a commit-result panel (records,
  trades, executions, duplicates, failed/unsupported) and keeps the sample
  download available after preview and commit.
- The import list copy now describes reconciliation and commit instead of a
  parse-only stage. `PREVIEWED` and `COMMITTED` pill styles already existed.

### Tests

- 41 new tests across `test_grouping.py`, `test_reconciliation.py`,
  `test_commit.py` and `test_stage7_views.py`:
  - position-id and fallback grouping, partial fills, interleaved symbols,
    immediate and gapped reversals, open groups, OUT_BY, orphan exits and volume
    overflow;
  - duplicate skipping, in-file repeated tickets, account isolation,
    manual-vs-imported overlap, exclusion counts, orders rejection, out-by
    warnings;
  - commit attribution, timeframe application, exclusions, re-import no-op,
    in-file repeats, injected mid-commit failure with full rollback, invalid
    timeframe, state guard, all-groups-excluded refusal, manual-note
    preservation, invalid-row counting, lifecycle derivation and the journal
    page for an imported trade;
  - preview rendering/status transition, UTC window display, re-parse from
    preview, commit redirect and counts, checked-group exclusion, missing
    timeframe, all groups excluded, GET rejection, committed detail and sample
    availability.

---

## 3. Verification

```
python manage.py check                         # no issues
python manage.py makemigrations --check        # No changes detected
python manage.py test apps.imports             # 169 tests, OK
python manage.py test                          # 439 tests, OK
```

Stage 6 left 128 import tests and 398 suite tests; Stage 7 adds 41, all passing.
A read-only smoke of `/`, `/accounts/`, `/trades/`, `/setups/`, `/imports/` and
`/imports/upload/` returned 200 (the root redirects to accounts).

### Live walkthrough

A throwaway database and media root were used; the developer database was not
touched. The flow was exercised with a four-row deals export containing two
closed positions:

- upload → `PENDING`, parse as `mt5_deals` → `PARSED` (4 of 4 rows);
- preview → `PREVIEWED`, two groups `position:555` and `position:777`, both
  closed and ready, broker times converted to UTC;
- commit with timeframe `H1` and both groups → `COMMITTED`, 2 trades, 4
  executions, all four deal tickets attributed to the batch;
- commit result rendered on the detail page and the imported trade opens in the
  journal;
- a second pass excluded `position:777`: only EURUSD was committed, the exclusion
  was recorded on the batch, and a later re-import skipped the two existing
  tickets while importing the previously excluded GBPUSD group;
- preview windows rendered in UTC (`10:30`, not the project-local `11:30`).

Screenshots: `screenshots/stage7/preview.png` and
`screenshots/stage7/detail.png`. The throwaway database, media directory,
settings module, server process and CSV were deleted afterwards.

### Fixes made during the verification pass

- The preview window was labelled UTC but rendered in the project timezone; it
  now converts explicitly to UTC, with a regression assertion.
- A deal ticket repeated inside one file previously reached the new execution
  insert and aborted the whole commit. The first row is now kept, the repeat is
  counted as a duplicate and reported, and the rest of the batch commits.
- The review form posted every included group, which contradicts Stage 0 §4.8
  and risks Django's field limit on large previews. It now posts excluded keys
  only; the server still rebuilds and re-checks the selection.
- A previewed batch had no route back to parsing. Re-parsing is now allowed
  from `PREVIEWED`, and a refused commit returns to the preview page so the
  timeframe or exclusions can be corrected.
- Existing-ticket lookups are chunked and the duplicate-ticket list is capped in
  the page, so large files stay within limits.

---

## 4. Known limitations

- **No real broker export.** Verification still uses documented formats and
  fixtures. A broker-supplied deals export remains the final parser and grouping
  sign-off.
- **One timeframe per import batch.** Rows from mixed timeframes must be split
  into separate imports; the choice overwrites nothing but applies to every trade
  in the batch.
- **Cross-position out-by closes are rejected.** A group containing OUT_BY must
  be excluded or split; the opposing position is not auto-resolved.
- **Partial re-imports can orphan exits.** If earlier deals of a position already
  exist, the remaining fresh exit-only group is marked unsupported rather than
  attached to the existing trade.
- **Cross-position reversal detection is immediate-only.** It requires the new
  position to open at the exact timestamp of the old position's last close. A
  netting reversal after any gap becomes two groups.
- **Fallback grouping without position ids assumes one net position per symbol.**
  Hedging accounts with simultaneous opposite positions in one symbol and no
  position ids cannot be separated.
- **Files mixing position-id and id-less rows fall back to episodes**, because
  partial identifiers cannot be trusted.
- **Exclusions are not a stored entity.** They survive only as keys
  re-derived from the file and as warnings on the committed batch.
- **No undo/edit of a committed import.** Corrections rely on the journal's
  existing execution safeguards and are not part of this stage.
- **Warnings still cap at 100**, and only the first staged row is displayed.
- Imports remain reachable without login; Stage 14 owns access control.

---

## 5. Roadmap status

- Completed: Stage 0 through Stage 7.
- Current stage: Stage 7 — COMPLETE.
- Next stage: **Stage 8** — not authorised, not started.
- Blockers: none code-side; a real broker export is still wanted.

---

## 6. Authorization required

Work stops here. No Stage 8 scope has been started.
