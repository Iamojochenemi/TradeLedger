# TradeLedger — Stage 8 Report

**Financial calculation engine.**

| | |
|---|---|
| Date | 2026-11-19 |
| Stage | Stage 8 — financial calculation engine |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §10 and Stage 8, `STAGE_0_REPORT.md` §6 |
| Migrations | None — read-only services, no stored derived fields |
| Next stage | Stage 9 — analytics engine (requires authorisation) |

Stage 8 adds the single place where TradeLedger derives money values. It reads
persisted executions and planned risk, returns an immutable result object, and
writes nothing. No UI was added: dashboards and analytics screens belong to
Stages 9–11.

---

## 1. Completed

### Service (`apps/analytics/services/financial.py`)

- **Per-execution contribution**: `profit + commission + swap + fee`, using broker
  signs unchanged. MT5 costs are negative and are never negated.
- **Entry aggregation**: all opening volume, including the opening remainder of an
  `INOUT` deal, with volume-weighted entry price.
- **Exit aggregation**: all closing volume, including the closing portion of an
  `INOUT`, with volume-weighted exit price.
- **Partial entries and exits**: multiple fills at different prices/timestamps;
  chronological ordering with a deterministic tie-breaker.
- **Realised P&L**:
  - closed trade → equals net P&L;
  - no exits → zero;
  - partially exited → broker profit plus costs allocated to closed volume
    (entry-side costs apportioned by closed/entry volume; exit-side costs
    recognised in full);
  - invalid sequence → undefined.
- **Net P&L**: gross profit plus commission, swap and fee.
- **Outcome**: `WIN` / `LOSS` / `BREAKEVEN` with the approved one-cent
  quantisation, for closed trades.
- **R-multiple**: net P&L divided by the recorded **initial planned monetary
  risk**, only when the trade is closed and the risk is present and positive.
- **Planned RR**: from planned entry, stop and target, independent of closure.
- **Duration**: last execution minus first execution.
- **Reversal decomposition**: `INOUT` volume is split for VWAP and cost
  attribution; broker profit is kept once and never split or duplicated.
- **Lifecycle awareness**: state, open volume, reversal flag and invalid reason
  come from the existing lifecycle service; financial volumes match it.
- **Validation**: unsaved trades, executions belonging to another trade, and
  duplicated execution rows are rejected; invalid execution sequences are
  surfaced without producing outcome/R values.
- **Currency summaries**: `summarise_financials()` groups by account currency and
  never blends currencies; invalid trades are counted but excluded from financial
  totals.

### Calculation specification

`docs/financial-calculations.md` documents the exact formulas, sign convention,
volume decomposition, partial-exit cost allocation, outcome tolerance, R rules,
reversal behaviour, invalid-sequence handling, currency grouping, API and
limitations. README links to it.

### Tests

28 tests in `apps/analytics/tests/test_financial.py` cover:

- planned trade, single entry, multiple entries, short trades and volume
  weighting;
- partial exit realised P&L and entry-cost allocation, then final close;
- costs with broker sign convention (commission, swap, fee);
- one-cent win/loss/breakeven boundary;
- R with planned risk, missing risk, and open trade;
- planned RR present, missing and zero denominator;
- reversal decomposition, VWAPs, single-counted profit and `is_reversal`;
- in/out deal that only reduces (not a reversal);
- `OUT_BY` close;
- invalid sequence, foreign execution, duplicate execution input, unsaved trade;
- explicit unsorted executions, execution net helper, repeatability;
- currency-grouped summaries, invalid-trade exclusion, reversal count, empty
  summary;
- an integration test that commits a Stage 7 import and calculates the imported
  trade's financials.

---

## 2. Decisions and interpretations

These follow the approved definitions but resolve gaps explicitly; they are
recorded here for review.

1. **Outcome is only defined for closed trades.** The approved formula is applied
   unchanged within closed trades. An open position has only recorded costs, not
   a mark-to-market result, so calling it a WIN/LOSS would be inventing a value.
   `outcome_reason` explains the absence.
2. **R-multiple is only defined for closed trades.** Net P&L on an open trade
   contains costs only, so R would be meaningless. The denominator is always
   `planned_risk_amount`; realised loss is never substituted.
3. **Partial-exit realised P&L allocates costs, not profit.** Broker profit stays
   authoritative. Entry-side costs are apportioned by closed volume; the result
   exposes `realised_costs` so the allocation is inspectable.
4. **Invalid sequences are never valued.** State, reason and aggregates are
   visible, but realised P&L, outcome and R are `None`; summaries exclude invalid
   trades from financial totals while still counting them.
5. **No unrealised P&L.** No current price is stored, so open positions are not
   marked to market.
6. **Currencies are grouped, never converted.** A single blended cross-currency
   number is refused as required by Stage 0.

---

## 3. Verification

```
python manage.py check                         # no issues
python manage.py makemigrations --check        # No changes detected
python manage.py test apps.analytics           # 28 tests, OK
python manage.py test                          # 467 tests, OK
```

Stage 7 left 169 import tests and 439 suite tests; Stage 8 adds 28 tests, all
passing. There is no UI in this stage, so no browser walkthrough applies; the
service is exercised directly by the unit and edge-case suite.

---

## 4. Known limitations

- No mark-to-market/unrealised P&L for open positions.
- Outcome and R are undefined for partially exited trades; only realised P&L is
  reported for them.
- Partial-exit cost allocation is deterministic but is an accounting choice; it
  can make realised P&L differ from the full-trade net while a position is open.
- Planned risk and planned RR use the current planned fields; there is no
  historical plan-version record.
- No currency conversion or cross-currency totals.
- No calculation cache or stored derived fields, by design.
- No UI consumption yet: journal and import screens still do not display these
  values. Stage 9/10 will call this service.

---

## 5. Roadmap status

- Completed: Stage 0 through Stage 8.
- Current stage: Stage 8 — COMPLETE.
- Next stage: **Stage 9 — analytics engine** — not authorised, not started.
- Blockers: none code-side.

---

## 6. Authorization required

Work stops here. No Stage 9 scope has been started.
