# Gate A acceptance review: LC-01 to LC-07 (for owner sign-off)

**Date:** 2026-12-09 (revised after the independent review and GA-16 to GA-20)
**Prepared by:** Claude Code, the building session. The fresh-context review that spec 03 asks for was run separately: `2026-12-09_GateA_independent_review.md` (verdict: **accept with conditions**, no High findings). This document records how its conditions were met and lists what is left for the owner to decide.
**Scope:** spec 03 acceptance criteria for LC-01 to LC-07; findings F1 to F18 of `2026-12-08_GateA_technical_review.md`; findings M1 to M4 and L1 to L6 of the independent review; the evidence matrix in `docs/STATUS.md`. Code at `main` @ 3910fb1.
**Recommendation:** accept Gate A as a **usable private roadmap** (spec 03 Gate A), with the deferrals and accepted gaps in §4. The independent reviewer's conditions are met (§3). Nothing here blocks starting Gate B.
**Status:** **signed off by the owner on 2026-12-09.** All six decisions in §6 accepted; recorded as D-033.

---

## 1. Checks run (actual)

| Run | Command | Result |
|---|---|---|
| Format, `main` @ 3910fb1, Windows 11, `.venv` Python 3.12.16 (D-027) | `uvx ruff@0.14.10 format --check --line-length 120 .` | 47 files already formatted |
| Pyflakes rules | `uvx ruff@0.14.10 check --select F .` | All checks passed |
| Full suite, including 14 Edge browser tests | `.venv\Scripts\python.exe -m unittest discover -s tests` | **Ran 331 tests, OK (skipped=1)**, 69 s. The skip is the private-archive test without `LC_PHASE1_ZIP`. |
| Startup smoke on the split code (GA-21) | `scripts\smoke_windows.py` (with `PYTHONIOENCODING=utf-8`, see §4) | **5/5 passed**: offline first run fails cleanly, recovery installs from the lock, offline second run, pinned port in use, second instance. `start.bat` chose Python 3.11.1 for the copy. |
| CI (GA-12) | GitHub Actions, Windows runner, Python 3.12 | Green on `ga-12-ci`, and green on `main` after the GA-12 to GA-21 pushes (owner checked GitHub Actions at sign-off). |
| Private Phase I archive | owner run of `test_app.py` `test_import` with `LC_PHASE1_ZIP` | OK, not skipped, after GA-13, GA-18 (currency rules), GA-19 (module split) and GA-20 (month and archive rules); terminal output read each time |
| Clean-account start (GA-14) | owner run from a `git archive` ZIP on a new Windows user with no Python | All four steps as expected (owner-reported) |

Remaining expected-failure markers in the tests: **none**.

## 2. Acceptance criteria (spec 03)

Full evidence, with test names, is in the matrix in `docs/STATUS.md`. The independent reviewer's verdicts are in brackets.

| Ticket | Criterion | Status |
|---|---|---|
| LC-01 | Clean clone starts | met (GA-1 tests, smoke 5/5, GA-14 clean account) [partial by owner decision, for the next two rows] |
| LC-01 | Lint / typecheck / unit smoke | met for lint and tests (CI); **type check deferred to Gate B** (D-026) |
| LC-01 | Offline production build after install | **partial**: offline start of the source package is verified; no packaged build exists (LC-18, Gate D). Decision 2. |
| LC-02 | Empty DB migration, FK isolation, backup/restore, non-ASCII path | met [met] |
| LC-03 | Hostile origins/hosts, missing token, invalid project, no secrets in logs | met [met] |
| LC-04 | Two projects isolated, archive/export, keyboard navigation | met [met; build scope partial: project settings, F15] |
| LC-05 | Cycle/cross-project rejection, stale revision, completion waiver, board persistence | met [met with M1, now fixed] |
| LC-06 | Gate evidence, month precision, pinned priorities, blocked tasks | met [met] |
| LC-07 | Private fixture 67/9/19/5/8, malformed rollback, duplicate import safe | met [met on synthetic; private import owner-reported]. The owner reran the private import after every import change. |

## 3. Findings and how they were closed

**2026-12-08 technical review (F1 to F18):** all fixed or deferred by decision. The independent reviewer confirmed this, with three only partly fixed:
- F12 (`start.bat`): fixed in code; the local Python part was M4, now fixed (GA-16).
- F15 (LC-04): archive, unarchive and export are done; project settings and delete are not (§4, decision 4).
- F16 (code shape): the module split is now done (GA-19, D-030).

**Independent review (2026-12-09):**

