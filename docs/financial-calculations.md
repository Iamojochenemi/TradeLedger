# Financial calculations

Every derived money value in TradeLedger comes from
`apps/analytics/services/financial.py`. It is a read-only calculation layer: no
derived value is stored, cached or written to an execution. The same input always
produces the same output.

All money, price and volume arithmetic uses `Decimal`. No floats are used.

## Sign convention

Values are used exactly as recorded:

```
net_contribution = profit + commission + swap + fee
```

MT5 reports costs as negative numbers (for example `-0.50`), and manual entry uses
the same convention. Costs are never negated. A positive profit and a negative
commission therefore combine naturally.

## Volume decomposition

Volumes follow the lifecycle service (`apps/journal/services/lifecycle.py`) so
financial and lifecycle reports agree:

- `IN`: opens its full volume.
- `OUT` / `OUT_BY`: closes its full volume.
- `INOUT`: closes what is open, then opens the remainder in the opposite
  direction. If the dealt volume does not exceed the open position, it only
  reduces that position.

An `INOUT` deal's price applies to both portions. Its closing portion is included
in the exit VWAP and its opening portion in the entry VWAP. Its costs are split
between the two portions in proportion to their volume.

`entry_volume`, `exit_volume` and `open_volume` are taken from the lifecycle
position summary, so they match the derived trade state.

## Aggregation

For each trade:

```
gross_profit   = Σ execution.profit
commission     = Σ execution.commission
swap           = Σ execution.swap
fee            = Σ execution.fee
net_pnl        = gross_profit + commission + swap + fee
entry_volume   = Σ opened volume
exit_volume    = Σ closed volume
vwap_entry     = Σ(price × opened volume) / entry_volume
vwap_exit      = Σ(price × closed volume) / exit_volume
duration       = last_executed_at - first_executed_at
```

`vwap_entry` / `vwap_exit` are `None` when their volume is zero. `duration` is
`None` when there are no executions. Execution timestamps are ordered
chronologically, with the row id as the tie-breaker.

## Realised P&L

Broker profit is authoritative and is never split or duplicated.

- **Closed trade**: `realised_pnl = net_pnl`. Every recorded cost belongs to
  closed volume, so the two totals must agree.
- **No exits yet**: `realised_pnl = 0`.
- **Partially exited**: broker profit is already realised, so realised P&L is
  the reported profit plus the costs attributable to closed volume:

  ```
  entry_cost_allocation = entry_side_costs × (exit_volume / entry_volume)
  realised_costs        = exit_side_costs + entry_cost_allocation
  realised_pnl          = gross_profit + realised_costs
  ```

  Entry-side costs are costs on opening volume; exit-side costs are costs on
  closing volume (including the closing portion of an `INOUT`). This is an
  explicit, deterministic allocation of costs, not of broker profit. It is
  exposed as `realised_costs` so the number can be checked.
- **Invalid sequence**: `realised_pnl` is `None`. An unreconcilable execution
  ledger is never given a financial value.

## Outcome

Outcome is defined only for a closed trade; open and partially exited trades have
no outcome yet. This avoids calling an open position a loss merely because entry
commission has already been charged, while still applying the approved Stage 0
formula (`WIN` if `net_pnl > 0`, `LOSS` if `net_pnl < 0`):

```
quantised = net_pnl.quantize(0.01)
WIN        > 0
LOSS       < 0
BREAKEVEN  = 0
```

Tolerance is exactly one cent in the account currency. There is no wider
"near breakeven" band. When the outcome is `None`, `outcome_reason` explains why.

## R-multiple

`r_multiple = net_pnl / planned_risk_amount` only when:

- the trade is closed and its execution sequence is valid, and
- `planned_risk_amount` is recorded and greater than zero.

The denominator is always the **initial planned monetary risk**. Actual realised
loss, open volume or an arbitrary value is never substituted. When R cannot be
produced, `r_multiple` is `None` and `r_multiple_reason` states which condition
failed.

R-multiple is not calculated for open trades because their net P&L includes only
recorded costs, not an unrealised move.

## Planned reward-to-risk

```
planned_rr = |planned_take_profit - planned_entry| / |planned_entry - planned_stop_loss|
```

Available when all three planned values exist and entry differs from stop. It is
a property of the plan, so it does not require a closed trade. Missing values
produce `None` with a reason.

## Reversal economics

A reversal is derived by the lifecycle service (signed volume crosses zero), not
stored. The financial layer:

- keeps every broker deal and its reported profit exactly once;
- decomposes the `INOUT` volume for VWAP and cost allocation;
- reports the trade's full broker net P&L and realised P&L;
- does **not** persist or fabricate a synthetic profit split.

Directional analytics are expected to exclude reversal episodes by default while
total financial performance includes their realised P&L (Stage 9 rule). The
financial result exposes `is_reversal` for that filtering.

## Invalid sequences

A sequence that the lifecycle rejects (for example an exit with no open position,
an exit larger than the position, or an unexpected sign flip) is returned with:

- `state = INVALID`
- `invalid_reason` set
- `realised_pnl = None`
- `outcome = None`, `r_multiple = None`

Aggregate net totals for invalid trades are not included in financial summaries.

## Currency

Each trade reports its account's `account_currency`. Summaries are grouped by
currency and returned as a mapping; currencies are never blended and no exchange
rate is invented. Cross-currency comparison requires validated conversion data
that this stage does not have.

## Summaries

`summarise_financials()` groups valid trade results by currency and reports:

- trade and lifecycle state counts;
- gross profit, commission, swap, fee, net P&L and realised P&L;
- invalid trade count;
- reversal count;
- trades with and without a defined R.

Financial totals include valid trades only. State counts include every supplied
trade, so invalid ledger rows remain visible instead of disappearing.

## API

```python
from apps.analytics.services.financial import (
    calculate_execution_net,
    calculate_trade_financials,
    summarise_financials,
)

result = calculate_trade_financials(trade)
result.net_pnl
result.realised_pnl
result.outcome             # None unless closed
result.r_multiple          # None unless closed with planned risk
result.state               # lifecycle state

by_currency = summarise_financials(results)
```

`calculate_trade_financials(trade, executions=...)` accepts rows the caller has
already loaded. Every row must belong to that trade, and no row may be supplied
twice.

## Deliberate limitations

- No mark-to-market valuation: an open position has no unrealised P&L because no
  current price is stored. Only recorded costs are known.
- Partial-exit realised P&L allocates entry-side costs by closed volume; broker
  profit itself is never allocated.
- Outcome and R are not produced for partially exited trades.
- Planned risk and planned reward-to-risk use the current planned fields; there is
  no historical plan-version record.
- No currency conversion.
- No caching or stored derived fields.
