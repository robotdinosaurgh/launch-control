# Gate A independent review: LC-01 to LC-07

**Date:** 2026-12-09
**Reviewer:** Claude Code, fresh context. No code, tests, docs or dependencies were changed; this file is the only output.
**Target:** `main` at `d72412e`. The checkout used was branch `ga-15-gate-a-review`. Its HEAD is `d72412e`, and its only uncommitted changes are `docs/STATUS.md` and the builder's draft review. `git diff --stat d72412e` showed no other differences.
**Baseline:** the brief and D-001 name `5a86c69` as the as-received baseline, but that commit does not exist in this repository (`fatal: invalid object name`). The root commit is `af2b0f7` ("Baseline: Gate A private alpha as received, plus technical review"), so the diff reviewed is `af2b0f7..d72412e`: 38 files, +9420/−246.
**Criteria used:** `CLAUDE.md`; spec 01, 02 and 03 plus `schema.sql`; the owner-approved or owner-decided entries in `DECISIONS.md` (D-001 to D-005, D-019, D-021, D-023, D-026); and the 2026-12-08 technical review (F1 to F18).
**Not read before the findings were final:** `docs/STATUS.md` and `docs/reviews/2026-12-09_GateA_acceptance_review.md`. §6 compares this review with the STATUS.md matrix afterwards.

**Verdict in one line:** Gate A can be **accepted with conditions**. There are no High findings. All 18 earlier findings are fixed or deliberately deferred, with three only partly fixed. Four Medium findings should be fixed or decided before Gate B starts.

---

## 1. Commands run and results

All commands ran from the repository root on Windows. Every data folder was a temporary one. `%LOCALAPPDATA%\LaunchControl` was not opened or read.

| # | Command | Result |
|---|---|---|
| 1 | `git rev-parse HEAD main`; `git status --short`; `git diff --stat d72412e -- . ':!docs/STATUS.md' ':!docs/reviews'` | Both are `d72412e…`. Only `docs/STATUS.md` (modified) and the draft review (untracked) differ, so the code under test is `d72412e`. |
| 2 | `$env:LC_DATA=<scratch>; .venv\Scripts\python.exe -m unittest discover -s tests -v` | **Ran 312 tests in 58.9 s, OK (skipped=1).** 311 passed. The skipped test is `test_app.Tests.test_import` ("Set LC_PHASE1_ZIP to private Phase I archive"), which is correct. All 13 `test_e2e` browser tests ran against installed Edge and passed (none skipped). The scratch `LC_DATA` folder was never created, so no test fell back to the default data path. |
| 3 | `uvx ruff@0.14.10 format --check --line-length 120 .` | `23 files already formatted`, exit 0 |
| 4 | `uvx ruff@0.14.10 check --select F .` | `All checks passed!`, exit 0 |
| 5 | `.venv\Scripts\python.exe --version`; `.venv\launch-control-install.json` | **Python 3.15.2.** The sentinel also records 3.15.2. See finding M4. |
| 6 | `$env:LC_DATA='<scratch>\lcdata smoke Ä'; .venv\Scripts\python.exe app.py --smoke` | It bound a random port (53865), answered the health check and stopped with exit 0. It created `workspace.sqlite`, `instance.lock` and `logs/` in the temporary folder. |
| 7 | `scratchpad\probe.py`: about 70 API probes in process (TestClient, synthetic data, temporary data folder `lc_probe_ÄÖ …\données`) | Results are cited below as **[observed]**. |
| 8 | `git show`, `cmp` of `migrations/0001_initial.sql` against `docs/spec/schema.sql` (CR stripped) | Identical |
| 9 | `grep` of the README for control bytes (`od -c`) | A literal backspace byte at `README.md:23`. See finding L1. |

**Not run:** `scripts/smoke_windows.py` (it needs internet for the recovery case and runs `start.bat`), GitHub Actions CI, the private Phase I import, and a clean-account start. These are owner-reported. This review treats them as **reported, not verified**.

---

## 2. Verdict per acceptance criterion (spec 03, Gate A rows)

