# TradeLedger — Stage 4 Report

**Manual journaling.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 4 — Manual journaling |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §9, §13, §14, §16, §19 |
| Migrations | None added or changed |
| Next stage | Stage 5 — Trade events and attachments (requires authorisation) |

No model, migration, setting, import, analytics or attachment code was changed.
This stage adds a journaling layer over the Stage 2 services; the models remain
exactly as approved in Stage 0/1.

---

## 1. Completed

### Planned trade creation (`/trades/new/planned/`)

- Records a trade before it is executed: account, optional setup, symbol,
  direction, timeframe, planned entry/SL/TP, planned risk percentage, planned
  risk amount, planned volume and the free-form plan notes (market direction,
  liquidity context, market structure, entry reason, entry emotion, confidence).
- The trade is stored with `status=PLANNED` and `source=MANUAL`; no executions
  are created.
- Accounts and setups are limited to active ones for new trades; an existing
  trade keeps its own (possibly since-deactivated) account and setup selectable.

### Executed trade creation (`/trades/new/executed/`)

- Same plan fields plus the first execution: price, volume, execution time,
  commission, swap, fee and an optional deal ticket.
- Trade and execution are written in one transaction. If the execution is
  invalid, neither row is written.
- `planned_volume` stays optional and is never invented from the fill: when the
  user supplies a plan volume, the entry-completeness states work; otherwise the
  trade reports `OPEN` rather than guessing what the plan was.
- The manual UI never sets `source=IMPORTED`; broker imports stay Stage 6–7 work.

### Trade editing (`/trades/<id>/edit/`)

- All plan fields are editable.
- The account is locked (field disabled, with a visible explanation) once the
  trade has executions, mirroring the Stage 3 currency lock: executions belong to
  an account, so moving the trade would move its ledger.
- Symbol is not restricted to a hardcoded pair list — the journal accepts whatever
  the user traded.

### Manual execution creation (`/trades/<id>/executions/add/`)

- Adds entries and exits after the trade exists: classification (IN/OUT), deal
  direction, price, volume, time, commission, swap, fee, external ticket.
- Defaults follow the current position: a flat trade suggests an `IN`/`BUY`
  execution, an open long suggests `OUT`/`SELL` (the opposite for shorts).
- Partial entries and partial exits are ordinary executions; the lifecycle engine
  derives `PARTIALLY_ENTERED` / `PARTIALLY_EXITED` from the volumes.

### Execution editing (`/trades/<id>/executions/<id>/edit/`)

- Manual executions can be corrected: classification, direction, price, volume,
  time, costs and ticket.
- Trade, account, source and import provenance are never writable through the
  execution form.
- Imported executions are not editable through this screen (see safeguards).

### Correction safeguards

Every execution write (add, edit, delete) runs inside a transaction and then
re-derives the lifecycle. If the sequence would become `INVALID`, the write is
rolled back and the reason is shown on the form (or as a message for deletes):

- an exit with no open position to close;
- an entry that opposes an open position;
- a volume that would reverse the position;
- a direction that contradicts the trade's direction (for the opening entry);
- an execution before an existing one that breaks the sequence.

An edit that would break the sequence leaves the stored execution untouched.
Deleting the opening execution of a closed trade is refused the same way.

Imported executions are append-only in the manual UI: the detail page shows
"Append-only" and no edit/delete links, and the service layer independently
rejects the attempt with an explanatory message, so a hand-crafted POST is
refused too.

### Trade cancellation (`/trades/<id>/cancel/`)

- Cancels a planned trade through a confirmation page (`POST`).
- A trade with any executions cannot be cancelled — cancelling would orphan the
  recorded fills. The refusal is reported, and the status is unchanged.

### Post-trade review (`/trades/<id>/review/`)

- Records exit reason, whether the plan was followed, reflection and lessons
  learned. These are stored on the trade, not computed.
- The review is available at any point and is independent of the derived
  lifecycle, so a review can be written while a position is still open.
- The detail page shows the review when present and links to edit it.

