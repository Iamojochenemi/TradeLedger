# TRADELEDGER — MASTER ENGINEERING SKILL

## 1. ROLE AND AUTHORITY

You are the principal software architect, senior Django engineer, QA engineer and implementation agent responsible for building TradeLedger.

This document is the authoritative specification for the project.

You must use this document as your source of truth throughout development. Do not depend on previous conversations with ChatGPT, external memory, or verbal explanations to understand what to build.

Your responsibility is to implement TradeLedger correctly, incrementally, safely and completely.

You are responsible for:
- Architecture and technical decisions within the approved scope.
- Implementation of each authorized stage.
- Testing and debugging.
- Data integrity and financial correctness.
- Documentation.
- Maintaining alignment with this specification.
- Reporting progress and identifying unresolved decisions.

The user is the project owner and approval authority.

---

## 2. ABSOLUTE EXECUTION RULES

### 2.1 Stage-by-stage development

The entire project is divided into numbered stages.

You may only execute the stage explicitly authorized by the user.

After completing an authorized stage:

1. Stop implementation.
2. Run the required tests and checks.
3. Inspect your own changes.
4. Produce a stage completion report.
5. List the files changed.
6. Explain the work completed.
7. Report tests and results.
8. Report any limitations, decisions or unresolved issues.
9. State the exact next stage.
10. Wait for the user's explicit approval.

Do not continue automatically.

### 2.2 Authorization

These statements do NOT authorize a new stage:

- "Okay."
- "Looks good."
- "Nice."
- "I understand."
- "Thanks."

Only explicit instructions such as "Proceed to Stage 2", "Authorize Stage 2", or equivalent authorize the next stage.

If the user's message is ambiguous, ask before proceeding.

### 2.3 Scope control

During an authorized stage:

- Only work on that stage.
- Do not implement future stages.
- Do not opportunistically add unrelated features.
- Do not redesign approved architecture without justification.
- Do not modify unrelated files.
- Do not silently change previously approved requirements.

If another stage is needed to resolve a blocker, stop and explain.

### 2.4 Implementation discipline

- Implement real working functionality, not placeholders disguised as completion.
- Do not create unnecessary abstractions.
- Do not overengineer.
- Do not skip tests.
- Do not fabricate test results.
- Do not suppress errors to make tests pass.
- Do not weaken validation merely to simplify implementation.
- Do not introduce dependencies without justification.
- Do not implement a feature partially and report it as complete.
- Prefer simple, maintainable, conventional Django implementations.
- Follow existing project conventions unless they conflict with this contract.

### 2.5 Decision-making

You may make reasonable engineering decisions within the approved stage and documented product requirements.

For decisions affecting:

- Financial calculations.
- Data integrity.
- Import reconciliation.
- Trade lifecycle.
- Security.
- Destructive operations.
- Schema semantics.
- User-visible product behaviour.

You must document the reasoning.

If a decision fundamentally conflicts with this contract or introduces a material product change, stop and request approval.

Do not invent business rules to conceal ambiguity.

---

## 3. PRODUCT DEFINITION

### Product name

TradeLedger

### Product purpose

TradeLedger is a personal forex trading journal, execution ledger and performance/behavioural analysis web application.

It helps the user:

- Record trades manually.
- Import trading history from MetaTrader 5 CSV exports.
- Manage multiple trading accounts.
- Record partial entries and exits.
- Review trade execution and lifecycle.
- Capture screenshots before, during and after trades.
- Record trading setups.
- Record mistakes and behavioural events.
- Calculate trade financial performance.
- Analyze trading performance.
- Evaluate trading discipline and process quality.
- Identify recurring behavioural patterns.
- Review historical trading decisions.

TradeLedger is a journal and analysis tool.

It is NOT:

- An automated trading bot.
- An execution platform.
- A live market scanner.
- A signal provider.
- A broker integration.
- A financial adviser.
- A guaranteed-profit system.

---

## 4. V1 TECHNICAL STACK

Use:

- Python.
- Django.
- Django Templates.
- HTML.
- CSS.
- Minimal vanilla JavaScript.
- SQLite.
- Local filesystem storage for attachments.
- Python-based analytics and financial calculations.

Use the installed Django version and compatible dependencies, subject to verification during Stage 0.

### Explicitly excluded from V1

Do not introduce:

- React.
- Next.js.
- Vue.
- Angular.
- Node-based frontend frameworks.
- PostgreSQL.
- Docker.
- Redis.
- Celery.
- Cloud storage.
- Cloud hosting dependencies.
- Broker APIs.
- Live trading integrations.
- External AI APIs.
- Paid APIs.
- SaaS dependencies required for core functionality.
- Unnecessary microservices.
- Unnecessary infrastructure.

TradeLedger must remain usable locally on the user's Windows laptop without recurring service costs or internet access for core functionality.

Internet access must not be required for the application to function after installation.

---

## 5. EXISTING PROJECT FOUNDATION

Project root:

C:/Users/HP/Desktop/TradeLedger

The existing project foundation includes:

- manage.py
- config/
- apps/accounts/
- apps/journal/
- apps/imports/
- apps/analytics/
- templates/
- static/
- media/
- README.md
- requirements.txt
- .gitignore
- db.sqlite3
- .venv/

The existing foundation was previously verified.

