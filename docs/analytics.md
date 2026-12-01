# Analytics calculations

Stage 9 provides read-only analytics services; Stage 10 presents them on the
dashboard and the analytics pages. Presentation never recalculates anything —
templates only format numbers the services produced.

Everything here is deterministic and computed on demand. No metric is cached or
stored. Each ambiguous metric carries a **sample size** and a **reason** when it
is unavailable.

## Services

| Module | Responsibility |
|---|---|
| `apps/analytics/services/financial.py` | Per-trade money values (Stage 8) |
| `apps/analytics/services/performance.py` | Closed-trade performance, drawdown, streaks, breakdowns |
| `apps/analytics/services/behaviour.py` | Plan adherence, mistakes, interventions and journal-field distributions |
| `apps/analytics/services/metrics.py` | Shared `Metric` value object and rate helper |

`load_trades(account=..., start=..., end=...)` returns the reporting queryset
with accounts, setups, executions and events prefetched. `start` / `end` filter
the trade's journal `created_at`; period grouping uses the trade's **last
execution time (UTC)** as its close time.

`load_trades(..., by="activity")` filters on the **activity date** instead: the
trade's last execution time (UTC), falling back to `created_at` when nothing has
been executed yet. The analytics pages use this basis so a date range matches
when trading actually happened, while the API default stays `created_at` for
compatibility. `DATE_BASES` lists the accepted values; any other value raises
`ValueError`.

## Performance sample

A trade contributes to financial performance only when:

- its execution sequence is valid, and
- its lifecycle state is `CLOSED`.

`PLANNED`, `CANCELLED`, open/partially exited and invalid trades are counted in
`Sample` but excluded from closed-trade metrics. The sample also reports
`closed_reversals`.

## Financial performance

All money uses the Stage 8 financial engine and therefore uses broker-reported
signs and `Decimal` arithmetic.

- **Net P&L** = sum of closed trades' net P&L.
- **Gross profit** = sum of positive **net** P&L trades.
- **Gross loss** = sum of negative **net** P&L trades (a negative number).
- **Profit factor** = `gross_profit / abs(gross_loss)`; unavailable when there are
  no losing trades.
- **Expectancy** = `net_pnl / closed_trade_count` on all valid closed trades,
  including breakeven trades. The count is the sample size.
- **Average win / average loss** = the corresponding gross total divided by the
  number of winning / losing closed trades.
- **Largest win / largest loss** = the largest positive / most negative net P&L.
- **Outcome counts** use the Stage 8 one-cent outcome.

## Drawdown

Closed trades are ordered chronologically by their last execution time (trade id
breaks ties). Starting from zero:

```
cumulative += trade.net_pnl
peak        = max(peak, cumulative)
drawdown    = max(drawdown, peak - cumulative)
```

Maximum drawdown is an absolute amount in the account currency. It is not a
percentage because no starting equity base is assumed.

## Streaks

Using the same chronological closed-trade order:

- a `WIN` extends the winning streak and resets the losing streak;
- a `LOSS` extends the losing streak and resets the winning streak;
- a `BREAKEVEN` resets both.

The report exposes the longest winning and losing streaks in the sample.

## Equity curve

`PerformanceReport.equity_curve` is the sequence of closed trades in the same
chronological order used for drawdown, each with its cumulative net P&L:

```
cumulative_n += trade.net_pnl
```

The final point therefore equals `overall.net_pnl`. Reversals are included,
because their realised P&L is part of performance. Only closed, valid trades
appear; planned and open trades contribute nothing. The curve is trade-level
rather than per-period so that no granularity is lost.

## Win rate and R metrics

**Win rate** is `wins / (wins + losses)` among **non-reversal** closed trades.
Breakeven trades are counted but are not in the denominator, so they never
dilute or inflate the rate. The denominator is the sample size.

**R metrics** use only non-reversal closed trades where the financial engine
produced a defined R (planned monetary risk present and positive):

- `average_r` = total R / number of trades with R;
- `total_r` = sum of those R values;
- `trades_with_r` and `trades_without_r` are reported.

## Reversal handling

Reversal episodes are excluded from:

- the win-rate denominator/sample,
- average and total R,
- the `by_direction` breakdown.

They remain in financial totals, gross profit/loss, profit factor, expectancy,
drawdown, streaks, duration, and the symbol/setup/timeframe/account/period
breakdowns, because their realised P&L belongs to overall performance.

