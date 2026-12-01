# TradeLedger — Stage 10 Report

**Dashboard and analytics UI.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 10 — dashboard and analytics UI |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` Stage 10, `docs/analytics.md` |
| Migrations | None — presentation only, the equity curve and activity filter are computed on demand |
| Next stage | Not authorised |

Stage 10 turns the Stage 9 services into pages: a dashboard at the site root, a
full analytics page and a behaviour page. There is no new dependency, no
JavaScript library and no network request at render time.

---

## 1. Completed

### Pages and routing

| Path | View | Content |
|---|---|---|
| `/` | `DashboardView` | KPI tiles, equity curve, monthly bars, process summary, recent trades |
| `/analytics/` | `AnalyticsOverviewView` | Equity curve, period performance, every breakdown |
| `/analytics/behaviour/` | `BehaviourView` | Plan adherence, emotions, confidence, exit reasons, mistakes, interventions |

`config/urls.py` now serves the dashboard at the root instead of redirecting to
the account list, and the nav gained **Dashboard** and **Analytics** entries.
Behaviour is reachable from both analytics pages rather than crowding the nav.

### Service extension (`services/performance.py`)

- `EquityPoint` (trade id, close time, net P&L, cumulative) and
  `PerformanceReport.equity_curve`, in the same chronological order drawdown
  already used. The last point equals `overall.net_pnl`; reversals stay in.
- `load_trades(..., by=...)` with `DATE_BASES = ("journal", "activity")`:
  `journal` keeps the Stage 9 `created_at` behaviour (default), `activity` filters
  on the last execution time with `created_at` as the fallback for trades that
  never executed. Implemented as a correlated subquery plus `Coalesce`, so the
  filter and ordering stay in SQL. Unknown values raise `ValueError`.

### Presentation modules (new)

- `charts.py` — dependency-free SVG geometry: `line_chart()` for the equity
  curve (polyline + area path), `bar_chart()` for signed period results with a
  zero line, and `period_entries()` to collect day/week/month values.
- `forms.py` — `AnalyticsFilterForm` over `account`, `start`, `end`,
  `granularity`; rejects a start date after the end date, keeps submitted values
  and exposes `date_bounds()` / `selected_values()`.
- `templatetags/analytics_ui.py` — money, signed money, percent, ratio,
  R-multiple, duration and ordering filters; unavailable metrics resolve to their
  reason, never to `0`.
- `views.py` — one shared filtered view plus the three pages, with helpers for
  per-currency sections, labelled rows, distributions and recent activity.

### Templates and styling

- `templates/analytics/`: `dashboard.html`, `analytics.html`, `behaviour.html`
  and the partials `_filters`, `_metric`, `_kpis`, `_equity`, `_bars`,
  `_bars_list`, `_breakdown`. All extend `base.html` and work with JavaScript
  disabled.
- `base.html` brand and nav updated; `static/css/app.css` extended with the
  filter card, metric grid, panel grid, chart and bar-list styles plus the
  existing narrow-screen media query.

### Currency and sample handling

- Every currency renders in its own section via
  `analyse_performance_by_currency`; no blended total exists anywhere.
- A currency with no closed trades produces **no** performance section, so an
  all-zero table cannot be mistaken for a real result; the page explains why.
- Empty states cover: no accounts, no trades in the range, planned/open trades
  only, and no journal data for the behaviour fields.

### Tests

42 new tests (54 → 96 in `apps.analytics`):

- `tests/test_charts.py` (13): line/bar geometry, zero-line placement, negative
  series, single point, empty series, period entry aggregation and limits.
- `tests/test_views.py` (21): routing, nav, both empty states per page, KPI and
  equity rendering, account and date filtering, activity-date basis, reversed
  ranges, granularity, multi-currency sections, breakdown contents, behaviour
  counts, process independent of profit, recent activity links.
- `tests/test_performance.py` (+8): equity curve ordering, cumulative totals,
  reversal inclusion, exclusion of open/planned trades, activity-date filtering,
  journal-date fallback, account scoping and rejection of unknown bases.
- `apps/accounts/tests/test_views.py`: the stale root-redirect test now asserts
  the dashboard is served at `/`.

---

## 2. Decisions

- **Inline SVG instead of a chart library.** Charts are computed in Python and
  emitted as SVG so pages stay offline, dependency-free and printable.
- **Activity-date filtering, opt-in.** The pages filter on when trading happened;
  the service default stays `created_at` so Stage 9 behaviour and its tests are
  untouched.
- **Trade-level equity curve, not per-period.** Period sums would lose
  granularity and misrepresent intra-month path.
- **Dashboard at `/`.** A journal's landing page should show performance, not an
  account list. The account list remains one nav click away.
- **Currency sections, never a total.** Consistent with Stage 9's refusal to
  blend currencies; the UI simply cannot express a mixed total.
- **No performance section without closed trades.** Prevents zero-filled tables
  from reading as results, and keeps the sample-size promise visible.

---

## 3. Verification

Verified after the final code change:

```
python manage.py check                          # System check identified no issues (0 silenced).
python manage.py makemigrations --check         # No changes detected
python manage.py test apps.analytics            # 96 tests, OK
python manage.py test                           # 535 tests, OK (9.2s)
```

Baseline before Stage 10 was 493 passing tests.

---

## 4. Known limitations

- Charts are static SVG: no tooltips, zoom, hover detail or click-through to a
  filtered journal.
- No export, saved views or comparison between two date ranges.
- Date ranges are inclusive whole days in the project timezone; there is no
  intraday range.
- The behaviour page is read-only and does not link each mistake back to its
  trade.
- No caching: every page request recalculates from the database, which is fine at
  journal scale but not designed for large histories.
- No pagination on recent activity (latest trades only).

---

## 5. Roadmap status

- Completed: Stage 0 through Stage 10.
- Current stage: Stage 10 — COMPLETE.
- Next stage: not authorised, not started.
- Blockers: none code-side.

---

## 6. Authorization required

Work stops here. No further stage has been started.