### Journal interface

- `/trades/` — all trades with account, symbol, direction, timeframe, creation
  date, open volume and derived state. Empty state with both creation actions.
- `/trades/<id>/` — plan values, position summary (entry/exit/open/net volume,
  execution count, reversal flag), the derived state pill, every execution in
  time order, review section and actions. An `INVALID` sequence is displayed as
  an error panel with the engine's reason and correcting guidance — never hidden
  or "fixed" by writing derived fields.
- `/trades/<id>/review/`, `/trades/<id>/cancel/`, `/trades/<id>/executions/add/`,
  `/trades/<id>/executions/<id>/edit/`, `/trades/<id>/executions/<id>/delete/`.
- Navigation now reads Journal / Accounts / Setups; `GET /` still redirects to
  accounts.

---

## 2. Files created or modified

Created:
- `apps/journal/services/journaling.py`
- `apps/journal/views_trades.py`
- `apps/journal/urls_trades.py`
- `apps/journal/tests/test_journaling.py`
- `apps/journal/tests/test_trade_forms.py`
- `apps/journal/tests/test_trade_views.py`
- `templates/journal/_form_field.html`
- `templates/journal/trade_form.html`
- `templates/journal/trade_list.html`
- `templates/journal/trade_detail.html`
- `templates/journal/trade_review.html`
- `templates/journal/execution_form.html`
- `templates/journal/trade_cancel.html`
- `templates/journal/execution_delete.html`
- `STAGE_4_REPORT.md`

Modified:
- `apps/journal/forms.py` — `TradePlanForm`, `ExecutedTradeForm`,
  `ManualExecutionForm`, `TradeReviewForm`, field constants and helpers.
- `apps/journal/services/__init__.py` — exports for the journaling services.
- `config/urls.py` — `trades/` include.
- `templates/base.html` — Journal navigation entry and active state.
- `static/css/app.css` — journal styles (detail grid, stat grid, compact tables,
  message variants, invalid panel).
- `PROJECT_CONTRACT.md` — stage status and next action.

Unchanged: all models, all migrations, settings, requirements, admin, Stage 2
services and Stage 3 account/setup code.

---

## 3. Technical decisions

- **A journaling layer, not changes to the Stage 2 services.** `create_trade`,
  `cancel_trade`, `create_execution` and the lifecycle engine are the tested
  primitives; `journaling.py` composes them and adds the one rule the lower
  layer cannot own: "a manual write may not leave an invalid ledger".
- **Trade URLs under `/trades/`.** `journal` already owns `/setups/`. A second
  include with namespace `trades` keeps account and setup URLs untouched and
  makes the journal's URLs self-describing.
- **Validation of the whole sequence after each write, not only of the new row.**
  A single execution can be valid in isolation and still contradict the ledger
  (for example, deleting an entry leaves an orphan exit). Re-deriving after the
  write, inside the transaction, catches both.
- **Rollback rather than a pre-check.** Pre-checking each rule would duplicate
  the lifecycle engine and drift from it. The engine stays the single source of
  truth; the transaction makes its verdict enforceable.
- **Reading executions from the database in the safeguard.** During testing this
  was found to matter: a trade fetched with `prefetch_related("executions")`
  hands back a cache predating the write, so an invalid sequence looked valid and
  a delete was allowed. `_ensure_valid_lifecycle` now queries executions
  explicitly. `test_invalid_sequence_is_rejected` and
  `test_deletion_that_breaks_the_sequence_is_refused` fail against the previous
  code, so the fix is covered by regression tests.
- **A fresh queryset per request.** The first version used a module-level
  queryset; Django caches an evaluated queryset, so later requests served the
  first (empty) result. `_trade_queryset()` returns a new queryset each call, and
  `test_trades_are_listed_with_their_derived_state` locks in the fix.
- **Account lock, not a silent reassignment.** Once executions exist the account
  field is disabled and the posted value ignored; the model's own validation
  remains the guard for non-form writes.