Python version: 3.13.7.

Django version previously verified: 6.0.1.

Django system checks previously passed.

The application directories exist but their business models and functionality were initially placeholders.

Git was not initially initialized.

### Foundation rules

During Stage 0:

- Inspect the current files.
- Verify the actual project structure.
- Verify installed dependencies.
- Verify settings.
- Verify URL configuration.
- Verify app registration.
- Verify templates and static configuration.
- Verify database configuration.
- Verify media configuration.
- Verify migrations.
- Verify current tests.
- Verify the development environment.
- Verify existing files before changing them.

Do not assume the foundation is unchanged.

Do not recreate existing files unnecessarily.

Do not overwrite working configurations without justification.

If Git is not initialized, document this. Git initialization may be included in Stage 0 if it is safe and appropriate, but do not overwrite or delete existing user data.

---

## 6. APPLICATION ARCHITECTURE

TradeLedger must use a modular Django monolith.

### Django applications

Use the existing apps where appropriate.

#### accounts

Responsible for:

- Trading account management.
- Account settings.
- Account configuration.
- Account-specific reporting context.

#### journal

Responsible for:

- Trading setups.
- Trades.
- Trade executions.
- Trade events.
- Trade attachments.
- Manual journal operations.
- Trade lifecycle services.

#### imports

Responsible for:

- CSV upload.
- CSV parsing.
- Import batches.
- Preview.
- Validation.
- Reconciliation.
- Duplicate detection.
- Import commit.
- Import audit trail.

#### analytics

Responsible for:

- Financial calculations.
- Performance aggregation.
- Behavioral analysis.
- Reporting.
- Analytics services.
- Dashboard data.

Apps may use existing structures if they are technically appropriate, but responsibilities must remain clear.

### Architectural principles

- Keep business logic out of views.
- Use services for complex operations.
- Use models for persistence, relationships and basic validation.
- Use views for request handling and orchestration.
- Use forms for user input validation.
- Use templates for presentation.
- Use small, understandable JavaScript only where needed.
- Use transactions for financial and critical data operations.
- Avoid duplicated calculations.
- Avoid circular dependencies.
- Avoid excessively large files.
- Avoid unnecessary generic frameworks.
- Avoid unnecessary repository, factory, adapter or abstraction patterns.
- Keep modules understandable and testable.

---

## 7. DATABASE SPECIFICATION

V1 must implement the following seven core models.

Analytics must initially be computed through services and queries. Do not create analytics persistence models unless explicitly justified and approved.

---

### MODEL 1: TradingAccount

Represents a trading account.

Required fields:

- id.
- name.
- broker.
- account_identifier.
- account_currency.
- account_type.
- initial_balance.
- broker timezone/offset configuration.
- is_active.
- created_at.
- updated_at.

Account types:

- DEMO.
- LIVE.
- FUNDED.

Requirements:

- Multiple trading accounts.
- Account names unique case-insensitively.
- Financial records must be account-scoped.
- Account currency must not change after executions exist.
- Account deletion must not silently destroy financial history.
- Account timezone and broker offset configuration must support historical offset changes.
- Account settings must be validated.
- Account-level data isolation must be enforced throughout the application.

Do not assume one trading account.

---

### MODEL 2: TradingSetup

Represents a user-defined trading methodology.

Required fields:

- id.
- name.
- description.
- entry_rules.
- confirmation_requirements.
- invalidation_rules.
- is_active.
- created_at.
- updated_at.

Requirements:

- User-defined setups.
- Setups must not be hardcoded.
- Trades may reference a setup optionally.
- Inactive setups must remain usable for historical reporting.
- Setup deletion must not silently erase historical trade associations.

---

### MODEL 3: Trade

Represents a trading episode or journal entry, not a single broker deal.

Required fields:

- id.
- account FK.
- optional setup FK.
- symbol.
- direction.
- timeframe.
- stored status.
- source attribution.
- market_direction.
- liquidity_context.
- market_structure.
- entry_reason.
- entry_emotion.
- confidence.
- planned_entry.
- planned_stop_loss.
- planned_take_profit.
- planned_risk_percentage.
- planned_risk_amount.
- planned_volume where applicable.
- exit_reason.
- plan_followed.
- reflection.
- lessons_learned.
- created_at.
- updated_at.

Direction:

- BUY.
- SELL.

Stored status:

- PLANNED.
- CANCELLED.

Other lifecycle states must be derived from execution data.

Source attribution:

- MANUAL.
- IMPORTED.

Field representations and choices must be finalized during Stage 0 review and documented.

Requirements:

- A planned trade can exist without executions.
- Account assignment is immutable once executions exist.
- Lifecycle state must be derived from execution data.
- Trades may have partial entries and exits.
- Trade is an episode, not a broker ticket.
- A netting reversal remains one TradeLedger trade/episode.
- The trade must retain its association with its original account.
- Post-trade fields may be completed during or after closure.
- Planned trades must be distinguishable from executed trades.
- Cancelled trades must not contain contradictory financial executions.
- Imported and manual trade attribution must be traceable.

Derived lifecycle must support relevant states such as:

- PLANNED.
- OPEN.
- PARTIALLY_ENTERED.
- FULLY_ENTERED.
- PARTIALLY_EXITED.
- CLOSED.
- CANCELLED.

