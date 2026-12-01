# TradeLedger — Stage 3 Report

**Account and setup management.**

| | |
|---|---|
| Date | 2026-11-18 |
| Stage | Stage 3 — Account and setup management |
| Status | COMPLETE |
| Basis | `TRADELEDGER_SKILL.md` §7 (Models 1–2), §13, §14, §16 |
| Migrations | None added or changed |
| Next stage | Stage 4 — Manual journaling (requires authorisation) |

No trade, execution, import, analytics or attachment code was added. The models
in `apps/accounts` and `apps/journal` are unchanged; this stage adds a UI layer
over rules that already existed.

---

## 1. What was implemented

### Trading accounts

- **Listing** (`/accounts/`) — every account with broker, login, currency, type,
  initial balance and active/inactive status. Inactive accounts stay listed: their
  trades and import history are still part of the journal.
- **Creation** (`/accounts/new/`) and **editing** (`/accounts/<id>/edit/`) —
  name, broker, account identifier, currency, account type, initial balance,
  broker time zone, optional fixed broker UTC offset, active flag.
- **Activation/deactivation** (`POST /accounts/<id>/toggle/`) — a deactivation,
  never a deletion. Trades, executions and imports reference the account with
  `PROTECT`, so history cannot disappear with the account.
- **Currency safeguards** — the currency is a fixed ISO-code dropdown, and the
  field is *disabled* once the account has executions, with a note explaining the
  lock. This is enforced in two independent places: the form ignores a posted
  value for a disabled field, and the model's `clean()` still refuses a change
  when executions exist.
- **Broker time configuration** — IANA time zone with a suggestion list
  (`<datalist>`, still free text so any valid zone is accepted), plus an optional
  fixed offset in minutes (−840…840) that overrides the name when set, as
  specified for historical offset changes.

### Trading setups

- **Listing** (`/setups/`) — name, description, last update and status.
- **Creation** and **editing** — name, description, entry rules, confirmation
  requirements, invalidation rules, active flag. All rule text is user-defined;
  no strategy is hardcoded.
- **Activation/deactivation** (`POST /setups/<id>/toggle/`) — inactive setups stay
  listed and keep their historical trade associations (`PROTECT`).

### Interface

- `templates/base.html` with a persistent header, Accounts/Setups navigation with
  an active state, flash messages, a content area and a footer.
- `static/css/app.css` — one small visual system: tables, status pills, buttons,
  form fields, error/help text, empty states, responsive table scroll. No
  framework, no animation, no JavaScript.
- Empty states for both lists with a direct action.
- `GET /` redirects to the account list.

---

## 2. Files created or modified

Created:
- `apps/accounts/forms.py`
- `apps/accounts/views.py`
- `apps/accounts/urls.py`
- `apps/journal/forms.py`
- `apps/journal/views.py`
- `apps/journal/urls.py`
- `apps/accounts/tests/test_forms.py`
- `apps/accounts/tests/test_views.py`
- `apps/journal/tests/test_setup_views.py`
- `templates/base.html`
- `templates/accounts/account_list.html`
- `templates/accounts/account_form.html`
- `templates/journal/setup_list.html`
- `templates/journal/setup_form.html`
- `static/css/app.css`
- `STAGE_3_REPORT.md`

Modified:
- `config/urls.py` — root redirect, `accounts/` and `setups/` includes.
- `PROJECT_CONTRACT.md` — stage status and next action.

Unchanged: all models, all migrations, settings, requirements, admin.

---

## 3. Technical decisions

- **No authentication layer.** Stage 0 recorded "no user-facing auth required in
  V1" for this local single-user application, and Stage 14 owns the
  authentication/access audit. Adding login now would invent product behaviour
  and a user-management surface that no approved stage defines.
- **Activation instead of deletion.** Both models use `PROTECT`; the spec requires
  that deletion must not silently destroy history. No delete route exists, so the
  only way to retire an account or setup is deactivation.
- **POST-only toggles with CSRF.** Activation changes state on click but is not a
  destructive action, so no confirmation dialog; `GET` returns 405 instead of
  mutating data.
- **Currency lock is visible, not just enforced.** Disabling the field shows the
  rule before submission, and the existing model validation remains the
  authoritative guard for any non-form write path.