- **No deletion of trades.** The spec offers cancellation, and executions carry
  the history; a trade delete route would destroy imported provenance. There is
  no trade delete view.
- **Imported rows are read-only here even though imports do not exist yet.** The
  rule comes from Stage 0/1 ("imported records are append-only"), and enforcing
  it now means Stage 6 cannot accidentally inherit an editable path.
- **`ModelForm` for executions, plain forms for the composed trade forms.** The
  execution form maps one-to-one onto a model; planned and executed trade forms
  span a trade plus one execution, so they are `Form`s and the view splits the
  cleaned data by field name. `split_trade_fields` is public and unit-tested.
- **No filters, search or pagination.** Stage 11 owns filtering, Stage 12 the UX
  pass; the list is deliberately plain.
- **No JavaScript.** Defaults, validation and confirmation are server-rendered
  forms and POST links, consistent with the minimal-JS constraint.

---

## 4. Tests

`manage.py test` → **Ran 238 tests, OK** (165 from Stages 1–3 + 73 new).

Journaling services (18 tests):
- planned trade creation stores `PLANNED`/`MANUAL` with no executions; executed
  trade creation writes trade and entry together and defaults `planned_volume`;
  an invalid first execution writes neither row.
- an execution that would start with an exit is refused; a counter-direction
  entry is refused; an exit larger than the open position is refused; a valid
  partial exit and a full exit are accepted and derive the expected state.
- editing a manual execution updates it and re-derives the lifecycle; an edit
  that would invalidate the ledger is rolled back and the stored row is
  unchanged; imported executions are refused on edit and delete.
- deleting a manual execution works; deleting the entry that leaves an orphan
  exit is rolled back (the row still exists).
- review fields are written without touching lifecycle inputs; unknown fields are
  rejected; duplicate deal tickets are refused.

Forms (17 tests):
- planned form validity; active-only account/setup choices; an existing trade
  keeps its inactive account and setup selectable; account disabled only once
  executions exist; blank symbol; no active accounts.
- executed form validity, required price/volume, blank costs become zero,
  execution time default, trade/execution field split.
- execution form validity and zero-price rejection.
- review form exposes only review fields, saves values and leaves `created_at`
  untouched.

Views (38 tests):
- list: empty state, trades with derived state, journal navigation.
- planned create: form renders, valid POST creates `MANUAL`/`PLANNED`, invalid
  POST re-renders and writes nothing.
- executed create: first-execution section renders, valid POST creates both rows
  atomically, a missing planned volume is not invented from the fill, a supplied
  one is stored, invalid price writes no trade and no execution.
- detail: plan values, volumes, derived state, execution rows; an invalid ledger
  shows the reason; imported rows show "Append-only" with no edit link; unknown
  trade is 404.
- edit: prefilled form, plan update, account locked with executions and a crafted
  account change ignored while the rest of the form saves.
- review: saved and displayed, and the review page leaves the lifecycle alone.
- cancel: confirmation page, planned trade cancelled, the cancel page itself
  refused for a trade with executions, already-cancelled trade reported as such.
- execution create: defaults for flat, open and reversed positions, partial exit
  recorded, exit with no position refused, counter-direction entry refused,
  cancelled trade refused before the form is shown.
- execution edit: prefilled form, manual correction saved, imported execution
  redirected with a message.
- execution delete: confirmation page, manual row deleted, imported row refused,
  sequence-breaking delete refused with both rows intact.

---

## 5. Verification

```
manage.py test
  Ran 238 tests in 3.611s
  OK                                                      exit 0

manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0
```

Real-server smoke test (`runserver --noreload` on 127.0.0.1:8765, then HTTP
requests):

```
GET /                          302  (redirect to /accounts/)
GET /trades/                   200
GET /trades/new/planned/       200
GET /trades/new/executed/      200
GET /accounts/                 200
GET /setups/                   200
GET /static/css/app.css        200
```

The server was stopped afterwards; no process was left running. `db.sqlite3` is
untouched by the suite (tests use an in-memory database) and still has no
application rows.