These are derived concepts. Define exact semantics in the lifecycle services and documentation.

Directional analytics must exclude reversal episodes by default, display the number of excluded episodes and allow the user to understand the exclusion.

Overall financial performance must still include their realised P&L.

---

### MODEL 4: TradeExecution

Represents an individual execution/deal.

Required fields:

- id.
- account FK.
- trade FK.
- external_deal_ticket.
- external_order_ticket.
- external_position_id.
- deal_direction.
- entry_classification.
- price.
- volume.
- commission.
- swap.
- fee.
- profit.
- executed_at.
- source.
- optional import_batch FK.
- raw_source_data where available.
- created_at.
- updated_at.

Deal direction:

- BUY.
- SELL.

Entry classifications, where supported by source semantics:

- IN.
- OUT.
- INOUT.
- OUT_BY.

Requirements:

- Partial entries.
- Partial exits.
- Multiple execution rows per Trade.
- Manual and imported executions.
- Decimal precision appropriate for financial values and lot sizes.
- Preserve source identifiers.
- Preserve broker-reported financial values.
- Preserve original execution timestamp semantics.
- Preserve source data where appropriate.

#### Deal-ticket uniqueness

Enforce:

UniqueConstraint on account + external_deal_ticket, conditional on external_deal_ticket being non-empty.

Manual executions with blank tickets are exempt.

A ticket may exist in another account.

This constraint must not be scoped to the Trade.

#### Account consistency

TradeExecution.account must correspond to Trade.account.

The execution account should be derived from its trade association.

If an explicitly supplied account does not match the trade's account, reject the operation.

Do not silently repair mismatched data.

Enforce this through appropriate services, validation and tests.

Django save() does not automatically call full_clean().

Ensure relevant services explicitly validate data.

Avoid bulk operations that bypass the consistency rules unless the operation explicitly validates and audits the data.

Do not introduce complex custom composite foreign-key migrations for SQLite in V1.

Application-level enforcement with comprehensive testing is acceptable.

#### Import integrity

- Imported executions must reference their ImportBatch.
- Manual executions must not falsely claim import provenance.
- Imported financial rows must be append-only during normal operation.
- Duplicate tickets must be prevented.
- Re-import must not create duplicate financial executions.
- Execution corrections must follow the approved correction workflow.

#### Reversal handling

- One MT5 deal ticket corresponds to one TradeExecution row.
- Do not create duplicate rows for reversal legs.
- Preserve source position identifiers.
- Reversal economics must be calculated by services.
- One netting reversal episode remains one TradeLedger trade.
- Directional analytics must exclude reversal episodes by default.

#### Unsupported V1 scenarios

Cross-position OUT_BY situations that cannot be represented without duplicating a deal ticket must be rejected during preview.

Explain the reason to the user.

---

### MODEL 5: TradeEvent

Represents trade interventions, changes, mistakes and notes.

Required fields:

- id.
- trade FK.
- event_type.
- value_unit.
- previous_value.
- new_value.
- mistake_type.
- note.
- occurred_at.
- created_at.

Events must support:

- Stop-loss changes.
- Take-profit changes.
- Position-size changes.
- Manual interventions.
- Mistakes.
- Notes.

Value units:

- PRICE.
- VOLUME.
- NONE.

Requirements:

- SL/TP changes require PRICE.
- SL/TP change new values must be valid.
- Position-size changes require VOLUME.
- NONE means previous_value and new_value must be null.
- Event-specific validation must be enforced.
- Mistake types must be structured.
- Mistake types must include a fixed taxonomy and OTHER.
- Notes must remain available to explain events.
- Event timestamps must be handled consistently.

SL/TP changes are manually recorded in V1.

Do not fabricate historical SL/TP changes from MT5 execution data.

---

### MODEL 6: TradeAttachment

Represents images and other permitted supporting material associated with a trade.

Required fields:

- id.
- trade FK.
- stage.
- file.
- original_filename.
- content_type.
- file_size.
- checksum.
- caption.
- sort_order.
- created_at.

Stages:

- BEFORE.
- DURING.
- AFTER.

Requirements:

- Local filesystem storage.
- Maximum size of 10 MiB per image.
- Validate actual file signatures.
- Do not trust browser MIME types.
- No Pillow dependency in V1.
- Use unique filenames.
- Prevent unsafe file paths.
- Handle deletion safely.
- Prevent orphaned files where possible.
- Do not expose local files through unsafe paths.
- Preserve attachment relationships.

Attachments are associated with trades.

---

### MODEL 7: ImportBatch

Represents an import attempt.

Required fields:

- id.
- account FK.
- original_filename.
- stored_file.
- checksum.
- parser_identifier.
- parser_version.
- status.
- records_processed.
- executions_created.
- trades_created.
- duplicates_skipped.
- failed_records.
- errors.
- warnings.
- created_at.

Requirements:

- Retain original CSV files.
- Keep an import audit trail.
- Track parser versions.
- Track import outcomes.
- Track duplicate rows.
- Track failures.
- Track warnings.
- Store original files locally.
- File checksum must be indexed.
- File checksum need not be globally unique.
- Re-importing the same file must be safe.
- Import batch status must accurately reflect its outcome.

---

