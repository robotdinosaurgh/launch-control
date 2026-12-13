# Claude Code implementation plan

## Operating procedure
Use a separate repository from the game's. Copy this package into docs/spec/ and keep the private Phase I zip outside repository. Create CLAUDE.md from supplied template. Each session handles one bounded ticket: read spec and current code, inspect git status, propose plan and tests, wait for approval for destructive/schema/security changes, implement, run tests, review diff, document decisions, commit only with user approval. Fresh-context reviewer receives acceptance criteria and diff, not builder's conclusions. Never claim tests passed without actual command output. Keep handoff in docs/STATUS.md: ticket, commit, changes, commands/results, known defects, next ticket. Use worktrees only for independent tasks; migrations and shared contracts serialized. Do not let agents install arbitrary dependencies or access secrets without approval.

| Ticket | Build scope | Dependency | Acceptance / tests |
|---|---|---|---|
| LC-01 | Scaffold repo, locked toolchain, CI, dev scripts, health route | none | clean clone starts; lint/typecheck/unit smoke; offline production build after dependencies installed |
| LC-02 | SQLite models, migrations, app data paths, transactions, backup primitive | 01 | migration empty DB; FK isolation; backup restore; non-ASCII path |
| LC-03 | Loopback bootstrap, session/CSRF, origin/host, errors, logging | 02 | reject hostile origins/hosts, missing token, invalid project; no secrets in logs |
| LC-04 | Project CRUD, settings, navigation, accessible shell | 03 | two projects isolated, archive/export, keyboard navigation |
| LC-05 | Tasks, dependencies, subtasks, filters, board, acceptance | 04 | cycle/cross-project rejection, stale revision, completion waiver, board persistence |
| LC-06 | Milestones, monthly objectives, gate reviews, overview | 05 | gate evidence, month precision, pinned priorities, blocked tasks |
| LC-07 | Phase I importer preview/commit and Markdown resources | 06 | actual private fixture imports 67/9/19/5/8; rollback malformed; duplicate import safe |
| LC-08 | Calendar, recurrence, release-relative preview | 06 | DST, month-only dates, recurrence idempotence, actual launch anchor |
| LC-09 | Budget, receipts, allocations, scenario calculator | 04 | exact minor-unit arithmetic, exclusions/refunds, safe attachments |
| LC-10 | Assets, license evidence, risk register | 05,09 | unresolved license gate, risk scoring, linked tasks |
| LC-11 | Resource versions/search, decisions, weekly review | 07,09,10 | sanitized Markdown, immutable review snapshot, decision supersession |
| LC-12 | Marketing campaigns/posts, creators/outreach | 08,11 | multi-platform posts, AI policy, opt-out, no auto send |
| LC-13 | Playtests, issues, feedback manual workflow | 05,11 | observed vs reported, critical gate, raw preservation, dedup |
| LC-14 | Feedback themes, optional AI adapter | 13 | hostile prompt test, malformed output, excerpt validation, consent, no network offline |
| LC-15 | Analytics, release readiness, launch/support checklist | 08,10,13 | denominator validation, blockers, actual launch, support relative dates |
| LC-16 | Time tracking, optional GitHub read adapter | 05,03 | timer reload, overlap warning, token redaction, conflict preview |
| LC-17 | Portable export/import v2, backup/restore UI | 07,15 | full roundtrip, corrupt archive, path traversal, interrupted restore, newer version refusal |
| LC-18 | Accessibility, performance, security and packaging | 17 | clean Windows VM, keyboard/zoom, 10k tasks, offline, no private data |
| LC-19 | Public generic template, docs, license review, release | 18 | fresh user creates/imports project; notices, checksums, source tag, no private files |

Delivery gates: A (01–07) usable private roadmap; B (08–11) daily operating workspace; C (12–15) publishing/feedback; D (16–19) portability and public candidate. Build A/B first; optional integrations can be deferred without blocking core. Earlier estimates are not a commitment; re-estimate after LC-07. Public packaging is a separate quality gate, not merely a zip of dev source.

## Test matrix and release evidence
Unit: money, dates, status transitions, DAG, recurrence, metrics, risk score, import mapping, feedback schema. Integration: real temporary SQLite, migrations, project isolation, API revision conflicts, transaction rollback, backup/restore, attachment hashes. E2E Playwright: blank project, import, task completion, budget expense, weekly review, feedback-to-task, export and restore; keyboard-only critical paths. Security: malicious Markdown, archive traversal/bomb, hostile origin, CSRF, invalid Host, path injection, secret scanning, prompt injection, cross-project IDs. Reliability: kill process during transaction/import, disk full simulation, corrupt DB, missing attachment, port collision, upgrade from prior schema. Packaging: clean Windows user without dev tools, install/run/shutdown/restart/uninstall preserving data, offline, non-admin. Performance: seed synthetic 10k tasks/50k feedback; record timings and machine. CI runs lint/typecheck/unit/integration/e2e; Windows packaging smoke separate. Release checklist includes actual evidence paths, not unchecked assertions.

## First session prompt
Read docs/spec/01_Specification.md, 02_Data_and_Import.md, schema.sql and this plan. Implement LC-01 only. First inspect repository and environment; propose dependency versions and minimal folder structure. Explain startup/shutdown and production offline behavior. Do not implement database or UI features yet. Add automated smoke tests, README and STATUS.md. Run checks and report exact results and unresolved issues. Stop before commit until I approve.

## Review session prompt
Review ticket LC-XX against its acceptance criteria and specification. Inspect diff and tests independently. Prioritize data loss, cross-project leakage, security, correctness and regressions. Run relevant tests; distinguish observed failures from hypotheses. Do not change code unless requested. Return findings by severity with file/line and reproduction, then residual risks and recommended next ticket.
