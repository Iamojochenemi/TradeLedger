# TradeLedger — Stage 12 Report

**UX and usability pass.**

| | |
|---|---|
| Date | 2026-11-20 |
| Stage | Stage 12 — UX and usability pass |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` Stage 12 |
| Migrations | None — templates, CSS, one small script and tests only |
| Next stage | Not authorised |

Stage 12 was an audit-led polish pass: find the places where the existing app is
hard to use or hard to operate with a keyboard/screen reader, and fix those. No
feature was added and no page was redesigned.

---

## 1. UX audit

The templates, CSS and rendered form markup for every route were reviewed
against a short manual accessibility checklist (landmarks, names, focus, error
association, colour-only meaning, table headers, empty states), with particular
attention to the existing 560 px and 720 px breakpoints.

### Problems found and fixed

| Area | Finding | Fix |
|---|---|---|
| Navigation | Keyboard users had to tab through six nav links on every page; no skip link. | `templates/base.html` starts with a skip link to `#main`; `<main>` is focusable (`tabindex="-1"`). |
| Navigation | The "current page" state existed only as a colour. | Every nav link now carries `aria-current="page"` when it is the active section, matching the existing `is-active` class. |
| Forms | Django emits `aria-describedby="id_x_helptext id_x_error"`, but the markup rendered help and errors with no ids — the attribute pointed at nothing. | Shared `templates/includes/form_field.html` renders `id="<field>_helptext"` and `id="<field>_error"`. |
| Forms | Two templates hand-rolled field markup and the rest used an older journal-specific partial; error rendering differed between them. | One partial is used by all forms (trade, executed trade, review, execution, event, attachment, setup, account, import upload). `templates/journal/_form_field.html` was removed. |
| Forms | Errors appeared only below the field; a long form gave no overview, and nothing linked back to the offending input. | `templates/includes/form_errors.html` renders one `role="alert"` summary listing non-field and field errors as links to each control, above the fields. |
| Forms | Required fields were not marked. | Required fields get a visible `*` (hidden from screen readers) and every form states what the marker means. |
| Forms | Analytics filter errors had no id, so `aria-describedby` again pointed at nothing. | Filter errors render as a list with `id="<field>_error"`. |
| Errors | Django's default 404/500 pages were plain text with no way back. | Styled `templates/404.html` (extends the base layout) and `templates/500.html` (standalone, because Django renders 500 without request context). |
| Charts | SVG charts had an `aria-label` only; the equity chart's caption never said where the curve ended, and the curve had no text alternative. | `<title>` and `<desc>` inside both chart SVGs, the equity caption now reads "from 0 to <value>" plus the range, and a `<details>` data table lists every closed trade behind the curve (id, close time, net, cumulative). |
| Contrast | All text pairs pass, but form control borders and the quiet button border were `#dfe4ea` (1.28:1) and the input focus ring was `#b9d4e8` (≈1.5:1), below the 3:1 needed for control boundaries and focus indicators. | Added `--line-strong: #7d8a98` (3.52:1 on white) for inputs, quiet buttons and the chart's zero baseline; the input focus ring is now `--accent` (6.84:1) at 2 px. |
| Layout | At ≤560 px the KPI grid, filter fields and form buttons stayed at desktop proportions. | Added a 560 px breakpoint: single-column KPI tiles, full-width filters and actions. |
| Focus | Link/button focus used the browser default while inputs had a custom ring; nav was hover-only. | Global `:focus-visible` outline for links, buttons, summaries and tabbable elements. |
| Destructive actions | The delete pages described the effect but not whether it could be reversed. | Attachment and execution deletion now say explicitly that the action cannot be undone. Import commit — which writes the whole batch — now warns that there is no undo and asks the reader to check the groups first. |
| Feedback | Submitting a form gave no sign of work in progress; a double click posted twice. | `static/js/app.js` (1.4 KB, no dependency) blocks the repeat submit, sets `aria-busy`, and shows "Working…" until the next page load. |
| Feedback | Flash messages were not announced. | The message list is `role="status"` with `aria-live="polite"`. |

### Checked and deliberately left alone

- **Empty states** already exist on every list (journal with and without
  filters, accounts, setups, imports, analytics) and each offers the next action.
- **Colour is never the only signal**: P&L cells carry a sign, pills carry text
  labels, bars are labelled with values underneath.
- **Tables** already use `scope="col"` and right-align numeric columns.
- **Import flow** already handles the no-account case, explains the 2 MiB limit,
  and separates preview from commit.
- **Loading behaviour** applies to form submissions only: the app has no async
  requests, so no skeleton/spinner machinery was added.

---

## 2. Changes

- `templates/base.html` — skip link, `aria-current`, `main#main`, message live
  region, `defer` script.
- `templates/includes/form_field.html`, `form_errors.html`,
  `form_required_note.html` — new shared form markup.
- `templates/journal/_form_field.html` — removed.
- `templates/journal/{trade_form,trade_review,execution_form,event_form,attachment_form}.html`,
  `templates/accounts/account_form.html`, `templates/journal/setup_form.html`,
  `templates/imports/upload.html` — use the shared partials and the error summary.
- `templates/journal/{attachment_delete,execution_delete}.html` — irreversibility
  wording.
- `templates/analytics/{_equity,_bars,_filters}.html` — chart `<title>`/`<desc>`,
  equity end value, filter error ids, and the equity data table.
- `templates/analytics/{dashboard,analytics}.html` — pass `report` to the equity
  include so it can render the data table.
- `apps/imports/templates/imports/preview.html` — pre-commit warning.
- `templates/404.html`, `templates/500.html` — new.
- `static/css/app.css` — skip link, focus-visible, required marker, error list,
  form summary, 560 px breakpoint, `--line-strong` borders and focus ring,
  chart data-table spacing.
