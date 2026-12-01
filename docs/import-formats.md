# Supported import formats

TradeLedger parses two MetaTrader 5 history exports: **deals** and **orders**.
Deals can be grouped, previewed against the journal and committed atomically;
orders are inspection only and cannot be committed.

| | |
|---|---|
| File types | `.csv`, `.txt` |
| Maximum size | 2 MiB |
| Encodings | UTF-8 (with or without BOM), Windows-1252, Latin-1 |
| Separators | comma, semicolon, tab, pipe (detected per file) |
| Preamble | leading blank lines are ignored |

Export the history from MT5 (Account History → right-click → Report/Save as)
as a CSV/HTML-style spreadsheet export, or use an MQL5 export script. The format
is identified from the header row, not from the file extension. A deals file is
always treated as deals; it is never reinterpreted as orders.

## MT5 deals history export (`mt5_deals`, parser version `1.0.0`)

Required columns, matched case-insensitively and ignoring MT5 qualifiers such as
`Time:Date` or `Comment:Comment`:

| Column | Meaning |
|---|---|
| `Time` | Broker-local deal timestamp |
| `Deal` | Deal ticket; identifies the row |
| `Symbol` | Instrument, for example `EURUSD` |
| `Type` | `buy` or `sell` |
| `Direction` | `in`, `out`, `in/out`, `out by` |
| `Volume` | Positive lot size |
| `Price` | Positive execution price |

Optional: `Order` (order ticket), `Position` (position identifier),
`Commission`, `Swap`, `Profit`, `Balance`, `Comment`. Blank money fields are
treated as zero.

A file missing a required column is rejected with a message naming the missing
columns; no rows are staged.

### Values

- **Numbers** accept `.` or `,` decimals and thousands separators:
  `1,234.56`, `0,10` and `1.234,56` are understood. A value that cannot be
  parsed invalidates that row.
- **Volume and price** must be greater than zero.
- **Type** maps `buy` → BUY and `sell` → SELL. Other types such as `balance` are
  unsupported rows, so deposits are never invented as trades.
- **Direction** maps `in` → IN, `out` → OUT, `in/out`/`inout` → INOUT and
  `out by` → OUT_BY. Anything else is an unsupported row.
- **Timestamps** are interpreted in the account's broker timezone and stored in
  UTC. A fixed `broker_utc_offset_minutes` on the account overrides its
  `broker_timezone` name. An unresolvable timezone fails the file; a timestamp
  that does not exist because of a DST transition fails that row.
- **Out-by deals** are accepted with a warning, but a group containing one is
  rejected at preview: cross-position out-by closes are not auto-resolved.

### Staged fields

```
executed_at, symbol, deal_direction, entry_classification, volume, price,
commission, swap, profit, external_deal_ticket, external_order_ticket,
external_position_id, comment, broker_time
```

## MT5 orders history export (`mt5_orders`, parser version `1.0.0`)

Required: `Symbol`, `Type`, `Volume`, a time column (`Time`, `Open Time` or
`Setup Time`) and a ticket column (`Order` or `Ticket`). Optional: a requested
price (`Price`/`Open Price`), `S/L`, `T/P`, a done time (`Done Time`,
`Close Time` or a second `Time` column), an executed price (`Close Price` or a
second `Price` column), `State`/`Status` and `Comment`.

The exported orders report repeats column names. The first `Time` is the setup
time and the second is the done time; the first `Price` is the requested price
and the second is the executed price. Descriptive aliases are also accepted.

- **Type** maps market, limit, stop and stop-limit order types to
  `BUY`, `SELL`, `BUY_LIMIT`, `SELL_LIMIT`, `BUY_STOP`, `SELL_STOP`,
  `BUY_STOP_LIMIT` or `SELL_STOP_LIMIT`; unknown types are unsupported rows.
- Pending order types and cancelled/rejected states produce warnings. An order
  is never staged as an execution.
- `Price` may read `Market`; a zero or absent stop loss/take profit means unset.
  An unparseable number invalidates the row.
- Timestamps follow the same broker-timezone rules as deals.

### Staged fields

```
setup_time, done_time, symbol, order_type, deal_direction, volume,
requested_price, executed_price, stop_loss, take_profit, state,
external_order_ticket, comment
```

## What parsing reports

Rows that parse are counted and the first one is shown on the batch page. Rows
that cannot be parsed are counted as failed and never invented. Warnings (out-by
deals, pending or cancelled orders) are reported. Blank rows and repeated
tickets can be skipped when those options are enabled. The parsed sample
downloads as CSV in the parser's field order.

## Not supported yet

- Combined "orders & deals" exports, "positions" exports and manual trade CSVs.
  A combined export is rejected rather than half-read.
- Cross-position out-by closes, combined positions and partial re-imports that
  would leave an exit without its opening deal.
- Files with a report title/summary block above the header. Save the table with
  the header as the first non-empty row, or strip the preamble.
