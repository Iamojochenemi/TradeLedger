# TradeLedger — Stage 2 Report

**Core journal services and derived trade lifecycle.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 2 — Core journal services and lifecycle |
| Status | COMPLETE (verified, one defect fixed in re-audit) |
| Basis | `TRADELEDGER_SKILL.md` §6, §7, §9; `STAGE_0_REPORT.md` §5 |
| Migrations | None added or changed |
| Next stage | Stage 3 — Account and setup management (requires authorisation) |

No views, forms, templates, financial calculations, analytics or import code were
implemented. `requirements.txt` is unchanged.

---

## 1. Lifecycle rules implemented

`apps/journal/services/lifecycle.py` derives state from the trade's executions
plus its stored `PLANNED`/`CANCELLED` intent. Nothing is persisted.

Executions are always sorted by `(executed_at, id)` before derivation. Volume
semantics:

- `IN` opens `volume` exposure in its deal direction.
- `OUT` / `OUT_BY` close `volume` of the open exposure.
- `INOUT` closes `min(volume, |open|)` and opens the remainder in the opposite
  direction. This is how a netting reversal is represented without duplicating a
  broker deal.

Accounting: `entry_volume` is exposure opened (including an `INOUT` opening leg),
`exit_volume` is exposure closed, `open_volume = |net|`, and the invariant
`|net| == entry_volume - exit_volume` is checked. `is_reversal` is set when an
`INOUT` closes everything and reopens in the opposite direction.

| State | Rule |
|---|---|
| `INVALID` | A cancelled trade holds executions; or a sequence cannot be reconciled: exit with no open position, exit larger than the open position, entry opposed to the open position, `INOUT` with no open position, volumes that fail the invariant |
| `CANCELLED` | `status = CANCELLED` and no executions |
| `PLANNED` | No executions |
| `CLOSED` | Exits exist and `open_volume == 0` |
| `PARTIALLY_EXITED` | Exits exist and `open_volume > 0` |
| `FULLY_ENTERED` | No exits, `planned_volume` recorded, `entry_volume >= planned_volume` |
| `PARTIALLY_ENTERED` | No exits, `planned_volume` recorded, `entry_volume < planned_volume` |
| `OPEN` | No exits and no `planned_volume`, so entry completeness is unknown and not guessed |

`INVALID` carries a human-readable reason in `Lifecycle.reason`. It is never
reported as a valid state and must be surfaced by the import preview (Stage 7)
and trade detail (Stage 11).

---

## 2. Services implemented

`apps/journal/services/trades.py`

- `create_trade(*, account, symbol, direction, timeframe, **fields)` — validates
  with `full_clean()` inside a transaction, defaults to `PLANNED`/`MANUAL`.
- `update_trade(trade, **changes)` — whitelisted writable fields only, `ValueError`
  for anything else; `ValidationError` when a rule breaks, including changing the
  account of a trade that has executions.
- `cancel_trade(trade)` — refuses a trade with executions; idempotent for an
  already-cancelled trade.

`apps/journal/services/executions.py`

- `create_execution(...)` — derives the account from the trade, rejects a
  mismatched account before writing, derives `source` from `import_batch`,
  rejects contradictory provenance, rejects imported executions on a trade not
  marked imported, pre-checks the account-scoped deal ticket (whitespace
  normalised) and converts a duplicate into `DuplicateDealTicket`. The insert
  runs in `transaction.atomic()` and the `IntegrityError` handler sits outside
  it, so the unique index remains a working last line of defence.
- `validate_execution_account(trade, account)` — reusable guard for the import
  preview and commit in Stage 7.

`apps/journal/services/__init__.py` exports the public service surface.

---

## 3. Files created or modified

Created:
- `apps/journal/services/__init__.py`
- `apps/journal/services/lifecycle.py`
- `apps/journal/services/trades.py`
- `apps/journal/services/executions.py`
- `apps/journal/tests/factories.py`
- `apps/journal/tests/test_lifecycle.py`
- `apps/journal/tests/test_services.py`
- `STAGE_2_REPORT.md`

Modified:
- `PROJECT_CONTRACT.md` (stage status, next action)

Unchanged: all models, all migrations, settings, URLs, requirements, templates,
static, media. No migration was generated in this stage.

---

## 4. Tests

`manage.py test` → **Ran 115 tests, OK** (64 from Stage 1 + 51 new; 50 from the
first pass plus one added in the re-audit).

Lifecycle (25 tests in `test_lifecycle.py`):
- planned trade without executions; cancelled trade without executions;
  cancelled trade holding executions (built by bypassing the guard); single
  entry; short entry; first/last execution timestamps; chronological
  re-sorting of an unordered execution list; caller-supplied execution subset.
- entry below/equal/above planned volume, multiple entries summing to the
  planned volume, and no planned volume leaving the state `OPEN`.