| Ticket | Acceptance criteria | Verdict | Evidence checked by this reviewer |
|---|---|---|---|
| **LC-01** Scaffold, locked toolchain, CI, dev scripts, health route | clean clone starts; lint/typecheck/unit smoke; offline production build after dependencies installed | **Partial** (by owner decision) | **Health route:** `app.py:808`; the smoke run (§1 #6) passed. **Locks:** `requirements.lock`/`requirements-dev.lock`, hashed; `scripts/bootstrap.py:96-118` installs with `--require-hashes` and writes the sentinel only after an import check. **Recovery and offline second run:** `test_startup.BootstrapTests` (11 tests). **Lint:** ruff format and pyflakes rules pass (§1 #3-4). **CI:** `.github/workflows/ci.yml` (read-only permissions, pinned actions, Python 3.12); the green run is owner-reported. **Typecheck:** not done; deferred to Gate B by **D-026 (owner-decided)**. **Clean clone start:** owner-reported (GA-14); not verified. There is no build step, so "offline production build" reduces to "offline second start", which the bootstrap tests cover with a mocked `run`. |
| **LC-02** SQLite models, migrations, data paths, transactions, backup primitive | migration empty DB; FK isolation; backup restore; non-ASCII path | **Met** | **Migrations:** `test_migrations` (14 tests: fresh DB, upgrade with verified backup, rollback on a failing step or an FK violation, refusal of newer and unversioned DBs, pinned hashes); `0001_initial.sql` is byte-identical to the reference schema (§1 #8). **FK isolation:** probes 2a-2h all rejected with 404 or 422 **[observed]**. **Backup and restore:** `test_backup_restore` (roundtrip, damaged, newer, foreign, interrupted with `CrashTests`); probe 12a-12d roundtrip, wrong confirmation and reused restore id **[observed]**. **Non-ASCII path:** the probe ran under `lc_probe_ÄÖ …\données`, the smoke run under `lcdata smoke Ä`, and `test_backup_is_consistent_snapshot_on_non_ascii_path` passed. |
| **LC-03** Loopback bootstrap, session/CSRF, origin/host, errors, logging | reject hostile origins/hosts, missing token, invalid project; no secrets in logs | **Met** | `app.py:739-767` guard. Probes 10a-10f **[observed]**: token reuse 403; cookie without CSRF 403; foreign Origin 403; `Host: localhost` 403; `text/plain` 415; a POST without Origin 403. Unknown project 404 (11c). Log probe (§3 probe 13): no task title, CSRF value or data path in the log **[observed]**. Also `test_session` (15 tests), `test_validation_errors` (27 tests), `test_requests_are_logged_without_bodies_queries_or_tokens`. |
| **LC-04** Project CRUD, settings, navigation, accessible shell | two projects isolated, archive/export, keyboard navigation | **Met** for the acceptance tests; the build scope is **partial** (settings) | **Isolation:** `test_two_imports_with_identical_external_ids_stay_isolated` and e2e `test_blank_project_task_and_two_projects_stay_separate`. **Archive/export:** probe 11 (an archived project refuses edits with 404, exports its own rows, and its export does not contain the other project's task) **[observed]**, `test_projects` (16 tests). **Keyboard:** e2e `test_keyboard_only_flow` and `test_focus_ring_is_visible_and_layout_fits_narrow_window`. **Settings:** project fields are limited to name, studio, engine and preferred month (`app.py:175-180`). Currency, platforms, team, stage, release window, workstreams and modules (spec §4 Projects) are not editable, and there is no settings page. See F15. |
| **LC-05** Tasks, dependencies, subtasks, filters, board, acceptance | cycle/cross-project rejection, stale revision, completion waiver, board persistence | **Met**, with a Medium gap (M1) | **Cycles:** `test_partial_updates.CycleCheckScaleTests`, `DependencyEndpointTests`; on a 10k-task chain a cycle-closing edit is rejected in 0.021 s **[observed]**. **Cross-project:** probes 2b, 2c, 2g, 2h **[observed]**. **Stale revision:** `test_stale_revision_conflict_and_single_winner_under_concurrency`, `test_stale_revision_is_checked_before_business_rules`. **Waiver:** probes 8a-8f **[observed]**, `test_completion.WaiverTests`, e2e `test_completing_a_blocked_task_needs_a_waiver`. **Board persistence:** e2e `test_filters_and_board_persist_per_project`. The board is a view toggle by status with no drag-and-drop. **Gap:** an open subtask can be added under a done parent (M1). |
| **LC-06** Milestones, monthly objectives, gate reviews, overview | gate evidence, month precision, pinned priorities, blocked tasks | **Met** | **Gate rules:** probes 7a-7h **[observed]**: a pass without evidence, with whitespace evidence, or with no note is 422; PATCH cannot change status or evidence; create cannot start as passed; each review writes one audit event; a title edit keeps the passed state. Also `test_gate_reviews` (17 tests). **Month precision, pins and blocked:** `ui.js:309-323` and e2e `test_overview_order_month_precision_pins_and_blocked`. **Blocked tasks** are listed separately (`ui.js:394-400`). |
| **LC-07** Phase I importer preview/commit, Markdown resources | actual private fixture imports 67/9/19/5/8; rollback malformed; duplicate import safe | **Met** on synthetic evidence. The private import is **reported, not verified**. | **Synthetic 67/9/19/5/8/76:** `test_import_synthetic` (23 tests). **Rollback of malformed input:** `test_rejects_*`, e2e `test_malformed_archive_is_refused_and_changes_nothing`. **Duplicate:** `CanonicalDigestTests` (a repacked archive is a duplicate; clone works). **Private archive:** `tests/test_app.py:58-83` asserts exactly 67/9/19/5, 8 guides, 76 edges, a duplicate on re-import and a clean `integrity_check`; it was skipped here, and the owner reports it passing (GA-13). **Gaps:** currency exponent (M2) and weak source checks (L2, L3). |

---

## 3. Findings by severity

No **High** findings: no data loss, cross-project leakage or security bypass was found.

### Medium

**M1. An open subtask can be attached to a done parent, breaking D-005 silently.** **[observed]**
- **Where:** `app.py:1335-1337` (`add_task` checks only `check_parent`) and `app.py:1293-1294` (`change_task` on a `parent_id` change).
- **What is wrong:** D-005 (owner-approved) says a parent cannot be done while any subtask is open, and completion enforces it (probe 8l, 422). Two other paths create the same state with no check, warning or audit event:
  - creating an open task with `parent_id` set to a done task;
  - PATCHing an open task's `parent_id` to a done task.
- D-017 raises with the owner only the third path (reopening a subtask). These two are not mentioned anywhere.
- **Reproduction (probe 1):** `POST /tasks {title:"parent", status:"done", completion_note:"evidence"}`, then `POST /tasks {title:"child", parent_id:<parent>}` returns **200**. `PATCH /tasks/<other open> {parent_id:<parent>, revision:1}` also returns **200**. The parent stays `done`.
- **Fix or decide:** treat these paths like reopening, either refused or with an audited rationale, together with the owner's open D-017 question. Add tests for both paths.

**M2. Imported budgets ignore the currency exponent and silently round extra decimals.** **[observed]**
- **Where:** `app.py:1732-1733` (`round(a.budget_min * 100)`), `app.py:1597`.
- **What is wrong:**
  - Spec 02: "budget_min and budget_max … convert to integer minor units using the currency exponent". Spec §5: "Currency ISO 4217 … integer minor units with currency exponent". `CLAUDE.md`: "Use integer minor units".
  - The code always multiplies by 100. Currency is any 1-10 character string, and amounts are parsed as floats and rounded with banker's rounding.
- **Reproduction (probe 3a):** a synthetic archive with `currency:"JPY", budget_min:1000, budget_max:0.125` imports with `budget_min_minor = 100000` (should be 1000, because JPY has exponent 0) and `budget_max_minor = 12` (0.125 silently becomes 12). Probe 3b: `currency:"dollars!!"` with `budget_min:500 > budget_max:100` imports without a warning.
- **Impact:** wrong money values stored without a warning. This is low for the owner's own project if it uses a 2-decimal currency, but it is the stored representation Budget (LC-09) will build on.
- **Fix:** an ISO 4217 table of exponents (at least the currencies in use); reject unknown currencies or warn in preview; parse amounts as `Decimal` (`json.loads(parse_float=Decimal)`); reject more decimal places than the exponent allows; warn or reject when min > max. Add tests with JPY, a 3-decimal currency (for example BHD) and over-precise amounts.

**M3. The owner-approved code split (D-002) was not done, and no decision defers it.** **[code reading]**
- **Where:** `app.py` (2,108 lines: routes, validation, services, SQL, migrations, backup and restore, launcher); `docs/DECISIONS.md:178`.
- **What is wrong:** D-002 (owner-approved) says: "Split the code into api/services/repositories modules." F16 asked for the same, and so does spec §2 ("business logic in services, not UI or routes"). Business rules such as `change_task`, `check_completion` and `review_gate` sit in the route module next to the launcher and raw SQL. Formatting, logging and CI improved readability, but this part of D-002 is neither done nor formally revised.
- **Impact:** Gate B adds Calendar, Budget, Assets, Risks and Reviews. Each one added to this module makes later separation and review harder.
- **Fix:** do the split as the first Gate B ticket (with no behaviour change; the 312 tests are a good safety net), or have the owner record a superseding decision.

**M4. The project's own `.venv`, and therefore the local acceptance runs, use Python 3.15.2, which is unsupported.** **[observed]**
- **Where:** `.venv` (local, not in Git); `scripts/bootstrap.py:85-86`, which keeps an off-version venv with only a warning (D-009).
- **What is wrong:** README and D-009 support only 3.11 and 3.12. CI (reported) uses 3.12. The 312-test run in this review, and presumably the builder's runs, used 3.15.2, so local evidence is on an interpreter the product does not support. The private-archive import and owner-reported runs may also have used it.
- **Impact:** low risk of behaviour differences, but the acceptance evidence is not on a supported version unless CI's 3.12 run is relied on.
- **Fix:** rebuild `.venv` with `py -3.12` (rename the old one, as README advises) and re-run the suite once before sign-off. Optionally add 3.11 to the CI matrix, because README claims it.

### Low

**L1. README has a literal backspace byte in the manual start command.** **[observed]** `README.md:23` contains `py -3.12 scripts<0x08>ootstrap.py`, so the documented command is broken ("scriptsootstrap.py") and copying it fails. It was introduced in `4bf81cd` (GA-1), probably a `\b` escape. *Fix:* write `scripts\bootstrap.py`.

**L2. Phase I source checks are weaker than spec 02 in a few places.** **[observed]**
- A reversed `release_window` (`["2031-12","2031-01"]`) imports without a warning (probe 4a).
- Months are not checked to be consecutive, and task months are not checked against the planning horizon. Spec 02: "months are consecutive YYYY-MM values covering the planning horizon"; "invalid months … are blocking errors".
- *Fix:* add preview warnings or blocking errors and tests.

**L3. Any nested entry in the import ZIP rejects the whole archive as "Unsafe archive entry".** **[observed]**
- **Where:** `app.py:1524-1525`, `1546-1547`.
- **What happens:** an archive with an extra, not-imported `guides/readme.txt` is refused with a misleading message (probe 5a). Files at the top level that are not imported only produce a warning.
- This is safe (fail closed), but the user cannot tell which entry is the problem. *Fix:* name the entry, or ignore and report nested non-imported entries after the same safety checks.

**L4. The API contract differs from spec §8 in ways that are not all recorded.** **[code reading]**
- Create endpoints return 200, not 201 (`app.py:1024`, `1327`, `1411`). D-016 records this as "left for a later ticket", and it is not owner-approved.
- `GET /projects` returns a bare list, not `{items,next_cursor}` (`app.py:933-938`).
- `GET /projects/{id}` returns every row unpaginated. D-023 (owner-decided) defers pagination. On a synthetic 10k-task project, detail was **7.4 MB in 0.59 s** **[observed]**, above the spec's <500 ms list target.
- *Fix:* track all three as one ticket in Gate B, before the frontend spike fixes the client shape.

**L5. A project switch can briefly show the previous project's data.** **[code reading]**
- **Where:** `ui.js:148-163`.
- **What happens:** `refresh()` has no sequence guard (unlike `showArchived`). If the user switches projects twice quickly and the responses arrive out of order, `data` can hold project A while the selector shows B.
- Writes stay safe, because every route is scoped by `pid`, so an edit of an A task under B's route returns 404. This is display-only, but spec §4 Overview says "no stale cross-project data".
- *Fix:* guard with a request counter.

**L6. Baseline hash mismatch in D-001.** **[observed]** D-001 (and this review's brief) name `5a86c69` as the as-received baseline. The repository's root commit is `af2b0f7`, and `5a86c69` does not exist. History was apparently rewritten after D-001 was written. *Fix:* correct D-001 (append a note, per the log's own rule) so later reviewers diff against the right commit.

---

## 4. Status of F1 to F18 (2026-12-08 review)

| # | Sev. | Status | Evidence (checked here) |
|---|---|---|---|
| F1 Full-replace PATCH | High | **Fixed** | `model_dump(exclude_unset=True)` (`app.py:1348`, `1442`, `1067`); dependencies change only when the key is present (`set_dependencies`, `app.py:1175`). Probe 7g (title-only PATCH of a passed gate keeps status, evidence and note) **[observed]**; `PartialTaskPatchTests` (12 tests). |
| F2 Reopen leaves dependents done | High | **Fixed per D-004** | A reopen with done dependents through unwaived edges needs a non-blank rationale, is audited and lists the dependents (`app.py:1299-1314`). Probes 8g-8i **[observed]**; `ReopenTests`. Dependents stay done by design (D-004). |
| F3 No waiver path | High | **Fixed** | Per-edge waivers (`apply_waivers`, `app.py:1250`), `POST …/complete` (`app.py:1361`), canceled predecessor blocks until waived. Probes 8a-8f **[observed]**; `WaiverTests`, `CompleteEndpointTests`. |
| F4 Silent gate changes, no audit | High | **Fixed** | Review-only state changes (`app.py:1433-1479`), audit per review, imported gates forced to pending (D-019). Probes 7a-7h **[observed]**; `test_gate_reviews`, `ImportedStatusTests`. |
| F5 Schema from docs, no migrations | High | **Fixed** | `migrations/0001_initial.sql`, which matches the reference schema; runner `app.py:350-479`; `test_runtime_no_longer_reads_the_spec_document`; hashes pinned. |
| F6 Weak session bootstrap | Med | **Fixed** | Single-use token with a 10-minute TTL (`app.py:47-53`); CSRF on every `/api/v1` request including GET; CSRF only from the exchange. Probes 10a and 10b **[observed]**. Residual: the token still passes through the OS browser launcher, accepted by D-015. |
| F7 500s on bad types | Med | **Fixed** | Pydantic strict models with `extra=forbid` and the error envelope. Fuzz probe 9: 15 malformed bodies, **zero 5xx** **[observed]**; `TypeFuzzTests`. Arabic-Indic and full-width digits are refused by the ASCII month pattern. |
| F8 Body read before size check | Low | **Fixed** | `Content-Length` checked before reading (`app.py:754-761`); `BodySizeTests`. |
| F9 Quadratic cycle check | Med | **Fixed** | Kahn / reachability (`app.py:886-920`). 10k-chain edit in 0.02 s **[observed]**. |
| F10 Import gaps | Med | **Fixed** | Canonical digest, unknown-field warnings, status reset, single top-level folder, `phase1` namespace on every record, no backup on a rejected commit. `test_import_hardening` (24 tests). New gaps: M2, L2, L3. |
| F11 No restore | Med | **Fixed** | Verified backups, daily backup with retention (D-021), staged restore with integrity, FK and version checks, rollback backup, crash test. Probe 12 **[observed]**. The backup location is fixed at `DATA/backups` (spec says the user can choose), as recorded in D-021. |
| F12 start.bat stuck | High | **Fixed** (code); see M4 | Sentinel, 3.12/3.11 preference, hashed lock, httpx in the dev lock; `BootstrapTests`. The local `.venv` is still 3.15.2 (M4). |
| F13 Fixed port, early browser | Med | **Fixed** | Random port with the bound socket handed to uvicorn, instance lock, browser opened after health check, shutdown endpoint. Smoke run §1 #6; `test_startup` (29 tests). |
| F14 UI gaps | Low/Med | **Fixed except pagination (deferred by D-023, owner-decided)** | Search fields (`ui.js:325`), order (`ui.js:317`), next milestone (`ui.js:380`), in-page dialogs, unsaved-change warning, persisted filters, e2e keyboard test. Pagination: L4. |
| F15 LC-04 incomplete | Med | **Partly fixed** | Archive, unarchive and export are done and tested. Settings (project currency, stage, platforms, team, release window, modules) are still absent. Delete is not offered (D-022, a builder decision, not owner-approved). |
| F16 Code shape | Med | **Partly fixed** | The code is readable now: formatted, `ui.js` de-minified, logging, ruff and CI. The api/services/repositories split required by D-002 is not done (M3). |
| F17 Thin tests, private dependency | Med | **Fixed** | 312 tests, a synthetic fixture with the documented shape, private import optional and skipped cleanly. |
| F18 Blank milestone criteria | Med | **Fixed** | `BeforeValidator` turns `None` into `""` (`app.py:245`); `test_blank_milestone_criteria_from_the_ui`, `test_create_milestone_with_null_acceptance_criteria`. |

The earlier review's other notes are also resolved: a scoped mismatch now returns 404 (probes 2d-2f), and parent completion is decided by D-005 and implemented (probe 8l).

---

## 5. Residual risks, limits of this review, and recommendation

**Limits**
- The private Phase I import, the green CI run, the clean-account start and `smoke_windows.py` were not run. They are owner-reported only. The private import test's assertions (`tests/test_app.py:58-83`) were read and match LC-07.
- The local run used Python 3.15.2 (M4), not a supported version.
- There was no dependency vulnerability or license audit. That belongs to LC-18/LC-19, and spec §9 requires it before any public release.
- There was no accessibility audit beyond the e2e keyboard and focus tests. 200% zoom and contrast are not tested.
- Concurrency was not stress-tested beyond the existing tests (single-winner revision, concurrent reviews, restore gate).
- Probe 13 checked the log for one title, the CSRF value and the data path only. `log.exception` tracebacks could include exception messages that carry user text **[code reading; not observed]**.

**Residual risks**
- **Cookies are port-shared on loopback.** Another local program on `127.0.0.1` can receive `lc_session` or overwrite it (cookie tossing). Without CSRF that gives no access, but it can end the session (denial of service only). This is accepted by D-015.
- **Every request reads the whole project.** The detail endpoint returns every row (7.4 MB at 10k tasks). This is acceptable for one private project, but it should be paginated before Gate B modules add more data per project.
- **Backups accumulate.** Non-daily backups are never pruned, and backups contain all projects (D-021, owner-approved).
- **Archived projects are unreachable in the UI** except for Export and Unarchive (D-022).

**Recommendation**
- **Accept Gate A**, provided the owner accepts LC-01 as partial by D-026 (typecheck deferred) and confirms the reported evidence: CI on 3.12, the private import and the clean-account start.
- **Before Gate B (LC-08), in this order:**
  1. **M4:** rebuild `.venv` on Python 3.12 and re-run the suite. Fix **L1** (README) at the same time.
  2. **M1:** close the done-parent/open-subtask gap, together with the owner's open D-017 question on reopening subtasks.
  3. **M2:** currency exponent and decimal handling on import, before LC-09 Budget builds on minor units. Include L2.
  4. **M3:** do the D-002 module split as a no-behaviour-change ticket, or record an owner decision that supersedes it. Then run the frontend spike that D-002 already schedules as the first Gate B ticket.
  5. Track **L3 to L6** and the F15 settings gap as small tickets. Correct **L6** in DECISIONS.md so later reviewers diff from `af2b0f7`.

---

## 6. Comparison with the builder's evidence matrix (read after §1 to §5 were final)

I read `docs/STATUS.md` ("Gate A evidence matrix (as of GA-11b, 2026-12-08)" and the GA-11b to GA-13 sections) only after §1 to §5 were written. Nothing above was changed as a result. I did not read the builder's draft acceptance review.

**Confirmed independently**
- The suite and lint figures: 312 tests, OK with skipped=1; ruff format and pyflakes clean.
- The per-file test counts cited in the matrix: `test_backup_restore` 27, `test_completion` 24, `test_gate_reviews` 17, `test_projects` 16.
- Every test name the matrix cites exists and passed in my run.
- The LC-02 to LC-06 rows agree with my own evidence, except for the gaps listed below.

**Claims I could not confirm (reported, not verified)**
- **LC-01 "Clean clone starts": met.** The clean-account start from a `git archive` ZIP (GA-14) and the `scripts/smoke_windows.py` run (GA-1) were not reproduced. Only the in-process `--smoke` run and the mocked bootstrap tests were.
- **LC-01 CI green (GA-12).** Not observed. I verified only that the workflow file matches its description.
- **LC-07 "Actual private fixture imports 67/9/19/5/8": met.** The owner run with `LC_PHASE1_ZIP` (GA-13) was not reproduced, by design. I read the test's assertions; they match the criterion.
- **GA-11b mutation checks** ("every one was caught"). Not reproduced.

**Where I rate the evidence differently**
- **LC-01 "Lint / typecheck / unit smoke" is "met (typecheck deferred)".** The criterion names typecheck, and none exists. D-026 is a valid owner decision to defer it, but the honest status is **partial by decision**. My table uses that.
- **LC-05 and LC-07 are "met" with no gap listed.** The matrix does not mention M1 (an open subtask under a done parent) or M2 (the currency exponent). Neither is a listed acceptance test, but both break rules the owner set (D-005, and minor units in CLAUDE.md and spec 02).
- **Environment.** The builder's recorded runs (GA-11b: "project venv Python 3.15.2") and mine used an unsupported interpreter. Only the reported CI run is on 3.12 (M4). The matrix does not say this.
- **LC-04 "settings".** The matrix notes "no settings screen" as a gap on a "met" row. I agree the acceptance tests are met. The LC-04 build scope (settings, and the project fields from spec §4) stays partial (F15).
