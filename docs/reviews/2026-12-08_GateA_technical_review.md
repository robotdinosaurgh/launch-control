# Gate A technical review: LC-01 to LC-07

**Date:** 2026-12-08  
**Reviewer:** Claude Code (independent review; no source changes made)  
**Scope:** `app.py`, `static/*`, `tests/test_app.py`, `start.bat`, `requirements.txt` and `docs/spec/schema.sql`, reviewed against `docs/spec/*` and `docs/STATUS.md`  
**Verdict:** Gate A is **not formally complete**. The vertical slice works, and its security and isolation foundations are sound. However, four High-severity defects involve silent data loss or silent changes to gates and completion state, which CLAUDE.md explicitly forbids. These must be fixed before this alpha holds real project data.

---

## 1. Test results (actual)

| Run | Command | Result |
|---|---|---|
| Project venv as shipped (`.venv`, Python **3.15.2**) | `.venv\Scripts\python.exe -m unittest discover -s tests -v` | **FAILED (errors=1)**: `RuntimeError: The starlette.testclient module requires the httpx package`. The suite cannot run out of the box. |
| Scratch venv (Python 3.15.2, pinned fastapi 0.128.2 / uvicorn 0.48.0, plus httpx 0.29.0), outside the repo | same | **Ran 4, OK (skipped=1)**: `test_backup`, `test_security` and `test_tasks` pass. `test_import` is skipped because `LC_PHASE1_ZIP` is unset; the private archive was not used. |
| Node syntax check | `node --check static/ui.js` | **Not run**: Node is not installed on this machine. |
| Behavioural probe | `scratchpad/probe.py` against a temporary non-ASCII data dir (`lc_probe_ÄÖ_空白 …/données`) | Results are cited per finding below as **[observed]**. Items marked **[code reading]** were not reproduced. |

The STATUS.md claim "four unittest cases … all passed" could not be reproduced as written. In this environment, only three pass and one is skipped.

---

## 2. What is already sound (verified)

- **Host/Origin guard:** a foreign Host returns 403, a `localhost` Host returns 403 and a foreign Origin returns 403. A missing cookie returns 401, a bad CSRF header returns 403, non-JSON POST returns 415 and bodies over 12 MB return 413. **[observed]**
- **Multi-project isolation:** a parent task, milestone or dependency from another project is rejected, by a service check (parent) or by the composite `(project_id,id)` foreign keys (milestone, dependency). Editing project A's task or gate through project B's URL fails. **[observed]**
- **Optimistic concurrency:** 8 concurrent PATCHes on the same revision produce exactly one 200 and seven 409s. **[observed]**
- **Dependency cycles:** cycles and self-edges are rejected.
- **Import:** a preview leaves the DB unchanged. Duplicate JSON keys, missing dependency references and a commit without the preview digest are all rejected. Re-importing the identical ZIP selects the existing project. **[observed]**
- **Backups:** the SQLite backup API is used (not a raw copy). Init and backup work under a non-ASCII, space-containing data path. **[observed]**
- **No HTML injection sinks:** `ui.js` has no `innerHTML`, `outerHTML`, `insertAdjacentHTML` or `eval`. Guides are rendered as plain text. CSP is `default-src 'self'`.

---

## 3. Findings (prioritised)

Severity scale: **High** means data loss, a silent state change, or a broken out-of-box path. **Medium** means a spec gap with real risk. **Low** means polish or maintainability.

### Data integrity and potential data loss

**F1 — High — PATCH is a full replace; omitted fields are silently erased.** `app.py:93-115`, `app.py:136-141`
- A task PATCH carrying only `{title, revision}` set `description`, `acceptance_criteria` and `estimate_minutes` to NULL and reset `priority` to P1 and `status` to not_started. **[observed]**
- **Omitting `dependencies` deletes all of the task's dependency edges**, because `save_task` always runs `DELETE … task_dependencies` and then re-inserts `b.get('dependencies', [])`. **[observed]**
- The UI happens to send every field today, so ordinary use does not trigger this. Any future board drag-and-drop, quick status change, script or API client will.
- *Fix:* true partial-update semantics (only keys present are written), plus explicit dependency add/remove endpoints (spec §8).

**F2 — High — Reopening a completed predecessor leaves its dependents "done".** `app.py:117-119`
- With x done and y (depending on x) done, setting x back to not_started returns 200, and y stays done with no warning or flag. **[observed]**
- STATUS.md lists this as known. It still violates "never silently change… pass gates" in spirit, and it makes completed-task counts untrustworthy.
- *Fix (needs your decision):* (a) block reopening while done dependents exist, (b) require a rationale and record it, or (c) allow it but mark the dependents `needs_review` and surface them. **I recommend (b) plus a visible list of affected dependents.**

