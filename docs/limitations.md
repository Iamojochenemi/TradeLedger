# Known limitations

TradeLedger is a local, single-user V1. These limits are deliberate: each was
accepted rather than overlooked.

## Access and operation

- **No application login.** Any process or person that can reach the server on
  this machine can read and change the journal. Protection relies on the server
  binding to `127.0.0.1`, `ALLOWED_HOSTS`, the OS account and the router. The
  admin site has its own login; the journal does not.
- **Local HTTP only.** HTTPS settings (HSTS, SSL redirect, secure cookies) are
  off because there is no certificate. Do not expose the server to a network.
- **`DEBUG` defaults to on** with a development secret key unless
  `DJANGO_DEBUG`/`DJANGO_SECRET_KEY` are set. Debug pages can leak code and
  settings, so these defaults are safe only on your own machine.
- **Media needs `DEBUG`.** With `DEBUG=False`, Django stops serving `media/` and
  `static/`; screenshots and import links 404 until a web server or
  `collectstatic` is used.
- **SQLite, single writer.** Fine for one person; not designed for concurrent
  users or long-running imports alongside writes. `select_for_update` is a no-op
  on SQLite, so correctness relies on transactions and unique constraints.
- **No scheduling or background jobs.** Backups are manual. Nothing runs on a
  timer, and a long import blocks the request that runs it.

## Journal

- **No trade, account, setup or import-batch deletion.** Accounts and setups are
  deactivated; trades cannot be deleted at all, only cancelled before any
  execution exists. Corrections go through edits and new executions.
- **Imported executions are read-only** in the journal. They can only be changed
  by restoring a backup, so a wrong import must be reviewed before committing.
- **No trade duplication, templates or bulk editing.** Planned trades are created
  one at a time.
- **No plan history.** The planned entry, stop, target and risk fields hold their
  current values; there is no record of what the plan said before an edit.
- **One direction per trade.** Netting reversals are recorded as executions
  against the same trade rather than as a separate opposite trade.
- **Attachments are images only** (PNG, JPEG, GIF, WebP, 10 MiB). PDFs, broker
  statements and notes as files are not supported; use the event notes.
- **Uploads are validated by signature, not decoded.** A corrupt file with a
  valid image header is stored; it will not display.

## Imports

- **MT5 only.** The deals and orders history exports are supported. cTrader,
  TradingView, generic broker statements and manual CSV templates are not.
- **Orders exports are inspection-only.** They cannot be committed.
- **One timeframe per import**, chosen at commit, because MT5 deals do not carry
  one.
- **2 MiB per file**, header on the first non-empty row, no report preamble.
- **No cross-position out-by handling**, combined positions, or partial
  re-imports that would leave an exit without its opening deal.
- **Duplicates are detected by deal ticket within an account**, not by file hash.
  Re-importing the same file is safe; editing tickets in the export is not.

## Financial and analytics

- **No mark-to-market.** An open position has no unrealised P&L because no
  current price is stored.
- **No currency conversion and no mixed-currency totals.** Each account reports
  in its own currency.
- **Outcome and R are not produced for partially closed trades.**
- **Drawdown is absolute, not a percentage**, and no starting-equity assumption
  is made beyond the recorded initial balance.
- **No statistical testing, confidence intervals, exports or period comparison.**
  Sample counts are shown so small samples are visible.
- **Charts are static SVG**: no tooltips, zoom, drill-down or client-side
  filtering.
- **Free-text fields are counted, not classified.** Entry reasons and notes are
  grouped by exact text, so spelling variations split a group.
- **Nothing derived is stored or cached**, so every report is recomputed on each
  request. That stays fast at personal scale but is not a data-warehouse design.

## Backup and recovery

- **Manual snapshots only**, with no retention policy; old snapshots are deleted
  by hand.
- **No encryption and no off-site copy.** A snapshot on the same disk does not
  survive disk failure.
- **Checksums, not signatures.** Someone who rewrites a file and its manifest
  together produces a snapshot that verifies.
- **Restore assumes the server is stopped.** It cannot detect a running server.
- **Restore is atomic for the database but not across the media copy.** An
  interruption can leave media partly restored; the `pre-restore-*` snapshot is
  the recovery path.
- **Attachments and import files only.** Only those two media trees are
  restored; other files under `media/` are left alone.
- **Restoring a snapshot from a newer version is unsupported.** For an older
  snapshot, run `migrate` afterwards.

## Security and maintenance

- **No logging beyond the console**, no error monitoring and no log rotation.
- **No rate limiting** (relevant only to admin login, since there is no other
  login).
- **No automated dependency advisory scanning.** `pip check` covers consistency;
  the environment is offline.
- **No CSRF token rotation on login** because there is no login; CSRF protection
  itself is active on every form.
- **Sample CSV downloads are unescaped** and open as data in a spreadsheet; a
  crafted cell could be interpreted as a formula if you open it in Excel.

## Out of scope for V1

Broker APIs, live prices, cloud sync, multi-user accounts, mobile apps, REST or
GraphQL APIs, automated strategy analysis, AI services, exports and review
reports. These are not partially implemented: they do not exist in the codebase.
