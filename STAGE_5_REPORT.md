# TradeLedger — Stage 5 Report

**Trade events, notes and attachments.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 5 — Trade events and attachments |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §9, §13, §14, §16, §19 |
| Migrations | None added or changed || Next stage | Stage 7 — import preview, reconciliation and commit (requires authorisation) |

Stage 6 — MT5 import foundation is now in progress.
This stage adds the event and attachment workflows on top of the Stage 1 models and
the Stage 4 journaling layer; the models remain exactly as approved in Stage 0/1.

---

## 1. Completed

### Trade events (`/trades/<id>/events/add/`)

- Append-only journal records: stop-loss changes, take-profit changes,
  position-size changes, manual interventions, mistakes and free-form notes.
- Each event carries the event type, when it happened, previous and new values,
  mistake taxonomy (for mistake events) and a note.
- The value unit is derived from the event type, never chosen by the user:
  SL and TP changes are price events, position-size changes are volume events,
  interventions, mistakes and notes carry no numeric values.
- The service refuses a caller that tries to override the derived unit; the
  model's `clean()` remains the authority on the full matrix (required values,
  mistake taxonomy, stray fields, positivity).
- SL/TP changes are recorded manually only; no code infers them from broker
  executions (Stage 0 decision D12).
- Events are listed on the trade detail page in occurrence order, with a
  change column (`previous → new`) shown only for price and volume events and
  the mistake taxonomy shown inline (`Mistake · Early exit`).

### Mistake recording

- Thirteen mistake types are available (oversized risk, no stop loss, moved
  stop loss, early exit, premature entry, chased entry, revenge trade, FOMO,
  off plan, ignored setup, poor risk/reward, news trade, other).
- A mistake event requires a taxonomy value; the taxonomy is refused on every
  other event type.
- Mistakes carry no numeric values.

### Notes

- A standalone `NOTE` event records free-form context that does not alter the
  execution ledger, alongside the plan and review notes already stored on the
  trade.
- Notes are chronological with the other events.

### Attachments (`/trades/<id>/attachments/add/`)

- One image at a time, grouped on the trade as BEFORE, DURING or AFTER.
- Uploads are validated by signature, not by the browser's MIME type: PNG,
  JPEG, GIF and WebP are detected from leading bytes; anything else is refused.
- The file is read once with a hard 10 MiB cap enforced before more than the
  limit is buffered; declared size is also checked.
- Empty files are rejected.
- The stored filename is a UUID with an extension taken from the detected type;
  no part of the user-supplied name reaches the storage path. The original
  name is kept only for display.
- A SHA-256 checksum and the detected content type and size are stored on the
  row.
- An optional caption describes what the image shows.
- Groups are rendered in BEFORE / DURING / AFTER order, each with a thumbnail
  link, caption, original filename and a delete link.

### Deletion safeguards (`/trades/<id>/attachments/<id>/delete/`)

- Attachment deletion is confirmed on a dedicated page and performed by POST.
- The row is deleted first; the file is removed only after the transaction
  commits, so a failed commit leaves both row and file intact.
- A file that is already missing is not an error: the database row is the
  record of truth.
- If the row is not written, the uploaded file is removed so no orphan is left.
- Events have no edit or delete routes: they are append-only.

### Journal interface additions

- `trade_detail.html` gained an Events panel and an Attachments panel, with
  empty states and links to add events and images.
- New templates: `event_form.html`, `attachment_form.html`,
  `attachment_delete.html`.
- CSS: attachment group, grid, card, preview and caption styles
  (`.attachment-*`).

---

## 2. Files created or modified

Created:

- `apps/journal/services/events.py`
- `apps/journal/services/attachments.py`
- `apps/journal/views_events.py`
- `templates/journal/event_form.html`
- `templates/journal/attachment_form.html`
- `templates/journal/attachment_delete.html`
- `apps/journal/tests/test_events.py`
- `apps/journal/tests/test_attachments.py`
- `STAGE_5_REPORT.md`

Modified:

- `apps/journal/services/__init__.py` — exports for event and attachment
  services.
- `apps/journal/forms.py` — `TradeEventForm`, `TradeAttachmentForm`, plus the
  `expected_value_unit` import.
- `apps/journal/views_trades.py` — detail context now includes `events` and
  `attachment_groups`.
- `apps/journal/urls_trades.py` — `event_create`, `attachment_create`,
  `attachment_delete` routes.
- `templates/journal/trade_detail.html` — Events and Attachments panels.
- `static/css/app.css` — attachment styles.
- `PROJECT_CONTRACT.md` — Stage 5 status and next action.

Unchanged: all models, all migrations, settings, requirements, admin, account,
setup, journaling, lifecycle and execution code.

---

## 3. Technical decisions

- **A service layer on top of the Stage 1 models.** `TradeEvent` and
  `TradeAttachment` already existed; Stage 5 adds the write services, forms,
  views and templates rather than changing the schema. No migration was needed.
- **The value unit is derived, not posted.** `expected_value_unit()` maps each
  event type to its unit, and `create_trade_event()` writes that unit. A caller
  that supplies a conflicting unit is rejected. The `TradeEventForm` sets the
  instance's unit in `clean()` so the posted form cannot override it, while the
  model's `clean()` still validates the full matrix.
- **Events are append-only.** There are no edit or delete routes and no service
  functions for them. History cannot be rewritten after the outcome is known.