**F3 — High — There is no waiver path, so a canceled predecessor makes its dependents uncompletable.** `app.py:119`
- `task_dependencies.waiver_note` exists in the schema, but no API writes it. The completion check also ignores it.
- `ui.js` `blocked()` does honour `waiver_note`, so the front end and back end disagree.
- A dependent of a canceled task gets `422 Unfinished dependencies` even when it carries an explicit "WAIVED…" completion note. **[observed]**
- The spec requires "completing blocked task requires explicit rationale" and "canceled predecessor does not satisfy unless waived".
- *Fix:* per-edge waiver with rationale, plus `POST /tasks/{id}/complete` that validates evidence and waivers.

**F4 — High — Gate state can change silently and nothing is audited.** `app.py:136-141`, `app.py:167`
- A passed gate, PATCHed with only `{title, revision}`, reverted to `pending` with its evidence and review note erased. **[observed]** (This is F1 applied to gates.)
- Whitespace-only `evidence` and `review_note` are accepted for `passed`. **[observed]**
- Imported gates take `status` verbatim: `passed` without evidence is accepted, and so is `banana`. **[observed]** (The `milestones` table has no CHECK constraint.)
- `audit_events` has 0 rows after all of the above, because nothing ever writes to it. **[observed]**
- The spec requires "Gate cannot be silently passed; user can record defer/waiver with rationale", plus historical gate review records.
- *Fix:* a dedicated `POST /milestones/{id}/review` that appends an audit event for every transition; trim-and-require evidence; validate imported status (or force `pending` and preserve the source status in the import record).

**F5 — High — The runtime schema is read from a documentation file, and there is no migration mechanism.** `app.py:25`
- `init()` executes `docs/spec/schema.sql`, which that same file describes as "reference DDL, not a production migration". Any edit to the docs changes what new installs get, while existing DBs stay at `user_version=1`: silent schema drift.
- There is no migration history, no pre-migration backup and no upgrade test. Newer versions are refused (good).
- *Fix:* freeze the current DDL as `migrations/0001_initial.sql` (byte-identical, so existing DBs need no change) and add a forward-only runner that backs up before each step.

### Local application security

**F6 — Medium — The session bootstrap is weaker than the spec.** `app.py:9`, `app.py:49-54`, `app.py:192`
- The startup token is **reusable** for the whole process lifetime: a second exchange returned 200 and a valid CSRF token. **[observed]** The spec says "exchanged once".
- The token travels in the URL passed to the OS browser launcher, which can expose it in process arguments and possibly browser history.
- Cookies are not port-isolated. `lc_session` (HttpOnly, SameSite=Strict, Path=/ **[observed]**) is also sent to *every other* `127.0.0.1:<port>` service the user browses, including another OS user's loopback server. Anyone holding the cookie can call `GET /api/v1/session` to obtain CSRF, which gives full API access. **[code reading/standards; not exploited]**
- *Fix:* one-time token, invalidated on first use. Keep the CSRF value only in `sessionStorage` (never re-derivable from the cookie alone), and require the CSRF header on all `/api/v1` requests, GET included. Optionally rotate the session on each bootstrap.

**F7 — Medium — Unvalidated input types return 500 with a plain-text body.** `app.py:97-101`, `app.py:162-177`
- **[observed]** These inputs return 500 `Internal Server Error`:
  - `description` as an object
  - `estimate_minutes` = 2^70
  - `planning_month` as an integer
  - a dependency given as an object
  - an imported `studio` as an object
- `pinned_rank` accepts strings and floats. A 1 MB `workstream` is accepted, because only `title` has a length cap. `planning_month` accepts Arabic-Indic digits (`\d` is Unicode-aware).
- `ui.js` `api()` calls `r.json()` on the plain-text 500 body, so the user sees a JSON parse error instead of a useful message.
- *Fix:* Pydantic request models (already a dependency via FastAPI) with `extra='forbid'`, typed fields, length limits and ASCII month regex; a global error envelope `{code,message,field_errors,request_id}`; a UI fallback for non-JSON responses.

**F8 — Low — The request size check buffers the whole body before checking its size** (`await r.body()` with no Content-Length precheck; this applies to unauthenticated `/api/session` too). Only local processes can reach it. *Fix:* reject on `Content-Length` first, then stream with a cap.