| Finding | Sev. | Closed by |
|---|---|---|
| M1 Open subtask under a done parent | Medium | GA-17 (D-028): create, move, reopen and uncancel under a done parent are refused |
| M2 Currency exponent and decimals on import | Medium | GA-18 (D-029): 3-letter code, exponent table, exact conversion, extra decimals and min > max refused |
| M3 Module split (D-002) | Medium | GA-19 (D-030): `launch_control` package, no behaviour change |
| M4 Local venv on Python 3.15 | Medium | GA-16 (D-027): `.venv` on 3.12.16, suite rerun |
| L1 Backspace byte in README | Low | GA-16 |
| L2 Months not checked on import | Low | GA-20 (D-031): reversed window, gaps and out-of-range task months are blocking errors |
| L3 Nested ZIP entries refused vaguely | Low | GA-20 (D-031): safe ones listed as not imported; unsafe ones named |
| L4 API contract differs from spec §8 | Low | **Scheduled**: one Gate B ticket with the frontend spike (D-032) |
| L5 Stale data after a quick project switch | Low | GA-20: request guard in `refresh()`, browser test |
| L6 Wrong baseline hash in D-001 | Low | GA-20: correction note, baseline is `af2b0f7` |

The reviewer's precondition, that the owner confirms the reported evidence (CI on 3.12, the private import and the clean-account start), is part of decision 1.

## 4. Open items, deferrals and accepted gaps

Deferred by an existing decision:
- **Type checker** → Gate B, with the frontend spike (D-026).
- **API contract alignment and pagination** → one Gate B ticket (D-032, which extends D-023).
- **Merge by external ID on import** → not done (D-020).

Proposed for owner decision (§6):
- **Packaged offline build** (LC-01, partial). The spec places packaging in LC-18 (Gate D, "clean Windows VM … offline"). Proposed: defer to LC-18.
- **Project settings and delete** (F15, LC-04 build scope). Currency, stage, platforms, team, release window and modules cannot be edited in the UI. Delete is not offered, which was a builder decision (D-022), not owner-approved. Proposed: one small Gate B ticket, with the owner deciding whether permanent delete is wanted at all.
- **Restore preview** counts archived projects without marking them (noted in GA-10). Low, display only. Proposed: fold into the settings ticket.
- **Dependency audit.** No vulnerability or license check has been run. Spec §9 needs it before any public release; LC-19 covers license review.

Accepted gaps (evidence limits, not defects):
- The clean-machine start was a new user account on the owner's PC, not a separate machine or VM.
- The private archive was imported through the API test, not the browser file picker. The picker is tested with the synthetic archive.
- No screen-reader test and no real 200% zoom or contrast test. A 640 px viewport stands in for zoom; LC-18 covers keyboard and zoom.
- Browser tests need Windows with Edge; they skip elsewhere.
- Month-precision edge days (last day of a month, time zones) were checked by hand only (GA-11a).
- `log.exception` tracebacks might carry user text (independent review, code reading only; not observed).
- `scripts\smoke_windows.py` stops with `UnicodeEncodeError` when its output is piped to a non-UTF-8 console, because the test folder names are non-ASCII. Setting `PYTHONIOENCODING=utf-8` avoids it. The smoke steps themselves are unaffected. Proposed: a one-line fix with the next Gate B ticket that touches scripts.

## 5. Risks carried into Gate B

- **The frontend choice is undecided** (D-002 spike). Gate B UI work, and the L4 contract change, should wait for it.
- **The data is now real** (the owner's private project is imported): restore and migrations must keep working on every later ticket. CI runs the backup and migration tests on every push.
- **Every request reads the whole project** until the D-032 ticket adds pagination: 7.4 MB and 0.59 s at 10k tasks. This is fine for one private project of Phase I size.
- **No dependency audit**: the hashed locks prevent tampering but not known vulnerabilities.
- **Accepted by earlier decisions:** loopback cookies are shared across ports (D-015, denial of service only); non-daily backups are never pruned and contain all projects (D-021); archived projects are reachable only through Export and Unarchive (D-022).

## 6. Decisions for the owner

Marked by the owner on 2026-12-09 and recorded as D-033. The earlier draft's decisions on the module split and the independent review are settled (D-030, and the review itself) and have been removed.

1. [x] ✅ **Accept Gate A** as complete for a usable private roadmap, on the evidence in §1 to §3, including your confirmation of the owner-reported runs: CI green on Python 3.12, the private Phase I import, and the clean-account start.
2. [x] ✅ **Defer the packaged offline build** (LC-01 third criterion) to LC-18 in Gate D.
3. [x] ✅ **Accept the evidence gaps** in §4 for Gate A.
4. [x] ✅ **Project settings, delete and the restore-preview marking** (F15): one small Gate B ticket. Say whether a permanent delete should exist at all, or whether archive stays the only removal. **Owner: archive only, no permanent delete.**
5. [x] ✅ **Dependency audit**: **(a)** one pip-audit-style check before Gate B (a tool run, not a project dependency), or (b) leave it to LC-19. **Owner: (a).**
6. [x] ✅ **Gate B order** (as proposed): (1) the frontend spike (D-002) together with the API contract alignment (D-032) and the type checker (D-026); (2) the settings ticket from decision 4; (3) LC-08.

Recorded in `docs/DECISIONS.md` as D-033; STATUS.md updated.