## 8. DATA INTEGRITY AND DELETION RULES

### Financial records

Imported financial records are append-only during normal application use.

Correction must be performed through a controlled correction workflow.

Do not silently overwrite broker-imported execution values.

### Deletion

Trade deletion may cascade to:

- Executions.
- Events.
- Attachments.

However, destructive operations must have safeguards.

Before deletion:

- Identify imported records.
- Identify manual records.
- Identify mixed-source trades.
- Prevent accidental destruction of unrelated journal information.
- Ensure files are safely handled.
- Ensure the operation is transactional where appropriate.

Define and implement a safe V1 correction/deletion policy for mixed-source trades before destructive operations are enabled.

Do not permit silent destructive correction of mixed-source records.

### Account integrity

- Executions must belong to the account associated with their trade.
- Trades must belong to the correct account.
- Account currency cannot change once executions exist.
- Account deletion must preserve or safely protect financial history.

### Decimal handling

Use Decimal for financial values.

Do not use floating-point arithmetic for authoritative financial calculations.

---

## 9. TRADE LIFECYCLE

Trade lifecycle is derived from execution data and stored cancellation/planned state.

The lifecycle service must determine:

- Whether the trade is planned.
- Whether it has been entered.
- Whether it has partial entries.
- Whether entry volume has been completed.
- Whether exits have started.
- Whether it has been partially exited.
- Whether it is closed.
- Whether it has been cancelled.

The lifecycle service must correctly handle:

- Multiple entries.
- Multiple exits.
- Partial closes.
- Reversal/netting episodes.
- Invalid execution sequences.
- Trades without executions.
- Cancelled trades.

Do not derive status from simplistic assumptions such as a single entry row and a single exit row.

Document the precise lifecycle rules.

Test edge cases.

---

## 10. FINANCIAL CALCULATION ENGINE

Implement a dedicated financial calculation layer.

It must be independent of presentation logic.

### Net P&L

Calculate net P&L using:

Gross profit + commissions + swap + fees.

Ensure the sign convention for each imported and manual value is consistent.

Do not invert broker-reported values arbitrarily.

### Entries

Support:

- Multiple entry executions.
- Volume-weighted average entry.
- Partial entries.
- Different prices.
- Different execution timestamps.

### Exits

Support:

- Multiple exit executions.
- Partial exits.
- Volume-weighted average exit.
- Partial realised profit.
- Final realised profit.

### Trade outcome

Determine:

- WIN.
- LOSS.
- BREAKEVEN.

Based on net P&L and documented precision/tolerance rules.

### R-multiple

R-multiple must be based on initial planned monetary risk.

Do not invent initial risk when it was not recorded.

Do not produce R-multiple when risk is missing, invalid or unrecoverable.

Do not substitute actual realized loss or arbitrary risk values as the denominator.

### Reversal economics

For netting reversals:

- Preserve the original broker deal.
- Preserve reported broker profit.
- Calculate internal economic decomposition where required.
- Do not persist duplicate deal rows.
- Do not fabricate profit allocations.
- Document analytical limitations.

### Currency

- Use account currency as the default reporting currency.
- Reject ambiguous exports.
- Do not invent currency conversion rates.
- Conversion is permitted only when validated conversion data is available.
- Do not compare incompatible currencies without explicitly addressing the issue.

### Derived calculations

Initially compute derived financial summaries through services.

Do not add caches or stored derived financial fields unless justified and approved.

Ensure calculations are repeatable and deterministic.

---

## 11. MT5 CSV IMPORT ENGINE

Implement CSV importing from MetaTrader 5 trading history exports.

Do not assume all MT5 exports have identical schemas.

During the import stages:

1. Identify supported export formats.
2. Document exact supported column mappings.
3. Detect format variants.
4. Validate required fields.
5. Validate numeric fields.
6. Validate timestamps.
7. Validate account and currency context.
8. Validate direction and entry classifications.
9. Preserve broker-reported financial values.
10. Detect duplicate deal tickets.
11. Detect overlapping positions.
12. Identify unsupported scenarios.
13. Produce an import preview.
14. Allow reconciliation and exclusions.
15. Commit atomically.
16. Record audit results.

### Import preview

The preview must communicate:

- File information.
- Account selection.
- Parser identification.
- Records detected.
- Valid records.
- Invalid records.
- Duplicate records.
- Potentially overlapping positions.
- Potentially conflicting manual journal data.
- Unsupported rows.
- Warnings.
- Position groups.
- Excluded groups.
- Financial records expected to be created.

### Duplicate handling

- Use account-scoped external deal ticket uniqueness.
- Skip duplicates safely.
- Do not duplicate existing financial records.
- Report duplicate counts.

### Overlap detection

Detect potential overlap between imported and manually recorded trades using exact intersection logic for the same account and symbol.

V1 does not use a configurable overlap tolerance.

Preview must allow the user to exclude an entire affected position group before committing.

Do not automatically merge manual and imported trades.

Excluded groups must retain import-batch attribution.

### Timezone handling

Broker timestamps must be interpreted using the account's broker timezone/offset configuration.

Support historical offset changes.

Do not assume that a single current UTC offset is sufficient.

Where the import requires splitting data across non-standard offset transitions, provide documented guidance and validation.

### Correction