### Multi-project isolation
No leaks found (see §2). One minor issue: a scoped mismatch returns **409** rather than the **404** the spec requires (§8). A test for "two projects with identical external IDs" exists only implicitly (the repacked-import case in F9 created one). Add it explicitly.

### Task dependency and completion consistency
See F2 and F3. Additionally:
- **F9 — Medium — `graph()` is quadratic.** Saving one task in a project with a 3,000-task chain took **1.13 s** **[observed]**. By extrapolation, that is roughly 12 s at the spec's 10k-task target. *Fix:* a standard Kahn queue with in-degree counts (O(V+E)), or check only reachability from the edited node.
- **Not handled (question for you):** completing a parent task while its subtasks are open. The spec is silent; record a decision.

### Import validation and transactional behaviour

**F10 — Medium — Import gaps.**
- Duplicate detection uses a hash of the *whole ZIP*. Adding a README to the same archive created a **second full project** with the same external IDs. **[observed]** The spec says "Reimport should not duplicate tasks". *Fix:* digest a canonical form (sorted-key `project.json` plus the guides by name), and offer skip or clone.
- Unknown fields are silently accepted with no warning. **[observed]** The spec requires a warning.
- An imported task with `status: done` and no completion note is accepted. **[observed]**
- A ZIP wrapped in a single top-level folder is rejected as "Unsafe archive entry". **[observed]** That is the normal result of Windows "Send to → Compressed folder" on a folder.
- Every *commit attempt*, including one that fails the digest check, creates a backup first, and there is no retention. Four backups were created for two successful commits. **[observed]**
- Months get no `external_id`, and recurrences use the `local` namespace instead of `phase1`.
- Transactionality is good: `BEGIN IMMEDIATE`, rollback on preview and rollback on failure.

### Database backup and recovery

**F11 — Medium — Backup only, no recovery.** Manual and pre-import backups work. The following are missing:
- restore preview/commit (staging copy, `integrity_check`, `foreign_key_check`, atomic swap with a rollback copy)
- verification of each backup after it is written
- retention (7 daily + 4 weekly)
- a daily backup on first use
- a backup before migrations

The LC-02 acceptance criterion "backup restore" is not met. A crash during a write transaction is safe (SQLite atomicity), but there is no crash-recovery test.

### Windows startup reliability

**F12 — High — `start.bat` can get permanently stuck after a partial install.** `start.bat:3-8` **[code reading]**
- The dependency install runs only `if not exist .venv\Scripts\python.exe`. If `pip install` fails (for example offline on first run), the venv exists but is incomplete. Every later launch skips the install and fails with `ModuleNotFoundError`. The only fix is to delete `.venv` by hand.
- `py -3` picks the *newest* Python installed. On this machine that is **3.15.2**, which the existing `.venv` was built with **[observed]**, even though README supports 3.11/3.12. Newer interpreters may lack prebuilt `pydantic-core` wheels.
- Only the two direct dependencies are pinned. There are no transitive pins or hashes, and the test dependency `httpx` is not declared anywhere (hence the failed run in §1).
- *Fix:* a sentinel file written only after a successful install; prefer `py -3.12`, then `-3.11`, with a version check; a `requirements.lock` with hashes plus a separate `requirements-dev.txt`.

**F13 — Medium — Port and browser launch.** `app.py:8`, `app.py:192` **[code reading]**
- The port is fixed at 8765. The browser is opened by a 1-second timer *regardless of whether the server bound*. If an instance is already running, the new one fails to bind but still opens the browser with a *new* token against the *old* server, giving "Invalid startup token".
- The spec asks for a random free port, opening the browser only after the health check, and an explicit shutdown.

### Browser interface

**F14 — Low/Medium — UI correctness gaps.**
- Search runs over `JSON.stringify(task)`, so it matches UUIDs, revision numbers and hidden fields.
- No `ORDER BY` anywhere, so list and milestone order is arbitrary.
- "Next milestone" picks the first non-passed gate in insertion order, including deferred and failed ones.
- Ready-priority sort is pinned, then month, then priority. The spec's order is pinned, overdue, P0, due date, stable ID.
- Errors are shown with `alert()`. There is no unsaved-change warning and filters are not persisted.
- `GET /projects/{id}` returns *all* tasks and full guide bodies on every refresh; there is no pagination.
- No keyboard, zoom or browser automated test exists. No real-browser or Windows test has been done.