`Sample.closed_reversals`, `DirectionalMetrics.excluded_reversals` and
`Breakdown.excluded_reversals` expose the count.

## Breakdowns

`PerformanceReport` contains breakdowns by symbol, setup, direction, timeframe,
account and period. Each group has the same metric structure as the overall
report.

- Setup groups use the setup name or `No setup`.
- Direction groups are `BUY` / `SELL` and exclude reversals.
- Period granularity is `month` by default; `day` and `week` are accepted.
  Month keys are `YYYY-MM`, day keys `YYYY-MM-DD`, week keys ISO `YYYY-Www`.
- Groups with no closed trades do not appear.

A single report refuses to mix account currencies
(`MixedCurrencyError`). `analyse_performance_by_currency()` returns one report per
currency instead of a blended total.

## Behaviour metrics

Behaviour is deliberately independent of profitability. A losing trade can have
perfect plan adherence; a winning trade can contain mistakes.

- **Planned trade**: any planned entry, stop, target, volume, monetary risk or
  risk percentage is recorded.
- **Plan adherence** = `plan_followed=True` / trades with a recorded
  `True`/`False`. Unrecorded (`None`) values are excluded from the denominator.
- **Setup usage** = trades with a setup / all supplied trades.
- **Setup adherence** = `plan_followed=True` / setup-linked trades with a
  recorded `True`/`False`.
- **Entry reasons**: count of trades with a non-empty free-text reason. The text
  is not categorised automatically.
- **Emotions, confidence, exit reasons**: distributions over the journal's
  structured fields.
- **Mistakes**: counts by `TradeEvent.MistakeType` from `MISTAKE` events. Each
  event is one count; multiple mistake events on one trade count separately.
  `OTHER` note count is reported separately.
- **Interventions**: counts of `SL_CHANGE`, `TP_CHANGE`,
  `POSITION_SIZE_CHANGE` and `INTERVENTION` events.
- **Premature entries, early exits, moved stops, oversized risk, off-plan**:
  counts of the corresponding mistake categories.

Behaviour also reports sample sizes for its rates and a reason when no recorded
value exists.

## API

```python
from apps.analytics.services.performance import (
    analyse_performance,
    analyse_performance_by_currency,
    load_trades,
)
from apps.analytics.services.behaviour import analyse_behaviour

report = analyse_performance(load_trades(account=account), period="month")
report.overall.net_pnl
report.directional.win_rate.value
report.directional.excluded_reversals
report.by_symbol.groups
report.by_period.groups

behaviour = analyse_behaviour(load_trades(account=account))
behaviour.plan_adherence.value
behaviour.mistake_counts
```

## Pages and presentation

| Path | Template | Content |
|---|---|---|
| `/` | `analytics/dashboard.html` | KPI tiles, equity curve, period bars, behaviour summary, recent activity |
| `/analytics/` | `analytics/analytics.html` | Equity curve, period performance, every breakdown, distance from plan |
| `/analytics/behaviour/` | `analytics/behaviour.html` | Plan adherence, distributions, mistakes and interventions |

All three accept the same query parameters through `AnalyticsFilterForm`:
`account`, `start`, `end` and `granularity` (`day`, `week`, `month`). Empty
parameters mean "all accounts" and "all time". `start` after `end` is rejected
with a form error and no report is calculated; the page keeps the submitted
values so the range can be corrected.

- Every currency gets its own section. A currency with no closed trades gets no
  performance section, so an all-zero table is never mistaken for a result.
- Charts are inline SVG generated in Python (`apps/analytics/charts.py`): bar
  geometry from the period groups, a polyline and area from the equity curve.
  Nothing is fetched at render time, so the pages work offline.
- Formatting lives in `apps/analytics/templatetags/analytics_ui.py`; an
  unavailable metric renders its reason instead of a zero.
- Sample sizes are shown next to rates, and process metrics stay visually
  separate from profitability.

## Deliberate limitations

- No statistical significance testing or confidence intervals; sample counts are
  shown so small samples are visible.
- Drawdown is absolute, not percentage; no starting equity assumption is made.
- Win rate excludes breakeven trades from the denominator, as documented above.
- Free-text entry reasons are counted, not classified.
- Reversal exclusion affects only the directional sample and direction
  breakdown; financial totals include reversals.
- No mixed-currency totals or currency conversion.
- No export, comparison across periods or drill-down from a chart group.
- Charts are plain SVG without interactivity, tooltips or zoom.
- No caches or stored aggregate tables.