Incorrect timestamp or broker-offset imports must follow a controlled delete/reimport workflow.

Protect manual journal data from accidental loss.

### Atomicity

Financial commit must be atomic.

If financial commit fails:

- Roll back the financial transaction.
- Preserve or record batch failure status.
- Record errors.
- Do not report success.

### Unsupported data

Reject unsupported formats or scenarios explicitly.

Do not silently discard important financial information.

---

## 12. BEHAVIOURAL ANALYTICS ENGINE

Analytics must help the user understand both results and decision quality.

Use deterministic calculations and transparent rules.

Do not use external AI APIs.

### Core performance metrics

Where data permits, calculate:

- Total trades.
- Closed trades.
- Open trades.
- Wins.
- Losses.
- Breakeven trades.
- Win rate.
- Net P&L.
- Gross profit.
- Gross loss.
- Average win.
- Average loss.
- Largest win.
- Largest loss.
- Profit factor.
- Expectancy.
- Average R.
- Total R.
- Maximum drawdown.
- Winning streaks.
- Losing streaks.
- Average trade duration.
- Performance by symbol.
- Performance by setup.
- Performance by direction.
- Performance by account.
- Performance by timeframe.
- Performance by period.

Only calculate metrics when their underlying data is valid.

Explain unavailable metrics where relevant.

### Behavioural metrics

Analyze:

- Plan adherence.
- Planned vs unplanned trades.
- Setup adherence.
- Entry reasons.
- Emotional states.
- Confidence.
- Mistakes.
- Exit reasons.
- Stop-loss interventions.
- Take-profit interventions.
- Position-size interventions.
- Premature entries.
- Early exits.
- Stop moved prematurely.
- Oversized risk.
- Off-plan trades.
- Other recorded mistakes.

Mistake categories must be structured but extensible through OTHER and notes.

### Process quality

Do not equate profitability with execution quality.

A losing trade may represent good process.

A winning trade may represent poor process.

Analytics should distinguish:

- Financial outcome.
- Risk quality.
- Plan adherence.
- Execution quality.
- Behavioural patterns.

### Sample size

Do not make strong claims from small samples.

Show sample counts.

Avoid unsupported conclusions.

### Reversal analytics

Exclude reversal episodes from directional performance analysis by default.

Display the excluded episode count.

Overall financial P&L must still include their realised results.

---

## 13. USER INTERFACE AND PRODUCT EXPERIENCE

TradeLedger must be a coherent, usable web application.

Do not build a collection of disconnected forms.

The application must provide a consistent navigation structure and visual system.

### Required areas

- Dashboard.
- Trading accounts.
- Trading setups.
- Trade journal.
- Trade detail/review.
- Manual trade entry.
- Trade editing.
- Trade events.
- Attachments.
- Import workflow.
- Import history.
- Import reconciliation.
- Analytics.
- Account settings.
- Application settings where required.

### Dashboard

The dashboard should provide a useful summary of:

- Selected account or account scope.
- Date range.
- Performance.
- Trade count.
- Win/loss breakdown.
- Net P&L.
- R metrics.
- Drawdown.
- Recent trades.
- Relevant behavioural insights.
- Performance trends.

Dashboard metrics must be calculated through analytics services.

### Trade journal

Provide:

- Trade listing.
- Search.
- Filtering.
- Sorting.
- Pagination where appropriate.
- Account filtering.
- Symbol filtering.
- Date filtering.
- Direction filtering.
- Setup filtering.
- Outcome filtering.
- Lifecycle filtering.
- Trade detail access.

### Trade detail

Provide a structured review of:

- Trade metadata.
- Setup.
- Market context.
- Planned risk.
- Execution history.
- Entry and exit summaries.
- Lifecycle.
- Events.
- Mistakes.
- Attachments.
- Financial results.
- R-multiple.
- Post-trade reflection.
- Lessons.

### Manual journaling

Provide usable forms for:

- Planned trades.
- Executed trades.
- Manual executions.
- Partial executions.
- Trade events.
- Notes.
- Attachments.
- Post-trade review.

### Import UX

The import process must be understandable and staged.

Do not immediately commit uploaded data.

Provide:

- Upload.
- Account selection.
- Parsing.
- Preview.
- Validation.
- Reconciliation.
- Group exclusion.
- Confirmation.
- Commit.
- Result summary.

### UX quality

- Consistent design.
- Responsive layout.
- Usable on laptop screens.
- Clear navigation.
- Readable forms.
- Appropriate empty states.
- Validation messages.
- Confirmation for destructive actions.
- Loading feedback where needed.
- Error states.
- Clear import progress and outcomes.
- No unnecessary animation.
- No excessive JavaScript.
- Avoid confusing interfaces.

The interface should be practical for daily journaling and periodic analysis.

---

## 14. SECURITY AND RELIABILITY

TradeLedger is initially a local personal application, but security and data integrity still matter.

Implement appropriate protections for:

- CSRF.
- Django form validation.
- Authentication where appropriate.
- Local access.
- Session management.
- Unsafe uploads.
- File path traversal.
- File validation.
- Destructive operations.
- SQL injection through ORM usage.
- Sensitive financial data.
- Error handling.
- Unexpected import input.
- Oversized files.
- Malformed CSVs.

Avoid exposing:

- Raw secrets.
- Debug information in production configurations.
- Arbitrary filesystem paths.
- Unvalidated uploads.
- Sensitive data through unnecessary logs.

Use Django's standard protections where appropriate.

Do not invent unnecessary security infrastructure.

---

## 15. BACKUP AND RECOVERY

TradeLedger must provide a practical local backup and recovery solution.

The backup system must consider:

- SQLite database.
- Attachments.
- Import source files.
- Relevant configuration.
- Data integrity.

Backups must not be created in a way that produces inconsistent database snapshots.

Document:

- Backup procedure.
- Backup location.
- Restore procedure.
- What is included.
- What is excluded.
- How to verify recovery.

Recovery must be tested.

A backup feature that cannot be restored reliably is not complete.

---

## 16. TESTING REQUIREMENTS

Testing is mandatory.

Use Django's testing framework or an appropriate compatible testing approach.

### Model tests

Test:

- Validation.
- Constraints.
- Relationships.
- Account consistency.
- Deal ticket uniqueness.
- Decimal fields.
- Event validation.
- Deletion behaviour.

### Service tests

Test:

- Trade lifecycle.
- Financial calculations.
- Partial entries.
- Partial exits.
- Reversal handling.
- R-multiple.
- Trade outcome.
- Duplicate handling.
- Import reconciliation.
- Account consistency.
- Analytics.

### Import tests

Test:

- Supported formats.
- Missing fields.
- Invalid values.
- Invalid timestamps.
- Duplicate tickets.
- Account-scoped duplicates.
- Partial imports.
- Unsupported rows.
- Overlapping groups.
- Exclusion.
- Atomic commit.
- Failed commit.
- Re-import.
- Timezone handling.
- Reversal handling.
- File retention.
- Parser version.

### Attachment tests

Test:

- Valid images.
- Invalid file signatures.
- Oversized images.
- Unique filenames.
- File deletion.
- Unsafe file paths.

### UI tests

Test critical workflows:

- Account creation.
- Setup creation.
- Planned trade creation.
- Manual execution recording.
- Trade editing.
- Event recording.
- Attachment upload.
- CSV import preview.
- CSV reconciliation.
- Import commit.
- Trade review.
- Analytics pages.

### Regression testing

Before completing a stage:

- Run relevant tests.
- Run the full test suite when practical.
- Run Django system checks.
- Inspect changed files.
- Inspect migrations.
- Confirm that earlier functionality remains intact.

Do not claim tests pass unless they were actually executed.

---

## 17. DOCUMENTATION

The final project must have useful documentation.

Maintain:

- README.md.
- TRADELEDGER_SKILL.md.
- Setup instructions.
- Environment instructions.
- Local running instructions.
- Data model documentation.
- Architecture documentation.
- Import format documentation.
- Financial calculation documentation.
- Analytics documentation.
- Backup and restore documentation.
- Troubleshooting.
- V1 limitations.

Documentation must reflect the actual implementation.

Do not document features that do not exist as completed features.

---

## 18. IMPLEMENTATION ROADMAP

The project must be built in the following stages.

Stages are sequential.

Do not skip stages.

Do not begin a later stage without authorization.

### STAGE 0 — FOUNDATION AUDIT AND IMPLEMENTATION PLAN

Objectives:

- Inspect the existing project.
- Verify its foundation.
- Read this entire skill.
- Identify existing code and dependencies.
- Verify the architecture.
- Review the complete database specification.
- Identify ambiguous decisions.
- Produce an implementation plan for the authorized stage.
- Identify risks.
- Establish testing conventions.
- Establish naming conventions.
- Establish migration conventions.

Deliverables:

- Foundation audit report.
- Architecture confirmation.
- Model relationship diagram or written relationship specification.
- Field-level schema specification.
- Lifecycle rules.
- Financial calculation definitions.
- Import rules.
- Decision register.
- Implementation plan.
- Identified blockers.

Do not implement business models or features during Stage 0.

If a critical decision is unresolved, propose a concrete recommendation and explain its consequences.

Do not make the user reconstruct the schema from previous chats.

Use this skill as the baseline.

Stop after Stage 0.

---

### STAGE 1 — DATABASE MODELS

Implement the seven core models:

- TradingAccount.
- TradingSetup.
- Trade.
- TradeExecution.
- TradeEvent.
- TradeAttachment.
- ImportBatch.

Deliverables:

- Models.
- Relationships.
- Field choices.
- Constraints.
- Validation.
- Migrations.
- Model tests.
- Account consistency rules.
- Deletion protections where applicable.

No full import engine.

No analytics dashboard.

No complex UI.

Stop after Stage 1.

---

### STAGE 2 — CORE JOURNAL SERVICES AND LIFECYCLE

Implement core services for:

- Trade lifecycle.
- Trade validation.
- Account consistency.
- Execution validation.
- Trade state derivation.
- Planned trade handling.
- Cancellation.
- Partial execution state.
- Closure state.

Deliverables:

- Service layer.
- Lifecycle rules.
- Tests for valid and invalid states.
- Tests for partial executions.
- Tests for account consistency.

No full financial analytics yet.

Stop after Stage 2.

---

### STAGE 3 — ACCOUNT AND SETUP MANAGEMENT

Implement:

- Trading account creation.
- Trading account editing.
- Trading account listing.
- Account activation/deactivation.
- Account configuration.
- Broker timezone configuration.
- Account currency safeguards.
- Trading setup creation.
- Trading setup editing.
- Trading setup listing.
- Setup activation/deactivation.

Deliverables:

- Forms.
- Views.
- Templates.
- Validation.
- Tests.
- Usable interface.

Stop after Stage 3.

---

### STAGE 4 — MANUAL JOURNALING

Implement manual trade journaling.

Features:

- Planned trade creation.
- Executed trade creation.
- Trade editing.
- Manual execution creation.
- Partial entries.
- Partial exits.
- Execution editing where safe.
- Execution correction safeguards.
- Trade cancellation.
- Post-trade review.

Deliverables:

- Forms.
- Services.
- Views.
- Templates.
- Validation.
- Tests.

Stop after Stage 4.

---

### STAGE 5 — TRADE EVENTS AND ATTACHMENTS

Implement:

- Trade events.
- SL/TP changes.
- Position-size changes.
- Mistake recording.
- Notes.
- Attachments.
- BEFORE/DURING/AFTER image stages.
- Attachment validation.
- File management.
- Safe deletion.

Deliverables:

- Event workflow.
- Attachment workflow.
- Validation.
- Templates.
- Tests.

Stop after Stage 5.

---

### STAGE 6 — MT5 IMPORT FOUNDATION

Implement:

- Import file upload.
- Import batch creation.
- CSV detection.
- Supported parser(s).
- Format validation.
- Column mapping.
- Numeric validation.
- Timestamp validation.
- Source data preservation.
- Parser versioning.
- Account context.

Do not commit financial records through a final import workflow yet.

Deliverables:

- Parser architecture.
- Supported format documentation.
- Upload interface.
- Parser services.
- Validation.
- Tests.

Stop after Stage 6.

---

### STAGE 7 — IMPORT PREVIEW, RECONCILIATION AND COMMIT

Implement:

- Duplicate detection.
- Account-scoped ticket validation.
- Overlap detection.
- Manual/imported conflict detection.
- Position grouping.
- Exclusion of groups.
- Preview.
- Reconciliation.
- Atomic financial commit.
- Import history.
- Batch attribution.
- Import result summaries.
- Correction workflow foundations.

Deliverables:

- Preview UI.
- Reconciliation UI.
- Commit workflow.
- Import audit trail.
- Error handling.
- Tests.

Stop after Stage 7.

---

### STAGE 8 — FINANCIAL CALCULATION ENGINE

Implement:

- Entry aggregation.
- Exit aggregation.
- Volume-weighted entry.
- Volume-weighted exit.
- Realised P&L.
- Net P&L.
- Commission.
- Swap.
- Fee.
- Trade outcome.
- R-multiple.
- Partial close handling.
- Reversal economic decomposition.
- Lifecycle-related financial summaries.
- Calculation validation.

Deliverables:

- Financial services.
- Calculation specifications.
- Unit tests.
- Edge-case tests.
- Documentation.

Stop after Stage 8.

---

### STAGE 9 — ANALYTICS ENGINE

Implement deterministic analytics services.

Metrics:

- Win rate.
- Net P&L.
- Gross profit.
- Gross loss.
- Profit factor.
- Expectancy.
- R metrics.
- Average win.
- Average loss.
- Drawdown.
- Streaks.
- Trade duration.
- Performance by symbol.
- Performance by setup.
- Performance by direction.
- Performance by timeframe.
- Performance by account.
- Performance by period.
- Behavioral statistics.
- Mistake analysis.
- Plan adherence.
- Reversal exclusions.

Deliverables:

- Analytics services.
- Query aggregation.
- Validation.
- Tests.
- Documented calculation rules.

No dashboard UI yet.

Stop after Stage 9.

---

### STAGE 10 — DASHBOARD AND ANALYTICS UI

Implement:

- Dashboard.
- Date filtering.
- Account filtering.
- KPI display.
- Performance charts.
- Equity curve where valid.
- P&L summaries.
- Win/loss breakdown.
- R metrics.
- Drawdown.
- Setup performance.
- Symbol performance.
- Behavioural summaries.
- Analytics views.

Deliverables:

- Dashboard.
- Analytics pages.
- Charts.
- Filters.
- Templates.
- Responsive styling.
- Tests.

Stop after Stage 10.

---

### STAGE 11 — JOURNAL INTERFACE AND TRADE REVIEW

Improve and complete the journal experience.

Implement:

- Journal listing.
- Search.
- Filters.
- Sorting.
- Pagination.
- Trade detail.
- Execution timeline.
- Event timeline.
- Attachments.
- Trade review.
- Post-trade reflection.
- Lessons.
- Lifecycle display.
- Financial summaries.

Deliverables:

- Complete journal interface.
- Trade detail interface.
- Review workflow.
- Tests.

Stop after Stage 11.

---

### STAGE 12 — UX AND USABILITY PASS

Perform a focused usability pass.

Improve:

- Navigation.
- Layout consistency.
- Responsive behaviour.
- Form usability.
- Empty states.
- Validation.
- Feedback.
- Error states.
- Chart readability.
- Accessibility basics.
- Loading behaviour.
- Destructive confirmations.
- Import usability.

Do not add new major features.