- partial exit, full exit, multiple exits, `OUT_BY`.
- `INOUT` partial reversal (close and reopen) flagged as reversal, reversal then
  closed, and an `INOUT` that only reduces without flipping.
- invalid sequences: exit with no position, exit larger than the position, entry
  opposing the position, `INOUT` with no position.
- volume invariant `|net| == entry_volume - exit_volume`.

Services (26 tests in `test_services.py`):
- trade creation defaults, planned values, blank symbol, unknown field.
- journal field updates; account change allowed before executions and rejected
  after; unknown field rejection.
- cancellation of a planned trade, idempotent second cancel, refusal when
  executions exist.
- execution creation against the trade's account; mismatched account rejected
  with nothing written; helper return value; cancelled trade rejected; zero
  volume rejected; duplicate ticket rejected; duplicate detection normalises
  whitespace; a duplicate that races past the pre-check still surfaces as
  `DuplicateDealTicket` from the unique index; same ticket allowed in another
  account; multiple blank tickets;
  manual-with-batch rejected; imported-without-batch rejected; imported on a
  manual trade rejected; imported execution with batch and ticket created;
  partial-exit sequence derives `PARTIALLY_EXITED`.

Development failures encountered and fixed properly:
- `NameError: Trade` in the execution service — missing import, fixed in the
  service.
- A lifecycle test asserted `INVALID` for a cancelled trade but had mutated the
  row with `QuerySet.update()` and passed a stale instance; the test now
  refreshes the instance rather than weakening the check.

---

## 5. Verification

```
manage.py test
  Ran 115 tests in 1.615s
  OK                                                      exit 0

manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0
```

Lifecycle derivation is service-only, so no database objects were added and the
`db.sqlite3` schema is unchanged from Stage 1.

---

## 6. Re-audit (verification pass)

An independent verification pass re-ran the checks and read the service code.
It found one defect, now fixed, and confirmed the rest of the report's claims
(test counts, no schema change, unchanged models/migrations).

**Defect: a raced duplicate deal ticket was masked.** `create_execution` caught
`IntegrityError` from `save()` *inside* the `transaction.atomic()` block and then
queried the account's tickets there. After an `IntegrityError` the transaction is
unusable until the savepoint is rolled back, so the handler raised
`TransactionManagementError` instead of `DuplicateDealTicket` — turning a
recognisable duplicate into an opaque database error. The pre-check normally
catches duplicates and `full_clean()` validates the unique constraint, so this
path only opens when another writer commits between the pre-check and the insert
(the Stage 7 import commit is exactly such a writer).

Fixed by hoisting the `IntegrityError` handler outside `transaction.atomic()`; the
fallback query now runs after the savepoint rollback. Regression test:
`test_duplicate_that_races_past_the_pre_check_raises_duplicate_ticket`, which
simulates the race by letting the pre-check miss and disabling constraint
validation, then asserting `DuplicateDealTicket` and a single stored row. It was
confirmed to fail against the previous structure with
`TransactionManagementError` before the fix.

Also strengthened: the account-change rejection test now asserts the database row
still points at the original account, not only that a `ValidationError` was
raised.

Observations left unchanged (behaviour is correct, noted for later stages):
- On a rejected `update_trade`, the caller's instance keeps the rejected values
  in memory while the database row is untouched. Stage 3 views must re-read or
  rebuild the object when re-rendering a failed form.
- `DuplicateDealTicket.__init__` takes an unused `account` argument; kept for
  symmetry with call sites.

Final verification after the fix: `manage.py test` → 115 tests, OK; `check` →
no issues; `makemigrations --check --dry-run` → no changes detected.

---

## 7. Known limitations

- Reversal detection is volume-based. It flags a flip through zero, not an MT5
  position-ID change; grouping reversal legs into one episode is Stage 7 work.
- An `OUT` larger than the open position is rejected as `INVALID` rather than
  treated as a reversal. If a real MT5 export encodes netting reversals that way,
  the Stage 7 preview must surface it explicitly (documented limitation for
  Stage 6/7).
- `create_execution` has no edit/delete counterpart; correcting or deleting a
  manual execution is Stage 4, and imported rows are append-only by policy.
- Currency immutability for accounts still depends on `full_clean()`; account
  write services arrive in Stage 3.
- No per-trade execution caching: `derive_lifecycle` queries executions per call.
  Adequate for local single-user data volumes; measured again in Stages 9–11.

---

## 8. Roadmap status

- Completed: Stage 0, Stage 1, Stage 2.
- Next: **Stage 3 — Account and setup management** (account CRUD/listing,
  activation, broker timezone configuration, currency safeguards, setup CRUD and
  activation, forms/views/templates, tests).
- Blockers: none. Awaiting explicit authorisation.