**F15 — Medium — LC-04 is incomplete.** There is no project archive, delete or export, but the acceptance criterion is "archived project can export". Settings are also absent.

### Maintainability and architecture

**F16 — Medium — The code shape blocks review.** All server logic is in one 192-line file with several statements per line. `ui.js` is 21 lines of minified-style code. There is no layering (routes, services, repositories), no logging and no lint or type check. There is no Git repository, so there is no history or diff to review. Business rules (completion, gate passing) sit inside route handlers. The spec calls for services.

**F17 — Medium — Test coverage is thin and depends on private data.** There are 4 tests. The only import test needs a private Phase I archive, against the rule "use synthetic fixtures". None of F1–F15 is covered.

---

## 4. Architecture recommendation

**Keep the backend (FastAPI, Python `sqlite3` and vanilla JS) for Gate A, add structure, and decide the frontend stack in a spike at the start of Gate B.**

| Option | For | Against |
|---|---|---|
| Keep and harden the current stack | Tiny dependency surface, already working, no build chain, easy offline Windows install, raw SQL suits the composite-FK schema | Hand-rolled migrations (SQLite `ALTER` limits mean manual table rebuilds), hand-written validation, vanilla UI will strain at the calendar, budget charts and board drag-and-drop |
| Migrate to React+TS / SQLAlchemy+Alembic now | Matches the spec; Alembic batch mode handles SQLite table rebuilds; typed client via OpenAPI; FullCalendar and Recharts are React-first | Large rewrite before Gate A is even correct; the Node toolchain becomes a dev requirement; the ORM adds little for one-user SQLite; migration cost rises with every Gate A fix made in the old shape |

Specifically:
1. **Backend:** keep FastAPI and `sqlite3`. **Use Pydantic request and response models** (already installed), which fixes F7 and produces OpenAPI. Split into `launch_control/{api,services,repositories,db}`. Add a **forward-only numbered-SQL migration runner** keyed on `user_version`, with a pre-migration backup. This meets the spec's *intent* (forward-only, preflight backup, refuse newer) without SQLAlchemy or Alembic. Revisit Alembic only if a migration needs complex table rebuilds; it can be added later over the same DB.
2. **Frontend:** for Gate A, de-minify `ui.js` into readable ES modules with no behaviour change, and fix F14. **Do not port to React during Gate A.** Make the React+TS+Vite decision a timeboxed spike as the first Gate B ticket, before LC-08 (Calendar), because Gate B is where the component libraries pay off. The UI is small, so the cost of porting it later is low.
3. Record this as a decision in the decision log once you approve.

---

## 5. Additional tests required (all synthetic, none needs private data)

- **Fixture:** a synthetic Phase I generator that matches the documented shape (67/9/19/5/8 counts, 76 edges), committed under `tests/fixtures/`. Keep the private-archive test as an optional extra.
- **Data integrity:** a partial PATCH preserves unspecified fields and edges; dependency add/remove; reopening a predecessor follows the chosen rule; completion with a waiver; a canceled predecessor without a waiver is rejected; completion rejects whitespace notes.
- **Gates:** pass without, or with whitespace-only, evidence is rejected; every transition writes an audit event; no field-omission downgrade; an imported invalid or passed status is handled.
- **Validation:** a type-fuzz table covering every field in projects, tasks, milestones and import. Every case must return 4xx with the error envelope and **never 500**. Also length limits and ASCII months.
- **Isolation:** two projects with identical external IDs; a scoped mismatch returns 404 on every route.
- **Import:** a repacked ZIP is detected as a duplicate; unknown-field warning; single top-level folder accepted; traversal, symlink, duplicate-entry, oversize and zip-bomb entries rejected; a failure mid-insert leaves the DB untouched; no backup on a rejected commit.
- **Backup/restore:** restore roundtrip; a corrupt backup is rejected at preview; a restore interrupted before the swap leaves the original intact; retention pruning; newer `user_version` refused; migration from v1 to v2 on a copy.
- **Security:** a token works only once; the CSRF value cannot be recovered from the cookie alone; the 413 check fires before the body is read; no token appears in logs.
- **Performance:** dependency save at 10k tasks under 500 ms (measure and record).
- **Startup:** a scripted Windows smoke checklist (fresh folder, offline second run, recovery after a failed install, port in use, path with spaces and non-ASCII characters). Browser E2E with Playwright needs your approval to add a dependency.

---

## 6. Proposed ticket sequence to formally complete Gate A

Each ticket is one session: tests first, then the fix, then a STATUS.md update and a decision-log entry. Items marked ⚠ need your approval per CLAUDE.md.