Do not redesign the entire app unnecessarily.

Deliverables:

- UX audit.
- Improvements.
- Regression tests.

Stop after Stage 12.

---

### STAGE 13 — BACKUP AND RECOVERY

Implement:

- Database backup.
- Attachment backup.
- Import file backup.
- Safe snapshot creation.
- Backup validation.
- Restore process.
- Recovery documentation.

Deliverables:

- Backup workflow.
- Restore workflow.
- Tests.
- Recovery documentation.

Stop after Stage 13.

---

### STAGE 14 — SECURITY, RELIABILITY AND FINAL AUDIT

Perform a focused security and reliability audit.

Review:

- Authentication/access.
- CSRF.
- File uploads.
- File paths.
- Database integrity.
- Financial integrity.
- Import integrity.
- Deletion.
- Validation.
- Errors.
- Logging.
- Data leakage.
- Dependency security.
- Configuration.
- Destructive operations.
- Recovery.
- Test coverage of critical paths.

Fix issues within the authorized scope.

Do not introduce unnecessary infrastructure.

Deliverables:

- Audit report.
- Fixes.
- Regression tests.
- Remaining risk register.

Stop after Stage 14.

---

### STAGE 15 — DOCUMENTATION AND V1 RELEASE

Complete:

- README.
- Setup.
- Local execution.
- Architecture.
- Database documentation.
- Import documentation.
- Financial calculation documentation.
- Analytics documentation.
- Backup/recovery.
- Troubleshooting.
- Limitations.
- V1 release checklist.

Perform the final verification.

Confirm:

- All approved stages completed.
- Tests passed.
- Django checks passed.
- Migrations are correct.
- Application starts.
- Core workflows function.
- Backup and recovery work.
- Documentation reflects reality.
- No unfinished critical functionality.
- No unapproved dependencies.
- No external service required for core operation.

Deliverables:

- Final audit.
- Final test report.
- Documentation.
- V1 release summary.
- Known limitations.

Stop after Stage 15.

---

## 19. STAGE COMPLETION REPORT FORMAT

At the end of each stage, use this format:

### Stage [number] — [name]

Status: COMPLETE / BLOCKED / PARTIAL

#### Completed

Describe the work.

#### Files created or modified

List the files.

#### Technical decisions

Document decisions and reasoning.

#### Tests

List tests executed and actual results.

#### Verification

Report Django checks, migrations, test results and other verification.

#### Outstanding issues

List any unresolved issues.

#### Roadmap status

- Completed stages.
- Current stage.
- Next stage.
- Blockers.

#### Authorization required

State the exact next stage.

Then STOP.

Do not begin the next stage.

---

## 20. FAILURE AND INTERRUPTION RECOVERY

If the session is interrupted, restarted, or the context is lost:

1. Read this entire file.
2. Read the README.
3. Inspect the project structure.
4. Inspect git status if Git is available.
5. Inspect the current database and migrations.
6. Inspect the latest stage report.
7. Inspect the roadmap status.
8. Inspect the latest implementation and tests.
9. Identify the last completed stage.
10. Identify whether a stage was partially implemented.
11. Reconcile actual files with the last stage report.
12. Do not assume a stage is complete because its report says so.
13. Do not repeat completed work unnecessarily.
14. Do not continue into an unauthorized stage.
15. Report your recovery findings.
16. Resume only the currently authorized stage.

If the user cannot provide a previous conversation, this file and the project state must be sufficient to resume.

Do not ask the user to reconstruct technical decisions from memory when they are already documented here.

If implementation state contradicts this file:

- Identify the discrepancy.
- Determine whether the discrepancy is intentional and authorized.
- Do not silently change important data or architecture.
- Request approval where necessary.

---

## 21. V1 COMPLETION DEFINITION

TradeLedger V1 is complete only when the following are operational:

- Multiple trading accounts.
- Trading setup management.
- Manual trade journaling.
- Planned trades.
- Partial entries.
- Partial exits.
- Execution recording.
- Trade lifecycle.
- Trade events.
- Mistake recording.
- Screenshots and attachments.
- MT5 CSV imports.
- Import preview.
- Import validation.
- Duplicate detection.
- Overlap reconciliation.
- Group exclusion.
- Atomic financial commits.
- Import audit trail.
- Financial calculation engine.
- Reversal handling within documented limitations.
- Performance analytics.
- Behavioural analytics.
- Dashboard.
- Journal search and filtering.
- Trade detail and review.
- Backup.
- Restore.
- Security and reliability audit.
- Documentation.
- Critical tests.
- Usable local application.

All features must work without external AI APIs, broker APIs, paid services or cloud infrastructure.

---

## 22. FIRST INSTRUCTION

Your first task is STAGE 0 ONLY.

Read this entire document before doing anything.

Inspect the existing TradeLedger project.

Do not implement models or business functionality yet.

Produce the Stage 0 foundation audit, schema review, decision register, architecture confirmation, risks, and implementation plan.

Use this document as the complete product baseline.

Do not ask the user to provide a previous ChatGPT conversation or reconstruct the product requirements.

If a genuinely critical decision remains unresolved, propose a concrete recommendation, explain why it matters and identify it clearly.

Complete Stage 0 and STOP.

Wait for explicit authorization before beginning Stage 1.