- **Friendly duplicate-name errors.** The case-insensitive unique constraints are
  expression indexes, which Django reports as "Constraint
  `uniq_tradingaccount_name_ci` is violated". Both forms now check duplicates
  case-insensitively and return "An account/setup with this name already exists",
  while the database constraint remains the final defence against races.
- **Time zone as suggestions, not choices.** A closed dropdown would reject valid
  IANA zones; a plain text box would invite typos. A `datalist` gives the common
  broker zones while the model validator still rejects anything unresolvable.
- **No pagination, search or filters on these lists.** The spec places journal
  search/filtering in Stage 11 and the UX pass in Stage 12; account and setup
  counts are small by nature.
- **Function-based toggle views, class-based CRUD.** Minimal code, conventional
  Django, and the toggle is a single state change with no template of its own.
- **`timezone_options` supplied by a view mixin** rather than a custom template
  tag or a new settings constant: one small mixin, no new machinery.

---

## 4. Tests

`manage.py test` → **Ran 165 tests, OK** (115 from Stages 1–2 + 50 new).

Account forms (13 tests):
- valid creation; blank name; duplicate name case-insensitively; editing keeps its
  own name; unknown currency rejected; negative balance rejected; unknown time zone
  rejected; out-of-range offset rejected; a whole-hour offset accepted.
- currency editable without executions; currency locked with executions (field
  disabled and help text explains it); a crafted POST with a different currency is
  ignored; the currency list contains ISO codes only (`USD`, `EUR`, not `USDT`).

Account views (20 tests):
- `/` redirects to the account list; empty state; list shows active and inactive
  accounts; inactive accounts stay listed; navigation links present.
- create form renders with the time zone suggestion list; valid POST redirects and
  stores the account; invalid POST re-renders with the model's message; duplicate
  name shows the readable error and writes nothing.
- edit form is prefilled; valid POST updates; invalid POST keeps stored values;
  currency field disabled once executions exist; a locked account still saves when
  the browser omits the disabled field; crafted currency POST leaves the stored
  currency unchanged; unknown account is 404.
- toggle deactivates and reactivates; `GET` is 405 and changes nothing;
  deactivation keeps the account's trades and executions.

Setup forms and views (17 tests):
- valid creation; blank name; duplicate name case-insensitively; editing keeps its
  own name; rule fields optional.
- list empty state; setups and statuses listed; inactive setup listed with an
  Activate action.
- create form renders; valid POST stores rules; invalid POST re-renders; duplicate
  name shows the readable error.
- edit updates; invalid edit keeps stored values.
- toggle deactivates and reactivates; `GET` is 405; deactivation does not delete.

---

## 5. Verification

```
manage.py test
  Ran 165 tests in 2.067s
  OK                                                      exit 0

manage.py check
  System check identified no issues (0 silenced).          exit 0

manage.py makemigrations --check --dry-run
  No changes detected                                      exit 0
```

Real-server smoke test (`runserver --noreload`, then HTTP requests):

```
GET /                     302  (redirect to /accounts/)
GET /accounts/            200
GET /accounts/new/        200
GET /setups/              200
GET /setups/new/          200
GET /static/css/app.css   200
```

The server was stopped afterwards; no process was left running. `db.sqlite3` is
untouched by the test suite (tests use an in-memory database) and still has no
application rows.

---

## 6. Known limitations

- Lists are unpaginated and unfiltered; pagination/search arrive in Stages 11–12.
- There is no delete path for an account or setup by design; nothing in Stage 3
  authorises one, and `PROTECT` would refuse it while history exists.
- `initial_balance` remains editable after executions exist. The spec freezes the
  currency but says nothing about the balance; changing it moves the performance
  baseline that Stage 8 will compute against, so it is worth a deliberate decision
  before the analytics stages.
- The account form does not cross-check `broker_timezone` against
  `broker_utc_offset_minutes`; the two are independent settings, and the offset
  simply wins when present. Import handling in Stages 6–7 must apply that rule.
- Account/setup screens are reachable without login, consistent with the Stage 0
  decision and the local-only deployment; Stage 14 re-audits access control.
- No inline "create setup" from other screens yet; setups are created from their
  own page until the journal UI exists.

---

## 7. Roadmap status

- Completed: Stage 0, Stage 1, Stage 2, Stage 3.
- Current stage: Stage 3 — COMPLETE.
- Next stage: **Stage 4 — Manual journaling** (planned trade creation, executed
  trade creation, trade editing).
- Blockers: none. Awaiting explicit authorisation.