- `static/js/app.js` — new, 1.4 KB; double-submit guard and busy state.
- `apps/journal/tests/test_ux.py` — 10 regression tests.

---

## 3. Decisions

- **No framework or accessibility library.** The checks are simple enough to do
  with native HTML; nothing new is loaded, so the app still works offline.
- **Server-rendered errors, client-rendered busy state.** Validation stays on the
  server; JavaScript only prevents a duplicate POST. With JavaScript disabled
  every form still submits and every error still renders.
- **Keep `is-active` alongside `aria-current`.** The class drives styling and is
  already relied on by tests; the attribute adds semantics without changing the
  visual design.
- **A duplicated 500 template.** Django renders the 500 handler without context
  processors, so it cannot use `{% url %}` or the messages framework. The page
  keeps the shared stylesheet and links to `/` instead of extending `base.html`.
- **No row headers in tables.** Adding `scope="row"` would mean marking a cell in
  each table as a header; worth doing, but it changes how tables read and belongs
  with a wider table pass rather than this one.
- **No skip link beyond the main landmark.** A single main region and one nav
  block do not justify a second skip target.
- **The equity table is collapsed by default.** A long journal would otherwise
  push the rest of the analysis off the page; `<details>` keeps the chart primary
  while giving screen-reader and keyboard users the exact numbers on demand.
- **Contrast changes are limited to boundaries and focus.** Body and label text
  already passed WCAG AA (lowest text pair is 5.04:1), so no colour values were
  changed beyond the two control-boundary tokens. Decorative table and panel
  rules keep the lighter `--line`.

---

## 4. Verification

Verified after the final code change:

```
python manage.py check                        # System check identified no issues (0 silenced).
python manage.py makemigrations --check       # No changes detected
python manage.py test apps.accounts           # 47 tests, OK
python manage.py test apps.journal            # 259 tests, OK
python manage.py test apps.imports            # 169 tests, OK
python manage.py test apps.analytics          # 97 tests, OK
python manage.py test                         # 572 tests, OK
```

The 10 new tests cover: skip link and main landmark, one `aria-current` per page
and the correct one, help text ids matching `aria-describedby`, linked error
summaries with field ids and `aria-invalid`, the custom 404 under
`DEBUG=False`, chart title/description/end value, the equity data table, and the
irreversible-delete wording with a danger button. No existing test was weakened;
the stage 11 suite passed unchanged before the new tests were added.

### Contrast audit

Computed WCAG 2.1 ratios for every text/background pair in the stylesheet, plus
control boundaries. All text passes AA: the lowest is muted text on the filter
background (5.04:1); muted on white is 5.46:1, accent links 6.84:1, positive
pills 5.61:1, danger pills 6.47:1, warning pills 5.31:1, white on the accent
button 6.84:1, white on the danger button 7.53:1. Two non-text failures were
fixed: control borders went from 1.28:1 to 3.52:1 and the input focus ring from
about 1.5:1 to 6.84:1.

### Browser check

A one-off stdlib CDP script drove headless Chrome 157 against a live `runserver`
and checked the things Django's test client cannot:

- Tab order starts at the skip link, then the brand, then the nav links.
- The skip link is off-screen until focused (top 12 px when focused), draws a
  2 px `rgb(31, 95, 139)` outline, and activating it moves focus to `MAIN#main`.
- Dispatching a submit on the account form shows "Working…", sets
  `aria-busy="true"` and `aria-disabled="true"`, blocks the second submit, and
  `pageshow` restores the label and removes both attributes.

The script is not kept in the repository (it needs a local Chrome and a running
server), so these checks are a recorded manual result rather than suite tests.

A live `runserver` pass on a clean database returned `200` for `/`, `/trades/`,
`/accounts/`, `/setups/`, `/imports/`, `/analytics/`, `/analytics/behaviour/`,
`/admin/login/`, `/static/css/app.css` and `/static/js/app.js`, and `404` for an
unknown path. The served dashboard contains the skip link, `aria-current`,
`main#main` and the script tag; the journal shows its empty state; the upload
page carries the required marker and the `id_file_helptext` anchor. The script
passes `node --check` (syntax only — the project does not depend on Node).

**Not verified by the suite:** the JavaScript busy state, focus order and focus
ring are covered by the one-off Chrome CDP check above rather than by
`manage.py test`; the contrast ratios come from a one-off script, not a test.

---

## 5. Known limitations

- `static/js/app.js`, focus order and contrast are checked by one-off scripts,
  not by the suite; the script is deliberately optional and fails open (a form
  still submits if it does not run).
- No automated accessibility audit (axe/Lighthouse) was possible offline; the
  review is a manual checklist plus computed ratios.
- Chart values are available as hover titles, as text under the period bars, and
  as a collapsed data table for the equity curve; the bar chart itself has no
  data table.
- Focus styling is applied at the element level; no custom focus treatment exists
  for the SVG charts, which are not interactive.
- The data table nested in the equity figure is a long list for a large history;
  it is collapsed, but it is not paginated.
- The 500 page duplicates the header/footer styling rather than sharing the base
  layout.
- No high-contrast or dark theme, and no reduced-motion handling (there are no
  animations to disable).
- Row headers (`scope="row"`) are still absent from data tables.

---

## 6. Roadmap status

- Completed: Stage 0 through Stage 12.
- Current stage: Stage 12 — COMPLETE.
- Next stage: not authorised, not started.
- Blockers: none code-side.

---

## 7. Authorization required

Work stops here. No further stage has been started.