Two defects found by the new tests were fixed in this stage: the cached
module-level queryset (empty journal after the first request) and the stale
prefetch cache that let invalid execution writes through. Both have regression
tests that fail on the previous code.

---

## 6. Outstanding issues

- Lists are unpaginated and unfiltered; filters/search arrive in Stages 11–12.
- There is no trade delete, by design; cancellation is the only way to retire a
  trade, and trades with executions cannot be cancelled.
- A planned trade's `planned_volume` is not re-derived when an executed trade's
  first execution is later edited. It stays the user's stated plan, which is the
  intended meaning, but the two can differ after a correction.
- Execution times are stored in UTC from a local datetime input; no per-trade
  time zone is shown yet. Stage 7 will reconcile broker time with account time
  zone settings.
- The review has no enforcement (no "review required" reminders or scoring);
  Stage 8 analytics and the Stage 12 UX pass own reporting.
- No attachments, tags, screenshots or trade events — Stage 5.
- Screens are reachable without login, consistent with the Stage 0 decision;
  Stage 14 re-audits access control.

---

## 7. Roadmap status

- Completed: Stage 0, Stage 1, Stage 2, Stage 3, Stage 4.
- Current stage: Stage 4 — COMPLETE.
- Next stage: **Stage 5 — Trade events and attachments**.
- Blockers: none. Awaiting explicit authorisation.

---

## 8. Authorization required

Stage 5 — Trade events and attachments has not been started.

Work stops here. Stage 5 requires explicit authorisation.

---

## 9. Stage 4 review addendum (2026-11-18)

A line-by-line review of the Stage 4 code against the skill's Stage 4 scope and
this report found five issues. All were fixed in the stage, and each fix has a
test.

1. **The add-execution page opened for cancelled trades.** The trade detail page
   hid the link, but the URL still rendered a form that could never save (the
   model refuses executions on a cancelled trade). The view now redirects with
   "A cancelled trade cannot receive executions." before showing the form.
2. **The cancel page opened for trades that cannot be cancelled.** A direct URL
   showed a confirmation page for a trade with executions, and "cancelled" a
   trade that was already cancelled with a success message. Both cases now
   redirect with an explanation, matching the service's own refusal.
3. **The suggested closing direction was wrong after a netting reversal.**
   `_execution_defaults` derived the exit direction from the planned direction,
   so a reversed position (short inside a `BUY` trade) was prefilled with `SELL`
   — a submission the engine rejects. It now derives the direction from the sign
   of the open position, so the default closes the position that actually
   exists.
4. **"Opened" was showing the wrong timestamp.** The list column and the detail
   subtitle labelled `join(created_at)` as "opened", but `created_at` is when the
   trade was journaled, which for a planned trade precedes any execution. Both
   now say "created".
5. **Two report claims were not backed by code.** `planned_volume` is *not*
   defaulted from the first fill (nor should it be — that would invent a plan),
   and the list shows the creation date, not the first execution time. The
   report's §1 and §4 now describe the actual behaviour, and the executed-trade
   test asserts that a missing planned volume stays `None` instead of passing
   incidentally on a supplied value.

Confirmed during the review and left as designed:

- Editing a trade's `direction` after executions is harmless to the ledger:
  `derive_position` reconciles entry/exit sequence, not plan direction, so no
  invalid state is created. It does relabel the episode, which Stage 0 allows
  ("journal fields remain editable at all times; only `account` freezes").
- `executed_at` may be set in the future; no stage defines a restriction, and
  Stage 7's import reconciliation is the natural place for a time rule.
- Manual executions support `IN`, `OUT` and `INOUT`; `OUT_BY` is available for
  broker-shaped data but needs no linked deal manually, matching the lifecycle's
  treatment of it as an exit.

Review verification:

```
manage.py test                   238 tests, OK              exit 0
manage.py check                  no issues (0 silenced)     exit 0
makemigrations --check --dry-run No changes detected        exit 0
```

Stage 4 remains COMPLETE. Stage 5 has not been started and still requires
explicit authorisation.