| # | Ticket | Covers | Needs approval |
|---|---|---|---|
| GA-0 | **Repository baseline:** `git init` and an initial commit of the current tree; `requirements-dev.txt` (httpx); `requirements.lock` with hashes; synthetic Phase I fixture; reformat `app.py` and `ui.js` to readable layout with **no behaviour change**, proven by the existing tests plus new characterisation tests | F16, F17, part of F12 | ⚠ git init/commit, ⚠ dependency files |
| GA-1 | **Startup reliability:** install sentinel, pinned Python selection, random free port or instance detection, open the browser after the health check, shutdown endpoint, Windows smoke checklist | F12, F13 (LC-01) | — |
| GA-2 | **Migrations:** move the DDL to `migrations/0001_initial.sql` (identical), runner with pre-migration backup, refuse newer versions, upgrade test on a copy | F5 (LC-02) | ⚠ schema handling |
| GA-3 | **Validation and errors:** Pydantic models, error envelope, request id, local rotating log without secrets, Content-Length precheck, 404 on scope mismatch | F7, F8, F13-adjacent (LC-03) | — |
| GA-4 | **Session hardening:** one-time token, CSRF not derivable from the cookie | F6 (LC-03) | ⚠ security change |
| GA-5 | **Partial updates and dependency endpoints:** PATCH writes only the keys supplied; dependency add/remove; O(V+E) cycle check | F1, F9 (LC-05) | — |
| GA-6 | **Completion consistency:** per-edge waiver with rationale, `POST /tasks/{id}/complete`, reopen rule (your decision), audit events | F2, F3 (LC-05) | ⚠ decide reopen rule |
| GA-7 | **Gate reviews:** `POST /milestones/{id}/review`, append-only history in `audit_events` (no schema change needed), trimmed evidence rules, Overview gate fixes | F4, part of F14 (LC-06) | — |
| GA-8 | **Import hardening:** canonical digest, unknown-field warnings, status validation, single-folder ZIP support, namespace consistency, no backup on rejected commit | F10 (LC-07) | — |
| GA-9 | **Backup and restore:** post-backup verification, retention, daily-on-use backup, restore preview/commit with staging, integrity checks and atomic swap | F11 (LC-02) | ⚠ restore overwrites live DB (guarded) |
| GA-10 | **Projects:** archive/unarchive, minimal per-project JSON export (not portable v2, which is LC-17), list ordering | F15 (LC-04) | — |
| GA-11 | **UI pass and acceptance:** F14 fixes, keyboard pass, optional Playwright E2E, Gate A evidence matrix in STATUS.md | F14 (LC-04 to LC-07) | ⚠ Playwright dependency |

Order rationale: GA-0 makes every later change reviewable. GA-1 and GA-2 protect the live DB before any behaviour changes. GA-3 to GA-8 fix correctness. GA-9 adds recovery before you trust the alpha with real data. GA-10 and GA-11 close out the acceptance criteria. GA-5 must precede GA-6 and GA-7. GA-2 must precede GA-9.

## 7. Decisions needed from you
1. Approve or adjust the findings and the ticket sequence above.
2. Reopen rule for completed predecessors (F2): block, require a rationale, or flag dependents.
3. Approve the architecture recommendation: keep the backend with Pydantic and a SQL migration runner; spike the frontend at the start of Gate B.
4. Approve `git init` and an initial commit of the current tree (GA-0).
5. Should a parent task be completable while subtasks are open?
6. Approve or deny adding Playwright for browser E2E.

## Addendum (GA-0, 2026-12-08)

**F18 — Medium — A milestone cannot be created from the UI with blank acceptance criteria.** `app.py` `add_gate`; `ui.js` `modal()`
- The form sends `null` for an empty textarea. `b.get('acceptance_criteria', '')` returns `None` and the insert violates `NOT NULL`. The user sees the misleading message "Invalid or conflicting relationship". **[observed in browser and API]**
- Editing a milestone and clearing its criteria fails the same way.
- *Fix (GA-3/GA-7):* model-level default or a required-field error naming the field. Encoded as an expected-failure test.

## 8. Residual risks and limits of this review
- The private Phase I archive was not used, so the 67/9/19/5/8 import is unverified in this review.
- No real browser and no clean Windows VM were used. F12 and F13 come from code reading.
- No dependency vulnerability or license audit was run.
- `scratchpad/probe.py` lives in the session scratch directory and is not part of the repo; it can be turned into tests in GA-0.
