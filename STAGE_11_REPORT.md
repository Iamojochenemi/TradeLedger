# TradeLedger — Stage 11 Report

**Journal experience.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 11 — journal experience |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` Stage 11 |
| Migrations | None — listing, filtering and summaries are computed on demand |
| Next stage | Not authorised |

Stage 11 completes the journal interface. Stages 3–5 already provided planning,
executions, events, attachments and the review form, so this stage adds the
missing listing work (search, filters, sorting, pagination), the financial
summary on the trade page, a proper event timeline and per-row performance.

---

## 1. Completed

### Listing (`TradeListView`, `templates/journal/trade_list.html`)

- **Search** over symbol, account name, setup name, entry rationale, reflection,
  lessons learned and the external deal ticket. Case-insensitive, `.distinct()`
  because the ticket search joins executions.
- **Filters**: account, setup, direction, derived lifecycle state, and an
  inclusive journal-date range (`created_at`).
- **Sorting**: newest/oldest, symbol A–Z/Z–A, account A–Z/Z–A. Clicking the
  active column reverses it. Sort is a whitelisted form field, so an arbitrary
  `order_by` is impossible.
- **Pagination**: 25 trades per page with previous/next links that preserve the
  active search and filters. An out-of-range page clamps to the last page.
- **Per-row figures**: net P&L in the account currency and R multiple, shown only
  when the trade has executions, plus outcome pills next to the lifecycle pill.
- **States**: no trades at all, no trades matching the filters (with a clear
  link), and an invalid range/form (with the submitted values kept so the range
  can be corrected).

### Trade page (`TradeDetailView`, `templates/journal/trade_detail.html`)

- **Financial summary panel** from the Stage 8 engine: net P&L, gross P&L,
  realised P&L, outcome, R multiple, duration, commission/swap/fees, VWAP entry,
  VWAP exit and planned R:R, in the account currency.
- Open trades state that outcome, R and duration need a full exit rather than
  showing an empty or zero value.
- Invalid execution sequences show the reconciliation reason and suppress
  totals, so an unreconciled trade never reports money.
- **Event timeline**: events render chronologically as a vertical timeline with
  time, type, mistake category, old → new value and note. Executions keep their
  dense chronological table, which is the ledger itself.

### Supporting changes

- `TradeFilterForm` and `TRADE_SORT_CHOICES` in `apps/journal/forms.py`, with
  date-order validation, `is_filtered`, `sort_value()` and `selected_values()`.
- `views_trades.py`: the listing moved from `ListView` to a paginating
  `TemplateView` because the state filter is derived in Python; the detail view
  now supplies `financials`.
- CSS: filter search field, result count, sort links, pagination and timeline
  styles. No JavaScript and no new dependency.

---

## 2. Decisions

- **State filtering in Python.** Lifecycle is derived from execution
  classifications including `INOUT` reversals; re-implementing it in SQL would
  duplicate business logic and could disagree with the ledger. Rows are filtered
  before pagination, so page counts stay honest.
- **Journal date, not activity date.** The listing filters on `created_at`, the
  date the plan was recorded. The analytics pages already offer the activity
  basis; mixing both meanings in one control would be ambiguous.
- **Pagination at 25.** A personal journal stays readable, and the filtered row
  list is cheap to paginate at this scale.
- **Whitelisted sort field.** Sorting is a form choice, not a free `order_by`.
- **Per-row money only with executions.** A planned trade has no realised P&L, so
  a `0.00` would be a fabricated result; it shows `—`.
- **No duplicate timeline for executions.** The execution table is already
  chronological and carries ten columns; a timeline of the same rows would add
  nothing. Events, which are short, get the timeline treatment.

---

## 3. Verification

Verified after the final code change:

```
python manage.py check                          # System check identified no issues (0 silenced).
python manage.py makemigrations --check         # No changes detected
python manage.py test apps.journal              # 249 tests, OK
python manage.py test apps.analytics            # 97 tests, OK
python manage.py test                           # 562 tests, OK
```

Baseline before Stage 11 was 535 passing tests; 24 were added in
`apps/journal/tests/test_journal_listing.py`. No existing test was weakened — the
one pre-existing listing test still passes unchanged.

### Post-completion audit

A walkthrough of every page and of the Stage 10–11 code found one real defect and
one coverage gap, both fixed:

- The period-bar caption said "12 periods shown" without indicating that older
  periods were omitted, because the include could not see the untruncated group
  count. The section now carries `period_total`, with a regression test.
- A route smoke test (`apps/journal/tests/test_smoke_routes.py`) renders 28 main
  pages — dashboard, journal with filters, both trade forms, detail, review,
  cancel, execution/event/attachment forms, accounts, setups, imports, analytics,
  behaviour and an invalid filter combination — against seeded data.

Final counts after the audit: `apps.journal` 249, `apps.analytics` 97,
`apps.imports` 169, `apps.accounts` 47; 562 total, all passing.

---

## 4. Known limitations

- Search is substring matching; there is no ranking, fuzzy match or saved search.
- The state filter loads every SQL-matching trade to derive states. Fine for a
  personal journal, but a multi-year history with tens of thousands of trades
  would want a materialised state column (which the contract currently forbids
  as redundancy).
- No filters by outcome, R range, mistake type or attachment presence.
- No bulk actions, inline editing or column chooser.
- Listing cannot sort by net P&L or R because those are calculated, not stored.
- Pagination shows previous/next only, without numbered pages or a page-size
  control.
- The event timeline is read-only; editing/deleting events is not supported by
  the append-only event model.

---

## 5. Roadmap status

- Completed: Stage 0 through Stage 11.
- Current stage: Stage 11 — COMPLETE.
- Next stage: not authorised, not started.
- Blockers: none code-side.

---

## 6. Authorization required

Work stops here. No further stage has been started.
