# TradeLedger — Stage 9 Report

**Analytics engine.**

| | |
|---|---|
| Date | 2026-11-19 |
| Stage | Stage 9 — analytics engine |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §12 and Stage 9, `STAGE_0_REPORT.md` §6 |
| Migrations | None — read-only services, no stored aggregates |
| Next stage | Stage 10 — dashboard and analytics UI (requires authorisation) |

Stage 9 adds deterministic performance and behavioural analytics. It is
read-only, has no charts or pages, and stores nothing. Stage 10 owns the
dashboard and presentation.

---

## 1. Completed

### Shared metric type (`metrics.py`)

- Every calculated metric can carry a value, a sample size and a reason when the
  value is unavailable.
- Rates use one shared helper so a zero denominator always produces an explained
  absence rather than a divide-by-zero or a fake zero.

### Performance (`performance.py`)

- `load_trades(account, start, end)` reporting queryset with account/setup,
  executions and events prefetched.
- Sample counts: total trades, closed, open/partially exited, planned, cancelled,
  invalid, and closed reversals.
- **Financial metrics:** net P&L, gross profit, gross loss, profit factor,
  expectancy, average win, average loss, largest win and largest loss.
- **Drawdown:** maximum peak-to-trough decline of chronological cumulative net
  P&L.
- **Streaks:** longest winning and losing runs; breakeven resets both.
- **Duration:** average closed-trade duration.
- **Win rate:** wins / (wins + losses) on non-reversal closed trades, with the
  denominator as sample size.
- **R metrics:** average R, total R, and counts of trades with/without defined R,
  over non-reversal closed trades.
- **Breakdowns:** symbol, setup, direction, timeframe, account and period.
  Period supports day, ISO week and month; default is month.
- **Reversal handling:** reversals remain in financial totals and all
  non-direction breakdowns, but are excluded from win-rate/R and the direction
  breakdown. Counts are exposed in the sample, directional metrics and the
  direction breakdown.
- **Currency handling:** `analyse_performance()` raises `MixedCurrencyError`
  when currencies would be blended; `analyse_performance_by_currency()` returns
  one report per currency.

### Behaviour (`behaviour.py`)

- Plan adherence with recorded True/False denominator; unknown values excluded.
- Planned vs unplanned trades.
- Setup usage and setup-linked plan adherence.
- Entry-reason recording count.
- Distributions for entry emotions, confidence and exit reasons.
- Mistake counts by structured `MistakeType`; `OTHER` notes counted separately.
- Intervention counts for stop loss, take profit, position size and manual
  intervention.
- Convenience counts for premature entries, early exits, moved stops, oversized
  risk and off-plan mistakes.
- Behaviour is independent of profitability: a losing trade with good process
  still shows full plan adherence and no mistakes.

### Documentation and tests

- `docs/analytics.md` documents every formula, sample rule, reversal exclusion,
  currency rule, breakdown, behaviour definition and limitation. README links to
  it.
- 24 new tests:
  - performance: empty/single trade, outcomes, profit factors, drawdown order,
    streaks, reversal exclusion, R samples, lifecycle sample counts, all
    breakdowns, period granularities, currency refusal/grouping, account grouping
    and queryset filtering;
  - behaviour: empty rates, plan adherence, planned/unplanned, setup usage and
    adherence, journal-field counts, mistakes/interventions and process
    independence.

---

## 2. Calculation rules and interpretations

- **Gross profit / gross loss** are the sums of winning / losing **net** trade
  P&L, not the Stage 8 broker-profit field. This makes `net = gross_profit +
  gross_loss` and gives profit factor its standard meaning.
- **Win rate excludes breakeven trades from the denominator**; they remain
  visible in outcome counts. This avoids scratch trades diluting the rate.
- **Drawdown is absolute**, not a percentage: no starting equity base is assumed.
- **Streaks reset on breakeven.**
- **Reversal episodes** are excluded only from directional win-rate/R and the
  direction breakdown; financial totals include their realised results.
- **Period grouping** uses the last execution time as the close time; the query
  date filter uses `Trade.created_at`, documented on `load_trades`.
- **Currency** is never blended. The per-currency helper provides separate
  reports.
- **Free-text entry reasons** are counted, not classified.
- No statistical significance claims are made; samples are always exposed.

---

## 3. Verification

```
python manage.py check                         # no issues
python manage.py makemigrations --check        # No changes detected
python manage.py test apps.analytics           # 54 tests, OK
python manage.py test                          # 493 tests, OK
```

Stage 8 left 28 analytics tests and 467 suite tests; Stage 9 adds 26 tests, all
passing.

A post-completion audit hardened duplicate-execution validation for unsaved
rows and null/blank mistake notes, corrected stale README/URL/module
descriptions, and added regression tests for both input cases. A seeded smoke on
a throwaway database also exercised the analytics services and 25 main routes.

---

## 4. Known limitations

- No dashboard, charts, date controls or export; Stage 10 owns those.
- No statistical significance testing or confidence intervals.
- Drawdown is absolute, not percentage.
- Win rate excludes breakeven trades from the denominator by definition.
- Free-text entry reasons and reflections are not categorised.
- Period grouping requires an execution close time; trades without one cannot
  contribute to closed performance anyway.
- No caches, stored aggregates or materialised metrics.
- No mixed-currency performance total or currency conversion.

---

## 5. Roadmap status

- Completed: Stage 0 through Stage 9.
- Current stage: Stage 9 — COMPLETE.
- Next stage: **Stage 10 — dashboard and analytics UI** — not authorised, not
  started.
- Blockers: none code-side.

---

## 6. Authorization required

Work stops here. No Stage 10 scope has been started.