- **Signature sniffing, not browser MIME.** `sniff_image_type()` checks magic
  bytes; `create_trade_attachment()` ignores `uploaded_file.content_type`
  entirely. A file named `chart.png` containing HTML is refused, and the
  detected type wins even when the browser claims otherwise.
- **Read once, with a cap.** `_read_upload()` enforces `MAX_ATTACHMENT_BYTES`
  (10 MiB) on both the declared size and the bytes actually read, so a
  misreported size cannot bypass the limit.
- **UUID filenames with detected extensions.** `attachment_upload_path()` builds
  `attachments/<uuid>.<ext>` from `content_type`, so user-supplied names and
  paths never reach the filesystem.
- **Row-first, file-after-commit deletion.** `delete_trade_attachment()` deletes
  the row inside a transaction and schedules the file removal with
  `transaction.on_commit`, tolerating an already-missing file. The row is the
  record of truth.
- **Orphan prevention on failed writes.** If `full_clean()` or `save()` fails
  after the file has been attached in memory, the file is deleted before the
  exception propagates.
- **`safe_original_filename()` for display only.** Directory components and
  non-printable characters are stripped and the result is truncated to 255
  characters; it is never used as a storage path.
- **Groups computed in the view.** `attachment_groups()` returns only non-empty
  stages in BEFORE / DURING / AFTER order, keeping the template simple and the
  ordering consistent with the model's stage semantics (alphabetical stage codes
  would put AFTER before BEFORE).
- **No Pillow and no image processing.** Thumbnails are the original image
  served with `loading="lazy"`; resizing is out of scope for V1.
- **No new JavaScript.** Forms, confirmation pages and server-rendered messages
  only, consistent with the minimal-JS constraint.

---

## 4. Tests

`manage.py test` → **Ran 278 tests, OK** (238 from Stages 1–4 + 40 new).

Trade event service (12 tests):

- price, take-profit and position-size events derive the correct unit;
- note carries no values;
- mistake requires a taxonomy value and records it;
- price change requires a new value and rejects non-positive values;
- note with a value is rejected;
- a conflicting unit is rejected;
- mistake type is refused on non-mistake events;
- unknown event type is rejected.

Trade event form (4 tests):

- valid price event derives the unit;
- note rejects numeric values;
- mistake needs a type;
- occurred_at defaults for a new form.

Trade event views (6 tests):

- form is available;
- valid POST records the event;
- invalid POST writes nothing;
- events are shown in occurrence order;
- mistake is shown with its taxonomy label;
- unknown trade is 404.

Attachment sniffing (2 tests):

- detects the four supported formats;
- rejects other content.

Attachment service (10 tests):

- PNG stored with detected type and checksum;
- all supported types accepted;
- detected type wins over the browser type;
- HTML disguised as PNG is rejected;
- user filename never reaches the storage path;
- oversized image rejected before storage;
- empty file rejected;
- invalid stage rejected;
- deletion removes row and file;
- deletion tolerates an already-missing file.

Attachment views (6 tests):

- upload form available;
- valid upload appears on the trade;
- disguised file refused with no file written;
- stages shown in order;
- delete page and deletion;
- unknown attachment is 404.

---

## 5. Verification

```
manage.py test
  Ran 278 tests in 4.770s
  OK                                                      exit 0

manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0
```

Real-server smoke test (`runserver` on 127.0.0.1:8768 with a throwaway
preview database, then HTTP requests and headless Chrome screenshots):

```
GET /trades/1/                       200
GET /trades/1/events/add/            200
GET /trades/1/attachments/add/       200
GET /trades/1/attachments/1/delete/  200
```

Screenshots captured for the trade detail (events and attachments panels),
event form and attachment form under `screenshots/stage5/`. The preview
database, settings module and media directory were deleted afterwards;
`db.sqlite3` is untouched by the suite (tests use an in-memory database) and
still has no application rows.

---

## 6. Outstanding issues

- Events are append-only: there is no edit or delete route, by design. A
  mistaken event must be corrected by recording a new one.
- Attachments are images only (PNG, JPEG, GIF, WebP); no other file types are
  stored.
- Attachment captions, stages and sort order cannot be edited after upload; the
  row is replaced by deleting and re-uploading.
- Images are served at their original size; there is no thumbnail generation
  (no Pillow, per the constraints).
- Lists remain unpaginated and unfiltered; filters and search arrive in
  Stages 11–12.
- Deletion removes the row first and schedules file removal on commit; a file
  removal that fails for a reason other than "already missing" is not retried.
  The database stays consistent either way.
- Screens are reachable without login, consistent with the Stage 0 decision;
  Stage 14 re-audits access control.
- No event or attachment analytics yet; Stage 9 owns behavioural analysis.

---

## 7. Roadmap status

- Completed: Stage 0, Stage 1, Stage 2, Stage 3, Stage 4, Stage 5.
- Current stage: Stage 5 — COMPLETE.
- Next stage: **Stage 6 — MT5 import foundation**.
- Blockers: none. Stage 6 needs a real MT5 CSV export for end-to-end
  verification of Stage 7, but its parser foundation can be built and tested
  against fixtures.

---

## 8. Authorization required

Stage 6 — MT5 import foundation has not been started.

Work stops here. Stage 6 requires explicit authorisation.