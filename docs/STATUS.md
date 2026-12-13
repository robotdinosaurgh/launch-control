# Status and handoff

Read docs/spec, README, docs/DECISIONS.md and the latest review in docs/reviews before making changes. Do not commit private data. Do not make destructive changes, schema changes or commits without owner approval.

## Current work: a first guide for new users (D-079; committed on its branch, not pushed)

- New `docs/GETTING_STARTED.md`: what the app is, eight first steps (start, look around, new project from the template, Overview, a task, a milestone review, budget, backup and quit), each page in a few lines, and "Good to know". Page, button and field names were read from `frontend/src`; the steps were not clicked through in the running app.
- `README.md` links it under "Your first project" and "Documentation". `tests/test_licences.py` has it in `PUBLIC`. `docs/USER_GUIDE.md` is unchanged.
- Not in the 0.1.1 package or its notes.

**Checks run:** `python -m unittest tests.test_licences`: 16 tests OK. The whole suite was not run: only documents and that test's list changed. `check_package.py --private-words` (the owner's list, run with `.venv\Scripts\python.exe`, as `py -3.12` finds no Python 3.12 here): the working tree, 106 files read, 0 found; copies of the five changed files in a folder, 5 files read, 0 found (the working-tree form does not read `docs`).

## Previous: 0.1.1 done — released, public (D-077, D-078)

**Released (2026-12-13):** the owner published the GitHub Release `v0.1.1` in the public repository at 2026-12-13T09:14:40Z. Its files: `LaunchControl-0.1.1-windows-x64.zip` (16,372,180 bytes) and its `.sha256`. The ZIP downloaded from the published release has SHA-256 `2811f19f36cebac78747a7de8d6890f65aa14770d277d6811379f2ec1a8a06ab`, the one built, smoke-tested and tested in the virtual machine. The tag is on 9e8333c, where CI passed on `main` and on the tag.

**Release evidence (docs/RELEASE.md; 2026-12-12 and 2026-12-13)**
- Step 1: release candidate 9e8333c (CHANGELOG dated 2026-12-13, the day the owner chose), on 46d8423, which holds the changes below.
- Step 2: the checks listed below under "Checks run", on the tree that became 46d8423. On 9e8333c: `tests.test_licences` and `tests.test_release`, 50 tests OK; `discover -p test_characterisation.py`, 37 tests OK. The whole suite was not run again on 9e8333c, which differs from the tested tree only in `CHANGELOG.md` and this file.
- Step 3: `build_windows.py --private-words` (the owner's list) from the clean tree of 9e8333c: 735 files read, 0 found. `dist\LaunchControl-0.1.1-windows-x64.zip`, 735 files, 16,372,180 bytes, SHA-256 as above. `BUILD.txt`: 0.1.1, commit 9e8333c, "Source tree: clean".
- Step 4: `smoke_package.py`: "All package smoke checks passed." `packaging/CHECKLIST.md` in a virtual machine (owner): VirtualBox 7.2.22 r175245; the machine of the 0.1.0 test, started from the snapshot "clean-standard" (D-078); Windows as in the 0.1.0 test, by the owner's report (Windows 11 Version 26H2, OS Build 26300.10251, evaluation); a standard local account; the ZIP copied in on a VHD. `where.exe python node py` found only the Microsoft Store alias. SHA-256 in the machine matched. Every step passed, as reported by the owner. No SmartScreen or antivirus reaction.
- Step 5 (owner-approved): `main` fast-forwarded to 9e8333c; annotated tag `v0.1.1` there.
- Step 6: `release.py --private-words`: "Launch Control 0.1.1: every check passed."
- Release notes, at the owner's choice: not the short notes that `release.py` writes from the changelog entry, but the 0.1.0 notes with this version's file names and checksum, and a paragraph "Since 0.1.0". Public readers never saw the 0.1.0 notes. `check_package.py` with the private words on them: 1 file read, 0 found.
- Step 7 (owner-approved): `git push origin main v0.1.1` (main 1dca2ff..9e8333c). `gh release create v0.1.1 --draft --verify-tag` with the notes, the ZIP and its `.sha256`: a draft, not a prerelease. The ZIP downloaded from the draft has the same SHA-256. The owner published it after CI passed.

**Step 8 (this commit, on `main`):** this evidence; `packaging/CHECKLIST.md` describes the snapshot "clean-standard" and how to make the test folder without a clipboard (D-078).

**Not done:** the cause of the archive failure (D-075). Windows 10 and other browsers are untested. The package is not signed. `frontend/package.json` still says 0.1.0 (D-077).

**Next:** none planned. The owner decides what follows.

## Previous: preparing 0.1.1 (D-077)

**Owner decisions (2026-12-12):** work continues in the public repository; the private one is a frozen record. 0.1.1 is released from the public repository by docs/RELEASE.md.

**Branch:** `release-0.1.1` from `main` @ 1dca2ff. No schema, API, UI or dependency change.

**Changed:** `__version__` is 0.1.1 (and the health test, and `docs/openapi.json`, regenerated). `CHANGELOG.md`: an entry for 0.1.1. `README.md`: the version, and where the package is downloaded. `docs/RELEASE.md`: a public release; the old history never goes to the public repository. `docs/DEVELOPMENT.md`: the version. D-077.

**Working folder:** `origin` is the public repository and `main` follows it. The private repository is the remote `private`, its history the branch `private-main`; the local `v0.1.0` tag was removed and tags of `private` are not fetched.

**Checks run (2026-12-12, on the uncommitted tree of this branch):**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1131 tests in 623.226s: OK (skipped=1)**, browser tests included.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 146 files already formatted. `uvx ruff@0.14.10 check --select F .`: All checks passed. `uvx mypy@2.4.1`: no issues found in 78 source files.
- `scripts\check_package.py --private-words <list>` on the working tree: 106 files read, 0 found.
- `npm run build` was not run: nothing in `frontend/` changed, and CI rebuilds `static/`.

**Trial package (2026-12-12; not the release package):** `build_windows.py --private-words <list>` from the uncommitted tree: 735 files read, 0 found; `dist\LaunchControl-0.1.1-windows-x64.zip`, 735 files, 16,373,898 bytes, SHA-256 `4a3b1647d91c5d9650ce2e4f3aeec42811a16411896fe1482e17383e56088431`. `smoke_package.py` on it: "All package smoke checks passed." Its `BUILD.txt` says the tree was modified, so it cannot be released.

CI passed on the public repository's 1dca2ff. The release itself is recorded above.

## Previous: the public repository (D-076)

**History check (2026-12-12):** the whole history of this repository was read with `check_package.py`'s rules and the owner's private words: 76 commits, the `v0.1.0` tag, 1,062 file versions, every message, 9 dangling local commits, the release notes and the logs of 36 CI runs. No token, key, data file or real user path. Found: the private project's name in five files (seven lines) since the baseline commit, and the owner's GitHub account name as the author of every commit and in every CI log.

**Owner decisions (2026-12-12):** a new public repository with a fresh history, under the present account; this repository stays private. All records are kept, reworded. The hours estimate leaves the build plan; the record counts stay. The copyright holder is the owner under the GitHub account name, as the LLC does not exist yet.

**Changed (working tree):** `CLAUDE.md`, `docs/spec/CLAUDE.md`, `docs/spec/01_Specification.md`, `docs/spec/03_Claude_Code_Build_Plan.md` and `docs/DECISIONS.md` (one line of D-070) no longer name the private project; the build plan no longer has the hours estimate. `LICENSE`, `NOTICE` and `README.md` name the account as copyright holder. D-076 added.

**Checks run (2026-12-12):**
- `scripts\check_package.py --private-words <list>` on a copy of all 257 tracked files: 257 files read, 15 found, all "path into a user's folder" in `tests/test_package_check.py`, `tests/test_playtests.py` and `tests/test_portable.py`: made-up names in test data. No private word.
- `.venv\Scripts\python.exe -m unittest tests.test_licences tests.test_package_check tests.test_release`: **Ran 85 tests: OK** (with `tests.test_packaging`, after the holder changed). The whole suite was not run: only documents changed.
- `scripts\check_package.py` on the working tree after the holder changed: with the private words, 106 files read, 3 found, the account name in `LICENSE`, `NOTICE` and `README.md`, as expected while it was on the list; `--without-private-words`: 106 files read, 0 found. After the owner took the account name off the list: with the private words, 106 files read, 0 found; on a copy of all 257 tracked files, the same 15 made-up paths in tests and no private word.

**Repositories (owner-approved, 2026-12-12):** these changes are c1e83e3, fast-forwarded into `main` and pushed. The private repository was renamed `launch-control-private`, as GitHub ignores case in names; it keeps the whole history, the `v0.1.0` tag and the 0.1.0 release. The public repository `launch-control`, under the same account, starts from one first commit that holds this tree and no earlier history; no tag and no release are in it. That first commit is c1fb142 there; it is 701323f here, with the same files. GitHub private vulnerability reporting is on in the public repository (owner-approved; LC-19b), so SECURITY.md's way of reporting works.

**CI (2026-12-12):** passed on the public repository's first commit and on 701323f here. The run on c1e83e3 here was cancelled when 701323f was pushed; the two differ only in this file.

**Not done:** a public release: a new version built from the public repository, as the 0.1.0 package names commit 8793082, which is not public. Until then the public repository has no package to download, though README.md describes installing one.

**Next:** the owner decides: a public release (a new version, docs/RELEASE.md), and which repository work continues in.

## Previous: LC-19c done — Launch Control 0.1.0 released (private; D-074, D-075)

**Released (2026-12-12):** the owner published the GitHub Release `v0.1.0` in the private repository at 2026-12-13T03:00:38Z (22:00 on 2026-12-12, Eastern). Its files: `LaunchControl-0.1.0-windows-x64.zip` (16,373,200 bytes) and its `.sha256`. The ZIP downloaded from the published release has SHA-256 `c9f46b5d3bff70c36c27f65db6f9fbf46c3730d4bf14522bc96e21f11614d962`, the one built, smoke-tested and tested in the virtual machine. The tag is on 8793082, whose own CI run failed (below); `main` is 47ad6bf, where CI passed.

**Step 8 (this commit, on `main`):** this evidence; `packaging/CHECKLIST.md` step 3 asks for a PDF or picture as the receipt (receipts do not accept text files, D-044); CHANGELOG.md's 0.1.0 entry says "The first version", as the release notes do. The entry at the tag still says "first public version".

**After the CI failure (owner, 2026-12-12):** published with the archive failure unexplained, and a line in the release notes' Known limitations: "An automated test of archiving a resource failed once on CI, and its cause is not known. If archiving a resource shows no "Archived" notice, reload the page and check the list." (D-075.) The checks of the notes with the private words: 0 found.

**CI fixes:** branch `lc-19c-ci-fixes` from `main` @ 8793082, committed as 47ad6bf. Tests only: no change to the program, the package, the schema or a dependency. CI on the branch (run 49055244608): **Ran 1131 tests in 939.536s: OK (skipped=1)**. `main` fast-forwarded to 47ad6bf and pushed; CI on `main` at 47ad6bf: success.

**Release evidence so far (docs/RELEASE.md; 2026-12-12)**
- Step 1: release candidate 8793082 (CHANGELOG dated 2026-12-12). Before it, `check_package.py` with the owner's private words, after the owner added a name to the list: 106 files read, 0 found.
- Step 2: the full suite on 8793082: **Ran 1123 tests in 600.674s: OK (skipped=1)**; the tree still clean afterwards.
- Step 3: `build_windows.py --private-words` (the owner's list): 735 files read, 0 found. `dist\LaunchControl-0.1.0-windows-x64.zip`, 735 files, 16,373,200 bytes, SHA-256 `c9f46b5d3bff70c36c27f65db6f9fbf46c3730d4bf14522bc96e21f11614d962`. `BUILD.txt`: 0.1.0, commit 8793082, "Source tree: clean".
- Step 4: `smoke_package.py`: all checks passed. `packaging/CHECKLIST.md` in a virtual machine (owner): VirtualBox 7.2.22 r175245; Windows 11 Version 26H2 (OS Build 26300.10251), evaluation; a standard local account; the ZIP copied in on a VHD. `where.exe` found no Python or Node (only the Microsoft Store alias, which opened the Store). SHA-256 in the machine matched. Steps 1 to 12 passed, as reported by the owner. Notes: no SmartScreen or Defender reaction (the ZIP came from a disk, so it had no mark of a download); in step 5 the second copy noticed the first and did not start. The first receipt in step 3 was a `.txt` file, which receipts refuse by design (D-044); the builder had said to use a Notepad file. Redone with an accepted file, and it was there after Quit and a restart.
- Step 5 (owner-approved): `main` fast-forwarded to 8793082; annotated tag `v0.1.0` there.
- Step 6: `release.py --private-words`: "Launch Control 0.1.0: every check passed."
- Release notes, edited at the owner's choice: not "public", an install section with the SHA-256, known limitations, file names in place of links, the Phase I wording. `check_package.py` with the private words on them first found the GitHub account name (on the list) in three links to files at `v0.1.0`; the owner chose plain file names; then 1 file read, 0 found.
- Step 7 (owner-approved): `git push origin main v0.1.0` (main 8f9eb2f..8793082). `gh release create v0.1.0 --draft --verify-tag` with the notes, the ZIP and its `.sha256`: a draft, not a prerelease. The ZIP downloaded from the draft has the same SHA-256; its notes are the notes file.
- **CI on `main` at 8793082 (run 49034079908): failed, 2 of 1123 tests** (the first CI run since LC-08d: nothing had been pushed). Every other step passed. The draft was held until the owner decided (published later, above).

**The two failures**
1. `BackupsAndTransfer.test_the_page_lists_the_backups_and_where_they_are`: **a test fault, fixed.** On the runner the temporary folder is given with the account's folder in its short form (`RUNNER~1` for `runneradmin`); the page shows the folder resolved (`state.DATA.resolve()`), in full. The test now compares with the resolved path.
2. `ResourcePages.test_write_preview_version_search_and_archive`: after Edit, Archive resource and the confirmation, the notice still showed the previous message ("The earlier text is the current one again.") 5 seconds later, instead of "Archived “Pricing”". **Cause not found; a known, intermittent failure.**
   - Here, about 20 runs all passed: the test alone; the browser's processor slowed 4× and 8× (20× fails elsewhere, earlier); 150 and 400 ms added to every request; the class in CI's order; the browser in UTC as on the runner.
   - On CI: the full suite failed once and passed once; the class alone passed 40 times in a row (a throwaway branch, `debug-lc19c-archive`, with temporary logging; deleted on GitHub and here). The failing run took as long as here, so it was not a slow machine.
   - The server's archive is one update without a backup; nothing in it depends on the time zone or the path. Not known: whether the confirmation never sent the request, the request was refused (409), or it succeeded and the notice did not change. If it is a race in the app, the worst a user sees is an archive that did not happen or no notice; nothing is lost.

**Changes on this branch**
- `tests/e2e_support.py`: **every browser test that fails prints what the browser did**: its last 80 requests and answers (status, method, path; the origin left out, tokens and fragments never shown) and the texts of the heading, the notice, the form and the question, on stderr. So the next failure seen only on CI explains itself in the log. Whether the test failed is read in tearDown from unittest's result, the only place that knows by then: `_outcome.success` is set again while tearDown runs (found by the new tests).
- `tests/test_e2e.py`: the backups folder compared resolved.
- `tests/test_e2e_diagnostics.py`, 8: a pass, a failure, an error, a skip, and another test's failure in the same result; no unittest outcome; the request lines (origin, token, fragment); the printed state after real requests (201, 404); only the newest kept; tearDown prints after a failure and not after a pass. With the first version of the check (`_outcome.success`) 2 of them fail.

**Commands and results (2026-12-12)**
- `test_e2e_diagnostics`: 8 OK. A forced failure of the resource test (wrong expected text, then restored) printed the state: the archive's `DELETE ...?revision=3` answered 200, the notice, the heading.
- ruff format, pyflakes rules, mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1131 tests in 628.675s: OK (skipped=1)**, browser tests included; no browser state was printed, as no test failed. (A comment in `test_e2e.py` and this file were reworded afterwards, so that they quote no path into a user's folder: `check_package.py` with the private words on the new text found it, then 0.)

**Not done:** the cause of the archive failure (the diagnostics print it at its next failure on CI). GitHub private vulnerability reporting (LC-19b) can, as far as known, only be turned on for a public repository. Before anything is made public, the whole history must be checked (docs/RELEASE.md, "Not part of a release"). The copyright holder is to be revisited before then.

**Next:** none planned in the build plan after LC-19. The owner decides what follows: a public release, Windows 10 or other browsers, or the archive failure if it recurs.

## Previous: LC-19c Release (D-074; release tools built and tested, committed on its branch)

**Release candidate (2026-12-12):** the commit that dates `## 0.1.0 — 2026-12-12` in CHANGELOG.md, on `lc-19c-release`, is the release candidate for 0.1.0 (docs/RELEASE.md, step 1). Before it, `check_package.py` with the owner's private words, after the owner added a name to the list: 106 files read, 0 found.

**Branch:** `lc-19c-release` from `lc-19b-docs` @ 607ee09. No schema, API, UI or dependency change.

**Owner decisions (2026-12-12):** a **private release**: a draft GitHub Release in the private repository, published by the owner; nothing public. The clean machine is a **VirtualBox** virtual machine from Microsoft's Windows evaluation image. The copyright holder stays "Robot Dinosaur Digital LLC" for 0.1.0. **`main` is fast-forwarded** to the release commit and tagged `v0.1.0` there.

**Changes**
- `scripts/build_windows.py`: `BUILD.txt` in the package (version, Git commit, and "clean" or "modified (not a release build)"); `source_state`, `build_text`, `read_build_text`. A modified tree is a changed tracked file or an untracked file that is not ignored.
- `scripts/release.py` (standard library): the release check, with the private words required. It checks the dated CHANGELOG entry, a clean tree, an annotated `v<version>` on HEAD that `main` contains, the ZIP against its `.sha256`, one folder with the program, and `BUILD.txt` against the tag's commit and a clean tree. It runs `check_package.py`'s checks with the private words on the unpacked ZIP and the working tree, and lists every failure. When everything passes, it writes `dist\LaunchControl-<version>-release-notes.md` and prints the `gh release create --draft` command. It publishes nothing.
- `scripts/check_package.py`: `files()` can read another tree (`root`), for the tests. `scripts/smoke_package.py`: checks `BUILD.txt`.
- `docs/RELEASE.md`: the eight steps (release commit, checks, build, smoke and virtual machine, `main` and the tag, release check, push and draft, evidence), who does each, and what is not part of a release. `packaging/CHECKLIST.md`: "In a virtual machine" (VirtualBox, standard account, no Guest Additions or shared folder, snapshot, network off; the files go in on a VHD made with Disk Management, because Windows cannot make the ISO the first version suggested without another tool), and `BUILD.txt` in step 1. `docs/DEVELOPMENT.md` and `packaging/README.txt` mention `BUILD.txt` and the release.
- Tests: `test_release.py`, 33. Changelog: the date and only its own text; "not yet released", no date or a wrong date refused; a shorter or missing version. `BUILD.txt`: round trip and anything else refused. In temporary Git repositories: the source state (clean, untracked, changed, ignored, outside Git) and the tag (good, missing, lightweight, not on HEAD, not in `main`, modified tree). ZIP: good, missing, checksum missing or wrong, two folders, no program, no or unreadable `BUILD.txt`, wrong version, commit or tree. Private words: found in the ZIP and in the tree, the words file's rules, the command line needs them. The whole check: passes, lists every failure, and reads the ZIP without a tag. The command; the documents. `test_licences.py` checks `docs/RELEASE.md`'s links. Five mutations of `release.py` (tag kind, tag on HEAD, `main`, clean build, date) each fail a test.

**Package (2026-12-12, development build from the uncommitted tree, `--without-private-words`):** `dist\LaunchControl-0.1.0-windows-x64.zip`, 735 files, 16,373,172 bytes, SHA-256 `0aa60ec683d18d06d21fe1e8e7eef0859fdc964c22aa20b0d958bddd71e5cfbd`; `BUILD.txt` names 607ee09 and "modified (not a release build)". It is not the release package.

**Commands and results (2026-12-12, `.venv` Python 3.12.16)**
- `test_release`, `test_licences`, `test_packaging`, `test_package_check`: 85 tests OK.
- ruff format, pyflakes rules and mypy: clean.
- `& (uv python find 3.12) scripts\build_windows.py --without-private-words`: 735 files read, 0 found; the ZIP above.
- `& (uv python find 3.12) scripts\smoke_package.py`: all checks passed, `BUILD.txt` included.
- `scripts\release.py` with a synthetic words file outside the repository: exit 1, three failures as expected (no CHANGELOG date, modified tree, no tag). With a file inside the repository: refused, exit 2.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1123 tests in 575.839s: OK (skipped=1)**, browser tests included. Afterwards the changed files went back from CRLF to LF line endings (a side effect of the editing); the 85 tests above, the format check and the pyflakes rules ran again: OK and clean.

**Not done:** the release itself, docs/RELEASE.md steps 1–8. Each needs the owner: approval of this commit and of the release commit; the private words for the build and the check; the virtual machine; approval to fast-forward `main`, tag, push and create the draft; publishing the draft. GitHub private vulnerability reporting is still the owner's to turn on (LC-19b).

**Next:** docs/RELEASE.md from step 1, the release commit (owner approves). LC-19c is committed as 3e3423c.

## Previous ticket: LC-19b Public docs and licence review (D-073; built and tested, committed on its branch)

**Branch:** `lc-19b-docs` from `lc-19a-template` @ 973715e. No schema, API, UI or dependency change. The package's spec excludes five build-time modules.

**Owner decisions (2026-12-12):** MIT. Copyright holder "Robot Dinosaur Digital LLC" for now, **to be revisited once development is complete**. Security reports through GitHub's private vulnerability reporting. Issues only, no pull requests yet. Downloading the upstream licence texts of the runtime's libraries (approved).

**Changes**
- `LICENSE` (MIT), `NOTICE`, `CHANGELOG.md` (0.1.0, not yet released), `SECURITY.md`, `CONTRIBUTING.md`.
- `README.md` rewritten as the public front page: install the package, run from source, "If startup fails" (unchanged), first project, data, documents, security, contributing, licence. The page-by-page guide moved unchanged to `docs/USER_GUIDE.md` (its first steps reworded as "Getting started"); the developer sections to `docs/DEVELOPMENT.md` (with "Licences", and "Scope and deviations" no longer says "no license granted").
- `docs/DEPENDENCIES.md`: every package of the three Python locks and the npm lock with version and licence, the runtime's C libraries, PyInstaller, and where each ends up. `docs/reviews/2026-12-12_LC-19b_licence_review.md`: method, findings, compatibility, residuals.
- `packaging/licenses/`: upstream notices of OpenSSL 3.5.10, libffi 3.8.2, zlib 1.4, Expat 2.9.0, liblzma (0BSD), SQLite (public domain), and CPython 3.12.16's list of incorporated software (libmpdec and others).
- `scripts/build_windows.py`: copies `LICENSE.txt`, `NOTICE.txt` and `licenses\runtime`; `licenses\README.txt` names each library with its version, licence and notice; stops on a bundled package that `requirements.lock` does not name (`bundled_distributions`, `check_bundled`), an unknown DLL (`runtime_libraries`) or an OpenSSL other than 3.
- `packaging/LaunchControl.spec`: excludes setuptools, pkg_resources, `_distutils_hack`, distutils and packaging. `packaging/README.txt` (Licence) and `CHECKLIST.md` (the two new files). `check_package.py` also reads `LICENSE`, `NOTICE`, `packaging/README.txt` and `packaging/licenses`.
- Tests: `test_licences.py`, 16 (MIT and one holder in LICENSE, NOTICE and README; the package ships both; no document says there is no licence; every Python and npm package with its locked version and licence; nothing listed that no lock or runtime has; every runtime library of the build listed with its licence; the compiled UI packages are those of `static/licenses.md`; shipped licences are permissive; every notice the build names exists and none is unused; each notice is the licence it claims; the public documents exist; every relative link and heading resolves; "If startup fails" is where bootstrap points; the changelog has the version). `test_packaging.py`: the inventory test rewritten, and 5 more (unknown DLL, OpenSSL 3, bundled packages by their files and metadata, a package without its licence, the excludes). `test_package_check.py`: the shipped list may name files below a folder.

**Found in the review** (details in the review):
1. Seven C libraries of the package had no notice: OpenSSL, libffi, SQLite, zlib, Expat, liblzma, libmpdec. `licenses\README.txt` said Python's `LICENSE.txt` covered them; python-build-standalone's does not. Fixed.
2. The program contained setuptools (127 modules with its vendored packages), packaging (16) and `_distutils_hack` from `.venv-build`, without their licences; nothing imports them. Excluded, and the build now stops on such a package. The ZIP went from 17.6 MB to 16.4 MB.
3. While rebuilding, the first version of the new check stopped on the packages' `.dist-info` folders, which are bundled as metadata; a folder now counts as its own distribution (tested).

**Package (2026-12-12, Windows 11 Home 10.0.26300, PyInstaller 6.22.3, Python 3.12.16):** `dist\LaunchControl-0.1.0-windows-x64.zip`, 734 files, 16,372,437 bytes, SHA-256 `c06c63dcd1e8d02146687fff2bcbf5bfe1bfb9726d8b21f645887b2539f9d1c6`. Built with `--without-private-words`; it replaces the ZIP that was checked with the owner's list (a copy of that one was kept outside the repository during this session). Run-time hooks in it: inspect, pkgutil, multiprocessing.

**Commands and results (2026-12-12, `.venv` Python 3.12.16)**
- `& (uv python find 3.12) scripts\build_windows.py --without-private-words`: first run stopped on the `.dist-info` check above; second run: `check_package.py` on the built folder, 734 files read, 0 found.
- `& (uv python find 3.12) scripts\smoke_package.py`: all checks passed, including a project from the template (the step LC-19a could not run).
- `scripts\check_package.py --without-private-words` on the working tree: 106 files read, 0 found.
- `test_licences`, `test_packaging`, `test_package_check`: 52 tests OK before the `.dist-info` fix, 24 packaging tests OK after it.
- ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1090 tests in 597.318s: OK (skipped=1)**, browser tests included.

**Not done or not verified:**
- `check_package.py` with the owner's private words, on the working tree and the new ZIP. If the list names the company, `LICENSE`, `NOTICE` and `README.md` now contain "Robot Dinosaur Digital LLC" on purpose, and the check will report them.
- GitHub private vulnerability reporting is not on until the owner enables it in the repository's settings.
- The liblzma version is not readable from the binary; it is taken from python-build-standalone's pins (5.8.5, 0BSD).
- `packaging/CHECKLIST.md` was not run again on the new ZIP; the smoke covers the program, not a new account.

**Next:** LC-19c: the release (clean virtual machine, the private words on the final ZIP, source tag, checksums, publishing). Revisit the copyright holder once development is complete.

## Previous ticket: LC-19a Template (D-072; built and tested, committed on its branch)

**Branch:** `lc-19a-template` from `lc-18d-package` @ 6a62975. No schema or dependency change. API: two routes added, `GET /api/v1/templates` and `POST /api/v1/templates/{t}/projects`.

**Owner decisions (2026-12-12):** LC-19 in three parts: (a) template, (b) public docs and licence review, (c) release. The template is a shipped project file that goes through the existing import. The licence of the app's own code is decided at (b).

**Changes**
- `templates/indie-game.json`: *Indie game, from prototype to release*. Six milestones (the release gate is *Release candidate*), 28 tasks in eight workstreams with 21 dependencies, six open and unscored risks, 12 release checks (6 of the gate, 3 launch-day, 3 support), one open decision, and a guide *How to use this template*. No days, estimates, scores or budget; tasks, two milestones and the launch and support lists are counted from the release.
- `launch_control/services/templates.py`: lists the templates; builds the rows in an empty database of the template's version, packs them as a project file in memory, reads it with `portable.read` (every import check), and adds it with new IDs and the details of the form. `portable.add` is the insert step that `commit` already had, now shared.
- `launch_control/api/templates.py`, `TemplateOut`; `docs/openapi.json` and `frontend/src/api-types.ts` regenerated.
- UI: **New project** has **Start from** (a blank project, or a template), and lists each template with its description. The empty page mentions templates. `static/` rebuilt.
- Package: `LaunchControl.spec` bundles `templates`; `check_package.py` reads it; `smoke_package.py` makes a project from a template.
- README (Templates; code layout), `packaging/README.txt` (First project).
- Tests: `test_templates.py`, 16 (list; details from the form; records, links, gate and times; nothing has a day, an estimate or a score; every record passes its page's create model; the release page's rules; editing; two uses share no ID; export and import again; the form's checks; unknown templates; session; an older template goes through the migrations; eight kinds of broken template; a cycle refused whole). `test_e2e.py`: a project from the template in the browser. `test_packaging.py`: `templates` must be in the spec.

**Found while testing:** the first template had release checks without a status and launch and support entries that were required. The schema's defaults are not the app's, and an import does not run the release page's rules. The new test of each record against its page's create model found both.

**Commands and results (2026-12-12, Windows 11, `.venv` Python 3.12.16, Node 24.24.0)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1069 tests in 572.464s: OK (skipped=1)**, browser tests included. After the README edits, the packaging, package-check and template tests again: 31 and 16, OK.
- `test_templates.py` failed 3 of 15 on its first run: the two template faults above, and a test that took JPY for a currency without minor units.
- `npm run build` (type check and build): clean. ruff format, pyflakes rules and mypy: clean.
- `scripts\check_package.py --without-private-words` on the working tree: 96 files read, 0 found.

**Not done or not verified:**
- The Windows package was not rebuilt, so `smoke_package.py`'s new step and the spec change have not run on a built package. A rebuild replaces `dist\LaunchControl-0.1.0-windows-x64.zip`, the ZIP checked with the private words.
- `check_package.py` ran without the private words on the working tree (the suite does the same). Run it with the list before (c).

**Next:** LC-19b: public docs and licence review. It needs the owner's choice of licence.

## Previous ticket: LC-18d Windows package (D-071; built, smoke-tested, clean-account checklist passed; committed on its branch)

**Branch:** `lc-18d-package` from `lc-18c-security` @ 628f318. No schema or API change. One build-only dependency (owner-approved): PyInstaller 6.22.3 in `requirements-build.lock`.

**Owner decisions (2026-12-11):** PyInstaller in one-folder mode; a ZIP of one folder, no installer; the clean test in a new standard Windows account on this PC; data folder permissions stay as documented.

**Changes**
- `packaging/LaunchControl.spec`, `scripts/build_windows.py` (standard library): `.venv-build` from both hashed locks, PyInstaller, `README.txt` and `licenses\` added, `check_package.py` on the folder, then `dist\LaunchControl-<version>-windows-x64.zip` and `.sha256`. The private words are required or left out on purpose, as in `check_package.py`.
- `packaging/README.txt` (install, start and stop, data, update, uninstall, antivirus and SmartScreen, checksum), shipped as `README.txt`. `packaging/CHECKLIST.md` for the clean-account test.
- `scripts/smoke_package.py`: the built ZIP in a path with spaces and non-ASCII, no Python on PATH, its own `LOCALAPPDATA`; `--smoke`, the startup link through a recorder set as `BROWSER`, a session, the page and UI, a project, an event in Europe/Berlin (time zone data in the package), no TCP connection outside the computer, a second copy refused (exit 3), Quit (exit 0), the folder replaced and the data still there, a wrong argument (exit 2) without waiting.
- App: `state.program_folders` (ROOT is `_internal` in the package, INSTALL the folder of the exe; the log redacts both); `launch_control.__version__` used by the log, health, the API and the build; `launcher.run` prints an unexpected error and, in the package with a real console, waits for Enter after a failure (`hold_window`, `typed_at_console`).
- `check_package.py`: `Administrator`/`ADMINI~1` (build paths in Python's, OpenSSL's and libffi's DLLs) and `Barney` (an example in Python's `ntpath`) are generic.
- Tests: `test_packaging.py`, 20; `test_package_check.py` plants the Administrator paths.

**Found while building:** the first check of the built folder found 47 paths into user folders: all the build machines of Python's DLLs and of pydantic-core (`Administrator`, `ADMINI~1`, `runneradmin`), and a docstring example; none of this computer. The recorder batch file failed on a non-ASCII path in cmd's code page; it now names its own folder. The ZIP order depended on Windows' case-insensitive path order; it is sorted by the names in the ZIP. `py.exe` is in `C:\Windows` on a computer with Python, so the smoke gives the program only `System32`.

Also found: the first console check used ctypes, which `test_security.py` forbids in the app's code (it can start programs); it now asks whether the output window has a size (`os.get_terminal_size`).

**Package (2026-12-11, Windows 11 Home 10.0.26300, PyInstaller 6.22.3, Python 3.12.16):** `dist\LaunchControl-0.1.0-windows-x64.zip`, 725 files, 17.6 MB (38 MB extracted), SHA-256 `b5b7d261dd73af93862d04debe1a343c6c780ee962f31d21e29b0716a3baaf3f`. Not committed (ignored). Two builds of the same source differ (17,554,154 and 17,554,010 bytes): PyInstaller's output is not byte-for-byte reproducible, which the README says.

**Commands and results (2026-12-11)**
- `py -3.12 scripts\build_windows.py --without-private-words`: `check_package.py` on the built folder, 725 files read, 0 found.
- `py -3.12 scripts\smoke_package.py`: all checks passed, on the final ZIP.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1052 tests in 558.698s: OK (skipped=1)**, browser tests included. The run before it failed once, on the ctypes check above.
- `scripts\check_package.py --without-private-words` on the working tree: 93 files read, 0 found.
- ruff format, pyflakes rules and mypy: clean.

**With the owner's private words (owner, 2026-12-12):** a list kept outside the repository.
- `scripts\check_package.py --private-words <list>` on the working tree: 93 files read, 0 found; on the built folder of the clean-account test: 725 files read, 0 found.
- A new build, `build_windows.py --private-words <list>`: 725 files read, 0 found. `dist\LaunchControl-0.1.0-windows-x64.zip`, 725 files, 17,553,258 bytes, SHA-256 `70a1f7c15a4750f6a6a95ff6935e32b64252d8ada75655831ac86b7da1e4539f`. It replaces the ZIP below, from the same source; `smoke_package.py` was not run on it.
- `py -3.12` no longer finds Python 3.12 on this computer: the 3.12.16 of `.venv` was installed by uv, which the `py` launcher does not list. The build ran with `& (uv python find 3.12) scripts\build_windows.py ...`; the README now says so.

**Clean-account test (owner, 2026-12-11/12):** `packaging/CHECKLIST.md` in a new standard (non-administrator) Windows 11 account on this PC, with the ZIP above. Checksum matched; steps 1 to 12 all passed, as reported by the owner: extract to a non-ASCII path without an administrator prompt, start and browser, project, task and expense with a receipt, offline, a second copy refused, Quit, restart, Ctrl+C, backup and restore, update by replacing the folder, data folder and log, uninstall. Not reported: the Windows build number, the output of `where.exe python node` and `py -0p`, and whether SmartScreen or an antivirus program said anything (none was mentioned).

**Not done or not verified:**
- The clean-account test ran on this PC, where `C:\Windows\py.exe` exists for every account; only a clean virtual machine shows that nothing of an installed Python is used (LC-19).
- Offline in the package was checked only as "no TCP connection outside this computer" while it ran; name lookups (UDP) were not watched. The same code runs offline in the browser suite (D-070).
- Not signed. No clean virtual machine (needed before a public release, LC-19). CI does not build the package (the spec keeps the packaging smoke separate). The C libraries in the runtime (OpenSSL, SQLite, libffi, the UCRT DLLs) are listed, but their licences are reviewed in LC-19.

**Next:** LC-19: public generic template, docs, licence review and release.

## Previous ticket: LC-18c Security (D-070; complete, committed on its branch)

**Branch:** `lc-18c-security` from `lc-18b-performance` @ 9560170. No schema, API, UI or dependency change; one header changed (below).

**Dependency check (2026-12-11):** `uvx pip-audit` 2.10.1 against `requirements.lock` (15 packages) and `requirements-dev.lock` (20): no known vulnerabilities. `npm audit` (npm 11.21.3, Node 24.24.0) against `frontend/package-lock.json`: 0 vulnerabilities, with and without development packages. Only package names and versions were sent.

**Changes**
- Offline: the server of the browser tests runs with outgoing connections and name lookups refused and printed (`tests/offline_guard.py`, installed by `tests/e2e_server.py`). Every browser test (`e2e_support.py`) now also fails on such a line, and on a request of a page outside the app's origin. The full browser run is therefore an offline run of every page and form those tests open.
- `scripts/check_package.py` (standard library): no private data in the files a package is made from, or in a built package. It refuses data files, tokens, paths into a user's folder, the account's name and the owner's private words, which are read from a file outside the repository.
- Content-Security-Policy: `form-action 'self'` added (`launch_control/api/app.py`).
- Tests: `test_security.py`, 11 (the guard refuses every way out and lets loopback through; the CSP of every kind of answer; no address to load in the compiled UI; no CORS for another site; no program started and no network module outside the launcher; a request to another origin and a refused load are both noticed in the browser). `test_package_check.py`, 12 (each kind planted, in text and binary files; whole words, any case, non-ASCII; the command line; the working tree is clean; an untracked file is read too).
- README: how to run the checks, and who can read the data folder.

**Found while testing:** a token followed by a byte above 127 in a binary file was missed, because the byte counts as a letter; tokens are now matched as ASCII. After the first full run, 9 browser tests failed on Edge's own downloads page (`edge://downloads-hub/`), which opens when a file is saved; the browser's own pages do not count as requests of the app.

**Review against spec §7.** Already covered by tests from earlier tickets: loopback only, Host and Origin, CSRF and session cookie (`test_session.py`, `test_request_guard.py`), one-time startup secret, no secrets or paths in logs (`test_validation_errors.py`, `test_startup.py`), project scope, length limits, sanitized Markdown, attachments as downloads, hostile archives (`test_portable.py`, `test_import_hardening.py`), token redaction in imports, no OpenTelemetry exporter. Added now: CORS, the whole policy, no program started, offline everywhere, no private data. Left:
- **Data folder permissions** (spec: "restricted to current user"). Measured: `%LOCALAPPDATA%\LaunchControl` can be read by the account, Administrators and SYSTEM only. A folder set with `LC_DATA` on another drive (here `F:\`) can be read by all users and changed by Authenticated Users. Documented in the README, not changed (D-070). Owner decision: whether the app should set permissions or warn.
- **SBOM and third-party notices for the Python packages:** for LC-18d or LC-19. `static/licenses.md` covers only the UI packages.
- **Secrets in an OS credential store:** nothing keeps a secret (GitHub is a file import, AI is copy and paste), so nothing to store.

**Commands and results (2026-12-11, Windows 11, `.venv` Python 3.12)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1033 tests in 519.996s: OK (skipped=1)**, browser tests included. The run before it had the 9 failures above.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, Python 3.11.1).
- `scripts\check_package.py --without-private-words`: 93 files read, 0 found. Over `tests` it finds the 13 synthetic user paths planted there, over `docs` nothing.
- ruff format, pyflakes rules and mypy: clean.

**Not done or not verified:** not run with the owner's private words (run since, on 2026-12-12, with nothing found: see LC-18d). CI has not run (nothing pushed). Git history was not scanned, only the files a package is made from. The package itself does not exist yet (LC-18d), so the check ran on the working tree. Only Microsoft Edge.

**Next:** LC-18d, the Windows package. It needs the owner's approval of a packaging tool and a clean Windows machine; run `check_package.py` with the private words on the built package.

## Previous ticket: Quit sometimes left the server running (D-069; complete, committed on its branch)

**Branch:** `lc-18b-performance`, on top of LC-18b. No schema, API, UI or dependency change.

**Cause:** when a browser drops an answer, asyncio's default event loop on Windows can fail while it closes that connection, and does not count it as closed. uvicorn then waits for it forever at the end. No connection was open in the runs that hung, so the earlier guess in this file (a browser connection that stays open) was wrong.

**Changes**
- `launcher.py`: the server runs on asyncio's selector event loop, which does not have this fault.
- Tests, in `test_startup.py`: Quit after a client dropped an answer (hangs every time without the fix), and Quit while a backup of 4 seconds is running (it is finished and answered, and the data folder stays locked until then). The second one fails with `timeout_graceful_shutdown=3`, which was the first idea for a fix.

**Commands and results (2026-12-11, Windows 11, `.venv` Python 3.12.16)**
- `test_restore_then_quit`, old and new code in turn, 80 runs each: the old code hung 9 times, the new code never.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1010 tests in 525.507s: OK (skipped=1)**, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed, with Python 3.11.1. ruff format, pyflakes rules and mypy: clean.
- Ctrl+C and Ctrl+Break in a console stop the server as before.

**Not done or not verified:** CI has not run (nothing pushed). The times of LC-18b were not measured again with the other event loop. Seen in the code, older than this fix and left: after Ctrl+C, unlike after Quit, the data folder is unlocked without waiting for a daily backup that is still being written (the program itself does wait for it before it ends).

**Next:** LC-18c, security.

## Previous ticket: LC-18b Performance (D-068; complete, committed on its branch)

**Branch:** `lc-18b-performance` from `lc-18a-accessibility` @ cec5ff3. No schema, API or dependency change.

**Measured with `scripts/measure_performance.py`:** 10 synthetic projects with 10,000 tasks each, one of them with 50,000 reports and rows in every table (a database of 253 MB), the real launcher, HTTP and Edge. Windows 11, Ryzen 7 3700X, 2026-12-11.

| What | Target | Before | Now |
|---|---|---|---|
| Overview, first start of the day | 2 s (spec §9) | 13.2 s | 0.7 s |
| Overview, later starts | 2 s (spec §9) | 2.0 s | 0.7 s |
| Feedback list, and with filters | 500 ms (spec §9) | 0.5 to 1.1 s | 0.24 to 0.36 s |
| **Feedback search** | 500 ms (spec §9) | 1.3 to 1.4 s | **0.56 to 0.69 s, still over** |
| Feedback themes | 500 ms (spec §9) | 0.74 s | 0.39 s |
| Creators | 500 ms (spec §9) | 1.4 s | under 0.04 s |
| Content search | 500 ms (spec §9) | 0.75 s | under 0.04 s |
| All other lists | 500 ms (spec §9) | up to 0.42 s | up to 0.17 s |
| Slowest page, from the click | 1 s (our own) | Time, 2.2 s | Feedback, 0.85 s |
| First change of the day, sent at once | none | not measured; it waited for the same backup | 6.7 s |

**Causes, and changes**
- The daily backup held up every request. It is written beside them now; only a request that can change something waits. Backups are compressed at the lowest level. Quit waits for a backup that is being written, and a start removes one that was not finished.
- Creators, content, campaigns and decisions read other records again for each of theirs. They are grouped once.
- Lists of reports and themes were gone through once for the total and once for the page (`pagination.page(row=...)` does it once), with 2 MB of memory for the database (64 MB now).
- The timer on the Time page waited for every open task. Until they are there, the choice of a task says that the list is loading.
- Tests: 8 new ones: 4 in `test_performance.py` (the work of each list in a project and in one twice the size, counted in steps of SQLite; pages are the same with and without `row`), reading and changing during the daily backup, an unfinished backup, two contacts on one day, and the timer in the browser. The shutdown test also checks that the data folder stays locked until the backup is written.

**Commands and results (2026-12-11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK, and a second build gave the same `static/`. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1008 tests in 594.885s: OK (skipped=1)**, browser tests included. The run before it had 2 errors: a mistake in the new browser test, which was corrected, and the fault in Quit below.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Old and new code gave the same answers on the large project: 98 requests with 1,181 pages, and after the last changes 34 requests with 201 pages.
- `test_performance.py` with the code of LC-18a fails, and names the lists for creators, content, campaigns and decisions.

**Known defect at the time, fixed since (D-069):** Quit sometimes left the server running, and `test_restore_then_quit` failed then.

**Not done or not verified:** CI has not run (nothing pushed); one computer only, with nothing else running; only Microsoft Edge; not tried with the owner's data. The search in feedback stays over the target: getting under it needs a search index, which is a schema change. The Roadmap and Release pages load every task that is counted from the release (1,900 here, 0.85 s). Import, export and restore were not measured again (see LC-17). The synthetic project has a running timer, so the Time page was measured without its list of tasks to choose from.

**UI builds:** Node 24 is not on PATH. The approved 24.24.0 copy is still in an earlier session's temporary folder (see LC-12a).

**Next:** LC-18c, security: dependency check, offline, no private data in the package.

## Previous ticket: LC-18a Accessibility (D-067; complete, committed on its branch)

**Branch:** `lc-18a-accessibility` from `lc-17-portable` @ 1672a9f. No schema, API or dependency change.

LC-18 is built in four parts: (a) this one; (b) performance with 10,000 tasks and 50,000 reports; (c) security: dependency check, offline, no private data in the package; (d) the Windows package, which needs the owner's approval of a packaging tool and a clean Windows machine to test on.

**Found by measuring every page and 65 of the forms, and fixed**
- The message of an action was at the top of the page only. After a button further down, nobody saw whether it worked or failed. It stays in view now, has **Dismiss**, and goes away with the page it was about.
- The edges of fields and buttons had a contrast of 2.5 (3 is needed), the hints inside search fields 2.7 (4.5 is needed).
- Buttons that a screen reader could not tell apart, such as 74 times "Edit" on the Tasks page: tasks, milestones, recurring tasks and archived projects now say which one, as the other pages did.
- At 200% zoom, a chosen page began at the bottom edge of the window, and the month of the Calendar cut its titles off. The page starts at the top now, and the Calendar opens as an agenda. At 400% zoom the Feedback page scrolled sideways.
- Headings that skipped a level (Tasks, Feedback, Archived projects), checkboxes of 13 px, a refused field that did not point to its message, one browser title for all pages, chart labels in Windows high contrast, and the current page marked by little more than a colour.

**Changes**
- UI: `main.tsx`, `style.css`, `app-context.ts`, `dialogs.tsx` and small changes in the pages named above.
- Tests: 9 in `test_accessibility.py`, with the checks in `accessibility_audit.js`: every page at 1280, 640 and 320 px, the forms at 640 px, the focus on every control, messages, and that the checks find planted problems.

**Commands and results (2026-12-11, Windows 11, Ryzen 7 3700X, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK, and a second build gave the same `static/`. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 1000 tests in 597.454s: OK (skipped=1)**, browser tests included. The run before it had 4 errors: three browser tests looked for buttons by their old names and were changed, and the fault in Quit below.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: messages at 1280 and 640 px, the Calendar at 640 px, a form with checkboxes at 1280 px, Feedback at 320 px, Tasks in Windows high contrast (emulated).

**Known defect at the time, fixed since (D-069):** Quit sometimes left the server running, and `test_restore_then_quit` failed then.

**Not done or not verified:** not tried with a screen reader, and not by somebody who depends on one; 200% and 400% zoom are windows of a half and a quarter of the width, not the browser's own zoom; only Microsoft Edge; CI has not run (nothing pushed). Seen but left: a message of the server can name a field by its name in the API instead of its label ("title: String should have at least 1 character"); titles in the month of the Calendar are cut off when they are long (the entry opens with the whole title). In spec §3 but never built, and not part of this: a light theme, global search, quick add and keyboard shortcuts. The owner decides whether v1.0 needs them.

**UI builds:** Node 24 is not on PATH. The approved 24.24.0 copy is still in an earlier session's temporary folder (see LC-12a).

**Next:** LC-18b.

## Previous ticket: LC-17 Project file and backups page (D-066; complete, committed)

**Branch:** `lc-17-portable` from `lc-16a-time` @ fc79725. No schema or dependency change.

**Changes**
- API: `GET /exports/{id}/file` (the project file, with or without attached files); `POST /project-imports`, `.../parts`, `.../preview` and `.../commit`, and `DELETE /project-imports/{id}`; `GET /storage` (where the data and the backups are). Rules are in `services/portable.py`, `services/portable_rules.py` and `services/uploads.py`.
- UI: the page **Backups and transfer** (`frontend/src/transfer.tsx`), which also works before there is a project: import a project file, every backup with **Restore**, and the folders. **Export project** asks what to save. **Restore backup** is no longer in the sidebar.
- Tests: 45 in `test_portable.py` with a synthetic project that has rows in every table (`tests/fixtures/full_project.py`): round trip into an empty installation with every page read, copies, files of database versions 1 to 6, newer files, damaged and hostile files (random changes, archive bombs, path traversal, wrong checksums, values, references and circles), a failure at each table, a killed process, uploads, project isolation. 4 browser tests. Four older browser tests follow the moved buttons, and the contract test knows the new download.
- Found with a script that is not in the repository: it put an empty value and 20 others, such as extreme dates and numbers, into each column whose rule accepts them, imported the file and read every page. A post with a time zone but no time, and a playtest without its tester, were accepted and then broke a page. Both are refused now, with tests; the script was not run again after that.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK, and a second build gave the same `static/`. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 991 tests, OK (skipped=1)**, 471 s, browser tests included. After three small changes to texts in the UI, the browser, contract, UI and project file tests were run again: 136, OK.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- A project with 10,000 tasks and 50,000 reports, in the browser while the test suite was running: export 5.6 s (a file of 1.5 MB, because the synthetic texts are all the same), sending and checking 4.6 s, import 8.0 s. No other change can be saved during the import.
- A project with 12 receipts of 7.9 MB, in the browser: export 1.1 s (95 MB), sending and checking 6.4 s, import 1.4 s. With one receipt more, the export is refused with the reason.
- Checked by eye with synthetic data: the page at 768 and 1280 px (at 375 px only measured: it does not scroll sideways), the export question and the import preview at 1280 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, on a second computer, a screen reader or another browser. "Another computer" was an empty data folder on this one. Not offered: merging, several projects in one file, uploading or deleting backups, another place for backups, CSV, Markdown or calendar export.

**Next:** LC-18.

## Previous ticket: LC-16b Import from GitHub (D-065; complete, committed on its branch)

**Branch:** `lc-16a-time`, on top of LC-16a. No schema or dependency change: GitHub's last state is kept in the table `imports`. The owner decided on an import of a file, without a connection or a token.

**Changes**
- API: `POST /projects/{id}/github-import/preview` and `/commit`. Rules are in `services/github.py`.
- UI: **Import from GitHub** at the bottom of the Issues page (`frontend/src/github-import.tsx`): the commands that save the file, what each label becomes, the new items, and what changed on GitHub beside what is here.
- Tests: 34 in `test_github_import.py` with synthetic entries from `tests/fixtures/github_export.py` (the mapping, closed items, changes on either side, conflicts, target days, older files, archived records, damaged and hostile files, pasted tokens and accounts, a failure partway, imports at the same time, project isolation, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK, and a second build gave the same `static/`. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 942 tests, OK (skipped=1)**, 398 s, browser tests included, with LC-16a and LC-16b together.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- The two commands on the page were run with `gh` 2.106.1 in `cmd`, against a local server with synthetic pages and a dummy token: two pages, the second command added to the same file, non-ASCII text. The file was read correctly.
- The reader was run on a few public issues and milestones that GitHub's API gives without an account; nothing of them was kept.
- 5,000 issues in a file of 7.8 MB, one request each (inside the test client): preview 0.7 s, import 0.7 s, preview with 5,000 changes 0.6 s, taking all of them 1.3 s.
- Checked by eye with synthetic data: first import at 1280 px, a conflict at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's repository or data, a screen reader or another browser. The commands were not run against GitHub itself. Not offered: comments, assignees, pull requests, sub-issues, changing a label's rule for items that are already here, linking an issue (defect) to a GitHub milestone (defects have no milestone here), a link from a record back to GitHub, writing to GitHub.

**Next:** LC-17.

## Previous ticket: LC-16a Time tracking (D-064; complete, committed on its branch)

**Branch:** `lc-16a-time` from `lc-15c-launch-support` @ d4c6176. No schema or dependency change: the table `time_sessions` existed.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/time-sessions`; `POST .../{id}/stop`; `GET` and `POST /projects/{id}/timer`; `GET /projects/{id}/time-summary` and `/time-by-task`. Rules are in `services/time_sessions.py`. The figures of a weekly review have `minutes_recorded`.
- UI: Time page (`frontend/src/time.tsx`), which can be hidden per project: the timer, totals, time by task beside the estimate, and sessions. A running timer is on the Overview. A weekly review shows the time recorded in its week.
- Tests: 33 in `test_time_sessions.py` (the stored timer, one timer also when started at the same time, a forgotten timer, clock changes, refused input, overlaps, periods in the user's time zone, weekly figures, project isolation, revision conflicts, backup and restore), 2 browser tests (a reload and a second tab, the overlap question).

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 907 tests, OK (skipped=1)**, 393 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- 20,000 synthetic sessions and 10,000 tasks in one project, one request each (median of 5, inside the test client): list 150 ms, search 140 ms, totals 92 ms, time by task 78 ms, timer 16 ms.
- Checked by eye with synthetic data: the Time page at 768 and 1280 px, both forms at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. No real timer was left running for hours: longer times were tested with a set clock or a corrected start. Not offered: a warning about a timer running in another project, the recorded time on a task's own card, pausing the timer (stop it and start again, or enter less time worked), CSV export of sessions, bringing back an archived session.

**Next:** LC-16b, the optional GitHub read adapter.

## Previous ticket: LC-15c Launch day and support (D-063; complete, committed on its branch)

**Branch:** `lc-15c-launch-support` from `lc-15b-release` @ df41adf. No schema or dependency change: it uses the columns of migration 0006 (D-061).

**Changes**
- API: `/projects/{id}/release-checks` has three lists by `kind`: `gate` (the default), `launch` and `support`, with `relative_days` for the last two, and an `overdue` filter. An answer has the day of an open entry, worked out from the release (`due_date`, `tentative`, `overdue`). `/rebaseline/preview` and `/rebaseline/commit` list and count these entries, and the calendar feed has the open ones. Rules are in `services/release_checks.py` and `services/release.py`.
- UI: **Launch-day checklist** and **Support reviews** on the Release page (`frontend/src/release-checks.tsx`, which now has all three lists), the entries on the Calendar, and what is open after its day on the Overview.
- Tests: 22 in `test_launch_support.py` (what each list accepts, the planned and the actual day, a preview that no longer fits, only open entries move, a failure partway, the last year the app knows, project isolation, revision conflicts, backup and restore), 1 browser test. Three older tests were changed: two expected the API to refuse the other lists, one an audit entry without `release_checks`.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 872 tests, OK (skipped=1)**, 356 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the Release page at 768 and 1280 px, the form at 768 px, the Overview and the Calendar at 1280 px. The two new calendar colours have a contrast of 7.5 with white text.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: a time of day for a launch step, another order within a day, linking an entry to a task or issue, the day on which an entry was done (only the audit log has it), bringing back an archived entry.

**Next:** LC-15 is complete, and with it the tickets of delivery gate C (LC-12 to LC-15). Then LC-16: time tracking, and the optional GitHub read adapter, which needs the owner's decision because it would make connections to the internet.

## Previous ticket: LC-15b Release page (D-061, D-062; complete, committed on its branch)

**Branch:** `lc-15b-release` from `lc-15a-analytics` @ 7d3ebc6. **Schema change, approved by the owner:** migrations `0006_release_plan.sql` (three columns, committed as 8f48e73) and `0007_planned_release_days.sql` (no new column: stored release days become planned days). Database version 7. No dependency change.

**Changes**
- API: list, create, edit and archive `/projects/{id}/release-checks` (rules in `services/release_checks.py`). `/rebaseline/preview` and `/rebaseline/commit` take `actual_release_date` as well as `release_date`, which is now the planned day. Projects show `planned_release_date`. Passing the release gate is refused while a required check is open, and the review history has `waived_checks`.
- UI: Release page (`frontend/src/release-page.tsx`), which can be hidden per project: the planned and the actual day, the release gate with its review, what blocks the release, and the checklist. The Overview and the Roadmap ask about a planned day that has passed. The Settings page shows both days.
- Tests: 28 in `test_release_checks.py` (the two days, future days refused, a preview that no longer fits, evidence and waivers, the gate, project isolation, revision conflicts, backup and restore), 1 for the upgrade of stored days, 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 849 tests, OK (skipped=1)**, 307 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the page at 768 and 1280 px, the empty page at 1280 px, the form and the Overview at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); the upgrade was not tried with the owner's data; not tried with a screen reader or another browser. Not offered: files as evidence of a check (name or link them in the text), another order of the checks, linking a check to a task or issue, bringing back an archived check.

**Next:** LC-15c: the launch-day checklist and the support reviews, as the lists `launch` and `support` of `release_checks`, with days counted from the release (D-061). The columns are there, so it needs no schema change. Recording the actual launch is done here.

## Previous ticket: LC-15a Analytics (D-060; complete, committed on its branch)

**Branch:** `lc-15a-analytics` from `lc-14a-ai-suggestions` @ a5b9a3c. No schema or dependency change. The commit also has the record of D-059 (LC-14b left out).

LC-15 is built in three parts: (a) this one; (b) the Release page: gate checklist, evidence, blocking issues and licenses; (c) launch-day checklist, actual launch and support reviews.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/metrics`; `GET .../metric-series` and `.../metric-chart`; `POST .../metric-import/preview` (writes nothing) and `.../metric-import/commit`. Rules are in `services/metrics.py`.
- UI: Analytics page (`frontend/src/analytics.tsx`), which can be hidden per project: series, chart (`chart.tsx`), observations, and the CSV import (`metric-import.tsx`).
- Tests: 30 in `test_metrics.py` (unknown is not zero, denominator validation, one value for each day also when entered at the same time, 17 kinds of rejected rows, an import that fails halfway, what changed since the preview, project isolation, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 819 tests, OK (skipped=1)**, 356 s, browser tests included. A run before it had one failure, in the new browser test: the chart kept its old width for a moment after the window got narrower. Its width is capped in the CSS now.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b), before that last change of the CSS.
- 50,000 synthetic observations in 20 series (median of 5, inside the test client, while the test suite was running): list 135 ms, one series 52 ms, all series 73 ms, chart 53 ms, preview of a file with 365 rows 392 ms.
- Checked by eye with synthetic data: the page, the chart by value and by rate, and the import with rejected rows at 768 and 1280 px, the form at 768 px. The colour of the line passed a contrast check against the page.

**Not done or not verified:** no file from a real store was imported, so which of them need the columns chosen by hand, or have days in another form, is not known. CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: several series in one chart, a period for the chart, importing several value columns at once, taking back an import (except by restoring the backup made before it), renaming a whole series, CSV export, observations on the Overview.

**Next:** LC-15b, the Release page. The owner decided on its schema (D-061).

## Previous ticket: LC-14a Suggestions by an AI, by copy and paste (D-058; complete, committed on its branch)

**Branch:** `lc-14a-ai-suggestions` from `lc-13c-feedback` @ b834c8a. No schema or dependency change.

LC-14 is built in two parts: (a) this one, without any network; (b) an optional connection to a provider, which the owner left out for now (D-059).

**Changes**
- API: `POST /projects/{id}/feedback/{id}/analysis-preview` (the exact text for the AI; writes nothing), `POST .../analyses` (keeps a checked answer), `POST .../analyses/{id}/reject`. A report lists its `analyses`; saving a review with `analysis_id` and `analysis_revision` marks that suggestion as used. **Remove text** also deletes the suggestions. Rules are in `services/analyses.py`.
- UI: **Ask an AI** on each report and the suggestions below it (`frontend/src/ai-suggestion.tsx`); the review form can start from a suggestion. `FormDialog` takes an introduction, and text fields with a copy button.
- Tests: 22 in `test_ai_suggestions.py` (hostile and invisible text, 23 malformed answers, made-up excerpts, the text the user saw, an obedient AI changes nothing, simultaneous decisions, privacy also in the database file, project isolation, backup and restore, no network), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 788 tests, OK (skipped=1)**, 370 s, browser tests included. Two docstrings were reflowed after that run; the feedback, suggestion, contract and UI file tests were run again and passed.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- 50,000 synthetic reports, half of them reviewed: first list page 358 ms without suggestions and 392 ms with 25,000 of them (median of 5, inside the test client, so not comparable with the LC-13c figures).
- Checked by eye with synthetic data: the page at 768 and 1280 px, the form for the answer and the review form at 768 px.

**Not done or not verified:** no real AI was asked, so how often an AI keeps to the asked form is not known. The copy button was tested with a stand-in for the clipboard. CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: asking about several reports at once, suggested themes, summaries of other pages (spec §4, AI assistant).

**Next:** LC-15, analytics, release readiness, and the launch and support checklist. LC-14b, the optional connection to a provider, is left out for now by the owner (D-059): copy and paste covers the need, and the build plan allows optional integrations to be deferred. LC-14 is complete.

## Previous ticket: LC-13c Feedback (D-057; complete, committed on its branch)

**Branch:** `lc-13c-feedback` from `lc-13b-playtests` @ b3d43a1. No schema or dependency change. This completes LC-13.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/feedback`; `POST .../{id}/task` (a task for an approved action) and `POST .../{id}/remove-text` (for privacy, for good); `GET /projects/{id}/feedback-summary`; list, create, edit and archive `/projects/{id}/themes`. Rules are in `services/feedback.py`.
- `repository.db()` sets `secure_delete`, so deleted and replaced content of every record is overwritten in the database file.
- UI: Feedback page (`frontend/src/feedback.tsx`), which can be hidden per project: filters, reports, their review, and themes. `FormDialog` has read-only text areas.
- Tests: 25 in `test_feedback.py` (text kept exactly, duplicates also when entered at the same time, sentiment apart from severity, review rules, themes and what they are based on, removing a text also from the database file, project isolation, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 765 tests, OK (skipped=1)**, 316 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- 50,000 synthetic reports, half of them reviewed, one request each: list 558 ms, search 736 ms, filters 611 to 626 ms, summary 351 ms, 30 themes 746 ms, add 155 ms, edit 62 ms. **The lists are above the target of 500 ms (spec §9).** An index would need a schema change; not done.
- Checked by eye with synthetic data: the page at 768 and 1280 px, the review form at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: importing a CSV of feedback (spec §6), making an issue from a report, showing a report on its linked task or issue, reviewing several reports at once, bringing back archived reports and themes, removing the text of an archived report, unreviewed feedback on the Overview.

**Next:** LC-14, feedback themes and the optional AI adapter. Themes by hand exist now, so LC-14 is the adapter: preview and consent, checked output, and analyses beside the manual one.

## Previous ticket: LC-13b Playtests (D-056; complete, committed on its branch)

**Branch:** `lc-13b-playtests` from `lc-13a-issues` @ b4fd9c8. No schema or dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/playtests`; `GET /projects/{id}/playtest-summary` (sample size and figures, for one build or all); `POST /projects/{id}/playtest-report` (writes nothing). Rules are in `services/playtests.py`, the removal of personal details in `services/redaction.py`. `services/links.py` now links records to issues too.
- UI: Playtests page (`frontend/src/playtests.tsx`), which can be hidden per project: sample, sessions, and the redacted report with its preview.
- Tests: 25 in `test_playtests.py` (observed apart from reported, planned sessions, tester codes, sample sizes, the report and what it removes, long texts, project isolation, simultaneous edits, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 739 tests, OK (skipped=1)**, 287 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the page with a report at 768 and 1280 px, the form at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. The report cannot recognize names: the user has to list them. Not offered: several testers in one entry, planned sessions on the calendar, recordings or other files, bringing back an archived session, showing on an issue in which sessions it was seen, making an issue from a session, deleting a tester's data for good (spec 02, privacy deletion).

## Previous ticket: LC-13a Issues and the critical gate (D-055; complete, committed on its branch)

**Branch:** `lc-13a-issues` from `lc-12c-creators` @ 6c85311. No schema or dependency change.

LC-13 is built in three parts: (a) this one; (b) playtests; (c) the manual feedback workflow.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/issues`; `POST .../{id}/files`; `GET` (download) and `DELETE` `/projects/{id}/issue-files/{id}`. A milestone review takes `issue_reason` and `accepted_issues`, and the review history returns `issue_reason` and `critical_issues`. Rules are in `services/issues.py`; the gate's check of assets and issues is `release_override` in `services/gates.py`.
- UI: Issues page (`frontend/src/issues.tsx`), which can be hidden per project; a second reason field in the review of the release gate; **Unresolved issues** and **Critical issues** on the Overview; critical issues in the release gate notices.
- Tests: 25 in `test_issues.py` (closing and reopening, duplicates also when linked at the same time, order and filters, files, project isolation, backup and restore, the gate also against a simultaneous new issue), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 713 tests, OK (skipped=1)**, 291 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the Issues page at 768 and 1280 px, its form, the review form and the release gate at 768 px, the Overview at 1280 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: the history of an issue in the app (it is in the audit log), bringing back an archived issue, issue counts in the weekly review's figures, showing an issue on its linked task, videos or save files as evidence.

## Previous ticket: LC-12c Creators and outreach (D-054; complete, committed on its branch)

**Branch:** `lc-12c-creators` from `lc-12b-marketing-calendar` @ 7373e2f. No schema or dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/creators` and `/outreach`; the list of creators takes `suggested`, `follow_up_due`, `opted_out` and `ai_policy`. Rules are in `services/creators.py`.
- UI: Creators page (`frontend/src/creators.tsx`), which can be hidden per project, and a notice for due follow-ups on the Overview.
- Tests: 21 in `test_creators.py` (policy with its source, opt-out also against a simultaneous contact, drafts, follow-ups, one creator per contact, project isolation, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 687 tests, OK (skipped=1)**, 282 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the page at 768 and 1280 px, the creator form at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: deleting a creator's personal data for good (spec 02, privacy deletion), bringing back archived entries, an opt-out across projects, follow-ups on the calendar, links between contacts and campaigns.

## Previous ticket: LC-12b Campaigns and posts on the calendar and the Overview (D-053; complete, committed on its branch)

**Branch:** `lc-12b-marketing-calendar` from `lc-12a-marketing` @ 3b2a85e. No schema or dependency change.

**Changes**
- API: `GET /projects/{id}/calendar` also returns campaigns, planned posts and published posts, and takes `today`; `GET /projects/{id}/campaigns` takes `open`. The feed moved from `services/events.py` to `services/calendar.py`.
- UI: campaigns and posts on the Calendar (open, drag, one agenda entry per campaign; long agenda titles wrap), and on the Overview a notice for overdue posts and a **Marketing** part with what comes next.
- Tests: 9 in `test_marketing.py` (open ends, planned and published days, overdue by the user's day, edges of a period, paging, project isolation, nothing cascades), 4 browser tests.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 665 tests, OK (skipped=1)**, 254 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the calendar by month at 768 and 1280 px, by week at 1280 px, the agenda and the Overview at 768 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: new campaigns or posts from the calendar, filters on the calendar, campaigns and posts by month only, ICS export (spec §4, still open from LC-08).

## Previous ticket: LC-12a Marketing: campaigns, content and posts (D-052; complete, committed on its branch)

**Branch:** `lc-12a-marketing` from `lc-11c-weekly-review` @ 5e803b7. **Schema change, approved by the owner:** migration `0005_post_timezone.sql` (database version 5). No dependency change.

LC-12 is built in three parts: (a) this one; (b) campaigns and posts on the calendar and the Overview; (c) creators and outreach.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/campaigns`, `/content` and `/posts`. Rules are in `services/marketing.py`. `services/links.py` now links records to assets too.
- UI: Marketing page (`frontend/src/marketing.tsx`), which can be hidden per project. The question which of two equal clock times is meant is shared with events (`saveTimed` in `event-form.tsx`).
- Tests: 23 in `test_marketing.py` (several posts for one piece of content, time zones and clock changes, overdue posts, results, project isolation, simultaneous edits, backup and restore), 1 browser test. The upgrade tests now go from version 1 to 5 and include a stored post.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 652 tests, OK (skipped=1)**, 243 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: the page at 768 and 1280 px, the post form at 768 px.

**Not done or not verified:** the upgrade has not run on the owner's database; it runs at the next start and makes a verified backup first. CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: a history of results (only the latest counts are kept), bringing back archived entries, a check of asset rights before publishing (they are shown, nothing is refused).

**UI builds:** Node 24 is not on PATH. The approved 24.24.0 copy is in an earlier session's temporary folder and may be cleaned up; then it has to be downloaded again, with owner approval.

## Previous ticket: LC-11c Weekly review (D-051; complete, committed on its branch)

**Branch:** `lc-11c-weekly-review` from `lc-11b-decisions` @ 039ae80. **Schema change, approved by the owner:** migration `0004_review_minutes.sql` (database version 4). No dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/reviews`; `POST .../{id}/finish` stores the figures; `POST .../{id}/unarchive`. Rules are in `services/weekly_reviews.py`.
- UI: Reviews page (`frontend/src/weekly.tsx`), which can be hidden per project, and a **Weekly review** part on the Overview.
- Tests: 16 in `test_weekly_reviews.py` (figures unchanged by later edits, local week limits, one review per week, simultaneous saves, project isolation, backup and restore), 1 browser test. The upgrade tests now go from version 1 to 4 and include a stored review.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 628 tests, OK (skipped=1)**, 248 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- Checked by eye with synthetic data: a finished review and the form at 768 px, the list and the Overview at 1280 px.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: hours from a timer (LC-16), the history of corrections in the app (it is in the audit log), comparing weeks, making tasks from priorities.

## Previous ticket: LC-11b Decisions (D-050; complete, committed on its branch)

**Branch:** `lc-11b-decisions` from `lc-11a-resources` @ ade756a. No schema or dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/decisions`; a new decision with `supersedes_id` and `supersedes_revision` replaces an earlier one. Rules are in `services/decisions.py`. `services/links.py` now links records to milestones as well as tasks.
- UI: Decisions page (`frontend/src/decisions.tsx`), which can be hidden per project, and a notice for passed revisit dates on the Overview.
- Tests: 20 in `test_decisions.py` (superseding, refusals that change nothing, simultaneous successors, archiving the latest, project isolation, backup and restore), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 611 tests, OK (skipped=1)**, 219 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- The Decisions page was checked by eye at 768 and 1280 px and its form at 768 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: the history of corrections in the app (it is in the audit log), bringing back an archived decision, showing a decision on its linked milestone or task, revisit dates on the calendar.

## Previous ticket: LC-11a Resources (D-049; complete, committed on its branch)

**Branch:** `lc-11a-resources` from `lc-10c-risk-register` @ 6797fde. No schema or dependency change.

**Changes**
- API: read, create, edit and archive `/projects/{id}/resources/{id}`; `GET .../versions` and `.../versions/{id}`; `POST .../files`; `GET` (download) and `DELETE` `/projects/{id}/resource-files/{id}`; `GET /projects/{id}/resource-tags`. The list takes `q` and `tag`, and no longer returns the text. Rules are in `services/resources.py`.
- UI: the Resources page (`frontend/src/resources.tsx`) with reading, editing, versions, tags, search, files and linked tasks. Markdown is shown by `frontend/src/markdown.tsx`; forms have a Markdown field with a preview.
- Tests: 22 in `test_resources.py` (text kept exactly, versions, a failed and a simultaneous save, an imported original, project isolation, backup and restore), 3 browser tests (formatting, hostile and slow Markdown, the whole flow).

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 590 tests, OK (skipped=1)**, 234 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed. Only the UI changed after that run.
- The Resources list and an earlier version were checked by eye at 1280 px, reading and the form at 768 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's guides, so Markdown they use that the renderer does not know may show as typed; not tried with a screen reader or another browser. Not offered: one search over all records (spec §3), comparing two versions, links between resources, bringing back an archived resource.

## Previous ticket: LC-10c Risk register (D-048; complete, committed on its branch)

**Branch:** `lc-10c-risk-register` from `lc-10b-release-gate` @ 0763bd0. **Schema change, approved by the owner:** migration `0003_risk_rationale.sql` (database version 3). No dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/risks`. Rules are in `services/risks.py`. The task links of assets moved to `services/links.py`, which both use.
- UI: Risks page (`frontend/src/risks.tsx`), which can be hidden per project; **Unresolved risks**, **Highest risk score** and a notice for passed review dates on the Overview.
- Tests: 17 in `test_risks.py`, 1 browser test. The upgrade tests now go from version 1 to 3 and include a stored risk.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 565 tests, OK (skipped=1)**, 221 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed (with `PYTHONIOENCODING=utf-8`, see LC-10b).
- The Risks page was checked by eye at 768 and 1280 px, its form at 768 px and the Overview at 1280 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: the history of a score in the app (it is in the audit log), bringing back an archived risk, showing a risk on its linked task, review dates on the calendar.

**Next:** LC-10 is complete. LC-11 is next in `docs/spec/03_Claude_Code_Build_Plan.md`.

## Previous ticket: LC-10b Release gate and unresolved licenses (D-047; complete, committed on its branch)

**Branch:** `lc-10b-release-gate` from `lc-10a-assets` @ 3d22394. No schema or dependency change.

**Changes**
- API: `release_gate_id` on a project (read, and set or cleared with `PATCH`); `asset_reason` and `accepted_assets` on a milestone review; `asset_reason` and `unresolved_assets` in the review history. The rule is `asset_override` in `services/gates.py`.
- UI: **Release gate** on the Roadmap (`frontend/src/release-gate.tsx`), a reason field in the review of the release gate while assets are open, and notices on the Overview and Roadmap.
- Tests: 17 in `test_release_gate.py`, 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 547 tests, OK (skipped=1)**, 230 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed. With its output piped, it needs `PYTHONIOENCODING=utf-8`; without it, it stops on printing its folder name.
- The Overview was checked by eye at 1280 px, and the Roadmap, review form and history at 768 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. The release gate checks assets only; critical issues (spec §4) come with LC-13.

## Previous ticket: LC-10a Assets and license evidence (D-046; complete, committed on its branch)

**Branch:** `lc-10a-assets` from `lc-09c-scenario` @ dabc2fc. No schema or dependency change.

**Changes**
- API: list, read, create, edit and archive `/projects/{id}/assets`; `POST .../assets/{id}/review` and `GET .../reviews`; `POST .../assets/{id}/evidence`; `GET` (download) and `DELETE` `/projects/{id}/evidence/{id}`. Rules are in `services/assets.py`. The file rules of receipts moved to `services/attachments.py`, which both use.
- UI: Assets page (`frontend/src/assets.tsx`), which can be hidden per project, and **Assets without cleared rights** on the Overview. Receipts and evidence share one dialog (`files.tsx`); expenses and assets share their paging (`paging.ts`). Backup, restore and export messages say "attached files".
- Tests: 23 in `test_assets.py` (stale and simultaneous reviews, failures part way, project isolation, backup and restore), 2 browser tests.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 529 tests, OK (skipped=1)**, 208 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The Assets page was checked by eye at 768 and 1280 px, the evidence dialog at 768 px and the Overview at 1280 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, real license files, a screen reader or another browser. (The gate check came with LC-10b.) Not offered: bringing back an archived asset, showing an asset on its linked task, a credits list made from the attributions.

## Previous ticket: LC-09c Scenario calculator (D-045; complete, committed on its branch)

**Branch:** `lc-09c-scenario` from `lc-09a-budget` @ b79db8f. No schema or dependency change.

**Changes**
- API: `POST /projects/{id}/budget/scenario` calculates and saves nothing (`scenario` in `services/budget.py`).
- UI: **Try a scenario** on the Budget page (`frontend/src/scenario.tsx`). The shared amount and table parts moved to `frontend/src/money.tsx`.
- Tests: 6 in `test_budget.py` (one compares every table before and after), 1 browser test.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 504 tests, OK (skipped=1)**, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The scenario was checked by eye at 768 px with synthetic data, and its figures by hand.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: saving scenarios, trying other allocations, sales forecasts.

**Next:** LC-09 is complete. Next in the build plan: LC-10 Assets, license evidence and risk register.

## Previous ticket: LC-09b Receipts (D-044; complete, committed on its branch)

**Branch:** `lc-09a-budget`, on top of LC-09a. No schema or dependency change.

**Changes**
- API: `POST /projects/{id}/expenses/{id}/receipts`; `GET` (download) and `DELETE` `/projects/{id}/receipts/{id}`; expenses list their `receipts`. `POST /backups` reports `files` and `missing_files`, and so does the restore preview. The project export lists `files_not_included`. Rules are in `services/receipts.py`; stored files and backup ZIPs in `services/files.py`.
- Backups of every kind include the receipt files; restore brings them back.
- UI: **Receipts** on each expense (`frontend/src/receipts.tsx`); backup, restore and export messages mention the files.
- Tests: 21 in `test_receipts.py` (changed, truncated and hostile backup ZIPs, lost and damaged files, failures part way, project isolation), 1 browser test that loses the files and restores them.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 497 tests, OK (skipped=1)**, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The Budget page and the receipts dialog were checked by eye at 768 px with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, real photos or PDFs, a full disk, a screen reader or another browser. Backups with hundreds of megabytes of receipts were not timed. Not offered: deleting a stored file, files over 8 MB, bringing back a removed receipt.

**Next:** LC-09c scenario calculator.

## Previous ticket: LC-09a Budget and expenses (D-043; complete, committed on its branch)

**Branch:** `lc-09a-budget` from `main` @ 8f9eb2f. No schema or dependency change.

**Changes**
- API: `GET` and `PATCH /projects/{id}/budget` (the totals, and the budget amounts); create, edit and archive `/projects/{id}/allocations`; list, read, create, edit and archive `/projects/{id}/expenses`. Rules are in `services/budget.py`; amounts in `services/money.py`, which also took the currency table from the importer.
- UI: Budget page (`frontend/src/budget.tsx`), which can be hidden per project, and **Budget remaining** on the Overview. Text fields in forms can offer suggestions.
- Tests: 24 in `test_budget.py` (totals checked against a separate calculation, simultaneous requests, a currency changed in another tab, project isolation, backup and restore), 3 browser tests.

**Commands and results (2026-12-10, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 475 tests, OK (skipped=1)**, 174 s, browser tests included. Two table columns were swapped after that run; the 3 budget browser tests were run again and passed.
- `scripts\smoke_windows.py`: 5/5 passed. When its output goes to a pipe it needs `PYTHONIOENCODING=utf-8`, because it prints a non-ASCII path.
- The Budget page was checked by eye at 1280 and 768 px, and the expense form at 768 px, with synthetic data.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Still open in LC-09: receipts and the scenario calculator. Not offered: bringing back archived entries, renaming a category in its expenses, CSV import.

**Next:** LC-09b receipts.

## Previous ticket: LC-08d Milestones counted from the release (D-042; complete, committed on its branch)

**Branch:** `lc-08d-release-gates` from `lc-08c-release-dates` @ 4fe884b. **Schema change (owner-approved): database v1 to v2.** No dependency change.

**Changes**
- `migrations/0002_milestone_relative_days.sql`: one optional column on milestones.
- API: `relative_days` and `tentative` on milestones; the rebaseline preview and commit cover milestones too, each item with its `type`; a review that takes back a pass reports a moved target (`new_target_date`).
- UI: **Days from release** in the milestone form. The Roadmap and the Calendar show which milestones are counted from the release.
- Tests: 3 for the upgrade on a populated synthetic v1 database in a non-ASCII folder (every row compared, interrupted upgrade, restoring a v1 backup), 6 for the rules, 1 browser test. Four older tests that assumed database v1 now use the latest version or an explicit v1.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 448 tests, OK (skipped=1)**, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The Roadmap and the confirmation were checked by eye at 768 px with synthetic data.

**Not done or not verified:** the upgrade has not run on the owner's database; it runs at the next start and makes a verified backup first. CI has not run (nothing pushed). Events cannot be counted from the release yet. Tentative dates and the release day itself are not shown on the Calendar. From the spec's Calendar row, still open: ICS export, reminders inside the app and campaigns.

**Next:** LC-09 Budget.

## Previous ticket: LC-08c Release-relative dates (D-041; complete, committed on its branch)

**Branch:** `lc-08c-release-dates` from `lc-08a-calendar` @ 7c8a575. No schema or dependency change.

**Changes**
- API: `relative_days` on tasks, with a derived `tentative` span; task filter `relative` and order `sort=release`; `POST /projects/{id}/rebaseline/preview` and `/commit`. Rules are in `services/release.py`.
- UI: **Release** section on the Roadmap (`frontend/src/release.tsx`): set the release day after seeing every change, and the tasks counted from it. **Days from release** in the task form. The project form shows affected tasks before the preferred month changes.
- Calendar entries counted from the release say so and cannot be dragged.
- Tests: 18 in `test_release_dates.py`, 3 browser tests.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 438 tests, OK (skipped=1)**, 149 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The Release section and the confirmation were checked by eye at 768 px with synthetic data; the page does not scroll sideways.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Milestones (done in LC-08d) and events cannot be counted from the release (D-041). Tentative dates and the release day itself are not shown on the Calendar. From the spec's Calendar row, still open: ICS export, reminders inside the app and campaigns.

**Next:** LC-08 is complete apart from the open points above. Next in the build plan: LC-09 Budget.

## Previous ticket: LC-08b Recurring tasks (D-040; complete, committed on the LC-08a branch)

**Branch:** `lc-08a-calendar`, on top of LC-08a. No schema or dependency change.

**Changes**
- API: create, edit and archive `/projects/{id}/recurrences`; `GET .../recurrences/{id}/occurrences` previews the days of a period; `POST .../recurrences/{id}/tasks` creates the missing tasks. Tasks gain `recurrence_id` and `occurrence_key` (read only). Rules are in `services/recurrences.py`.
- UI: **Recurring tasks** on the Roadmap (`frontend/src/recurring.tsx`) replaces the read-only list. Task cards say "recurring".
- Tests: 17 in `test_recurrences.py` (including simultaneous requests and a failure part way), 2 browser tests.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 417 tests, OK (skipped=1)**, 118 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- The Roadmap section and the confirmation were checked by eye at 768 px with synthetic data; the page does not scroll sideways.

**Not done or not verified:** CI has not run (nothing pushed); not tried with the owner's data, a screen reader or another browser. Not offered: monthly schedules (D-040), a priority, estimate or milestone per rule, bringing back an archived rule, and showing scheduled days on the Calendar before their tasks exist.

**Next:** LC-08c release-relative dates with a preview.

## Previous ticket: LC-08a Calendar, events and due dates (D-039; complete, committed on its branch)

**Branch:** `lc-08a-calendar` from `gb-4-project-settings` @ bd1026f. No schema change. New packages approved by the owner (D-039).

**Changes**
- API: `due_date` on tasks, `target_date` on milestones, `/projects/{id}/events` (list, read, create, edit, archive) and `/projects/{id}/calendar` (a paginated feed by date range). Rules are in `services/events.py` and `services/gates.py`.
- UI: Calendar page with month, week and agenda views (`frontend/src/calendar.tsx`, `event-form.tsx`), date fields in the task and milestone forms. The Calendar can be hidden per project like other pages.
- Milestones are ordered by target day within their month.
- Tests: 21 in `test_calendar.py`, 7 browser tests. One browser test showed that dragging an event across a clock change moved its time by an hour; fixed before completion.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 398 tests, OK (skipped=1)**, 123 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed; the recovery run installed the new lock.
- `pip-audit` on `requirements.lock`: no known vulnerabilities. `npm audit` after adding the calendar packages: 0.
- A month with 834 dated tasks opens in 0.9 s. At 768 px the page does not scroll sideways. Month, week, agenda and the event form were checked by eye with synthetic data.

**Not done or not verified:** CI has not run on this branch or on `gb-4-project-settings` (nothing pushed); not tried with the owner's data, a screen reader or another browser. From the spec's Calendar row, still open: ICS export, reminders inside the app, campaigns (no Marketing module yet), and release-relative dates (LC-08c). The **Month only** list shows the first 100 entries of a period and says how many there are.

**Next:** LC-08b recurring tasks.

## Previous ticket: GB-4 Project settings (D-033 point 4, D-038; complete, committed on its branch)

**Branch:** `gb-4-project-settings` from `main` @ d421ab0. No schema or dependency change.

**Changes**
- `PATCH` and `POST /projects` accept the spec §4 project fields and hidden pages; project responses gain `platforms` and `hidden_modules`. Rules are in `services/projects.py` (D-038).
- UI: new Settings page (`frontend/src/settings.tsx`), a longer **Edit project** form, and hidden pages left out of the menu.
- Restore preview: archived projects are counted separately and marked by name; when a backup has more than 20 projects, it says how many are not listed.
- Tests: 8 in `test_projects.py`, 1 in `test_backup_restore.py`, 3 browser tests. One of them found that a damaged `settings_json` would have broken the project list; fixed before completion.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build`: OK. ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 370 tests, OK (skipped=1)**, 94 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed. The Settings page and form were also checked by eye with synthetic data.

**Not done or not verified:** CI has not run on the branch (nothing pushed); not tried with the owner's data. Outside this ticket: budget editing (Budget page), a list of workstreams per project (spec §4; they stay free text on tasks), and app-wide preferences such as a light theme.

## Previous ticket: GB-3 React UI (D-035, D-037; complete, committed and fast-forwarded into main with GB-1 and GB-2)

**Branch:** `gb-3-react-ui` from `gb-2-api-contract` @ 3f843a0. npm packages and Node for development and CI approved by the owner. No schema, API or Python dependency change.

**Changes**
- New: `frontend/` (React and TypeScript sources, lock file, build settings) and `scripts/generate_api_types.py`. `static/` now holds the compiled UI; `static/ui.js` is gone and `style.css` moved to `frontend/src/` unchanged.
- `api/system.py` serves `/app.js` and `/app.css` in place of `/ui.js` and `/style.css`.
- All pages, forms, dialogs and sidebar actions are ported. D-037 lists the intended differences.
- CI installs Node 24.24.0, type-checks and builds the UI, and fails if `static/` differs from the result.
- Browser tests: the helpers call the API themselves (the compiled UI has no page globals) and wait without `eval`, which the Content-Security-Policy refuses. The stale-switch test holds the slow project's task requests. Two new browser tests: paging, and a form saved before its choices arrive. `test_ui_static.py` checks the new sources, pins, licences and generated types.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12, Node 24.24.0)**
- `npm run build` (strict type check, then build): OK. A clean copy with `npm ci` built identical files. `npm audit`: 0 vulnerabilities.
- ruff format, pyflakes rules and mypy: clean.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 358 tests, OK (skipped=1)**, 87 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- Old and new UI on the same synthetic import, 12 views compared: the same text, roles and labels apart from forms now sitting inside the page section and an invisible button that is no longer in the page. Two pairs of screenshots were compared by eye and look the same.
- 10,000 tasks with 9,999 dependencies, time to open: Tasks 2.9 to 3.4 s before, 0.14 to 0.15 s now; Overview 3.8 to 3.9 s before, 0.25 s now. The Edit form opens at once; its 9,999 predecessor choices take 1.9 s to arrive.

- CI on a5243e3: every step passed, including the UI rebuild check; Ran 358 tests, OK (skipped=1).
- Owner run with the private Phase I archive on GB-3: **Ran 358 tests, OK** (none skipped); terminal output read. This also covers the GB-2 contract.

**Not done or not verified:** the new screens have not been looked at with the owner's real data, a screen reader, or a browser other than Edge.

## Previous ticket: GB-2 API contract, pagination and type checker (D-026, D-032, D-036; complete, committed as 3f843a0, CI passed)

**Branch:** `gb-2-api-contract` from `gb-1-frontend-spike` @ f51f97f. No schema or dependency change. mypy is a pinned tool, approved by the owner.

**Changes**
- New: `pagination.py` (cursors), `services/task_list.py` (task order, filters, blocked, overdue), `responses.py` (response models), `api/plan.py` (months, recurrences, resources), `scripts/export_openapi.py`, `docs/openapi.json`, `mypy.ini`, `tests/test_api_contract.py` (16 tests).
- Every route except the export download has a typed response, create requests return 201, and import, export, backup and restore use the spec §8 paths (D-036 lists them).
- `static/ui.js` uses the new contract. Its behaviour is unchanged; it follows every page to rebuild the whole project until GB-3.
- Type fixes without behaviour change in `schemas.py`, `errors.py`, `launcher.py`, `state.py`, `migrations.py` and `services/backups.py`. CI runs mypy.
- Existing tests follow the new paths, list shape and 201. The invalid-body tests now also fail on a 404, so a renamed route can no longer make them pass unnoticed.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12)**
- `uvx ruff@0.14.10 format --check --line-length 120 .` and `check --select F .`: clean. `uvx mypy@2.4.1 --python-executable <full path to .venv python>`: no issues in 28 files.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 352 tests, OK (skipped=1)**, 85 s, browser tests included.
- `scripts\smoke_windows.py`: 5/5 passed.
- 10,000 tasks with 9,999 dependencies, median per request: default order 24 ms, search 41 ms, blocked or ready filter 59 to 64 ms. Opening the Tasks page in the current UI: 2.8 to 3.3 s (2.0 s before, see D-036).
- The private-archive test (skipped by default) was edited for the new contract and passed against a **synthetic** archive of the same shape.

**Not done or not verified:** tests and scripts are not type-checked.

## Previous ticket: GB-1 Frontend spike (D-002, D-033 point 6; complete, committed as f51f97f; React adopted, D-035)

**Branch:** `gb-1-frontend-spike` from `main` @ 6fa525c. First Gate B ticket. Documentation only: no app, API, schema, dependency or CI change.

**Report:** `docs/reviews/2026-12-09_GateB_frontend_spike.md`. Recommendation: adopt React + TypeScript + Vite. The owner adopted it on 2026-12-09 (D-035).

**What ran (2026-12-09, Windows 11, outside the repository, owner-approved download of Node 24.24.0 and npm packages):**
- A throwaway Tasks and Calendar slice: `tsc --noEmit` (strict) clean; `vite build` OK; rebuilt offline from a second folder with identical output.
- Three browser checks in Edge through the real launcher, with synthetic data: Ran 3 tests, OK. No Content-Security-Policy violations and no requests to other origins in the Tasks and Calendar checks.
- The project's own test suite was not run: no project code changed.

**Not done:** the API contract alignment, pagination (D-032) and type checker (D-026), which D-033 groups with the spike. The report proposes them as GB-2, because they depend on the frontend choice.

**Next:** GB-2 API contract, response models, pagination and Python type checker.

## Previous ticket: GA-23 dependency check and FastAPI/Starlette upgrade (D-033 point 5, D-034; complete, committed and fast-forwarded into main)

**Branch:** `ga-23-dependency-audit` from `main` @ 5ed7c8f. Dependency change approved by the owner (D-034). No schema change.

**Command (2026-12-09, network on):** `uvx pip-audit -r <lock> --no-deps --disable-pip` (pip-audit 2.10.1, PyPI advisory database) on `requirements.lock` and `requirements-dev.lock`. Only package names and versions were sent.

**Result:** one affected package in both locks: **starlette 0.50.0**, five advisories (each listed twice by the tool). Everything else: no known vulnerabilities.

| Advisory | Fixed in | What it is | Applies here? |
|---|---|---|---|
| PYSEC-2026-161 (CVE-2026-48710) | 1.0.1 | `request.url` rebuilt from an unvalidated `Host` header; auth that checks the rebuilt path can be bypassed | **Code uses `r.url.path`** in the guard (`launch_control/api/app.py`). Not exploitable as written: the guard first refuses any `Host` other than exactly `127.0.0.1:<port>`, and the server listens on loopback only. Worth hardening. |
| PYSEC-2026-248 (CVE-2026-54282) | 1.3.0 | A request path not starting with `/` makes `request.url.hostname` attacker-controlled | No code reads `request.url.hostname` or `netloc`. The guard reads `r.url.path`; a path without a leading `/` matches no route. Not exploitable as written. |
| PYSEC-2026-2281 (CVE-2026-48818) | 1.1.0 | `StaticFiles` on Windows follows UNC paths (SMB credential leak) | Not used: static files are served by fixed `FileResponse` routes. |
| PYSEC-2026-2280 (CVE-2026-48817) | 1.1.0 | `HTTPEndpoint` dispatches arbitrary method names | Not used: FastAPI function routes only. |
| PYSEC-2026-249 (CVE-2026-54283) | 1.3.1 | urlencoded `request.form()` ignores field limits | Not used: JSON bodies only, size checked before reading (F8). |

**Fix (owner: "upgrade before Gate B"; D-034):**
- `requirements.txt`: `fastapi==0.166.0`. Both locks regenerated with `uv pip compile <file> --universal --python-version 3.11 --generate-hashes -o <lock>`. Version changes: fastapi 0.128.2 → 0.166.0, starlette 0.50.0 → 1.10.0, **new** opentelemetry-api 1.46.1 (required by FastAPI ≥ 0.142.0; owner-approved). Nothing else moved.
- `launch_control/api/app.py`: the guard and its error log read `r.scope["path"]` instead of `r.url.path`.
- `tests/test_request_guard.py` (new, 5 tests): hand-built ASGI requests (no session gives 401, a session gives 200; Host values with an injected path, `@host` or another name give 403; targets without a leading `/` return no project data); the guard's source must not read `r.url`; no OpenTelemetry package other than the API may be installed.
- Before the guard change, the three behaviour tests already passed (the guard was not exploitable) and the source test failed; after it, all pass.

**Results after the upgrade (2026-12-09, `.venv` Python 3.12.16 reinstalled from `requirements-dev.lock` with `--require-hashes`):**
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 48 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 336 tests, OK (skipped=1)**, 73 s, browser tests included.
- `scripts\smoke_windows.py` (with `PYTHONIOENCODING=utf-8`): **5/5 passed**; the recovery run installed the new lock under Python 3.11.
- `pip-audit` again on both locks: **No known vulnerabilities found**.
- Owner rerun of the private Phase I archive check on the upgraded libraries: **Ran 1 test, OK** (not skipped); terminal output read.
- New warning: Starlette 1.10 prints `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead` when the tests import `TestClient`. Tests only; the app does not use httpx. Moving the test client to `httpx2` is a dev-dependency change, left for a later ticket with owner approval.
- Not yet run: CI on the branch.


**Not done:** licence review (LC-19, D-033). The tool warned that `--no-deps` trusts the lock to be complete; both locks are full hashed `pip-compile`-style pins, so every installed package was checked.

**Next:** Gate B in the D-033 order, starting with the frontend spike.

## Gate A: accepted by the owner on 2026-12-09 (D-033)

**Current ticket: GA-22 record the sign-off** (complete, committed and fast-forwarded into main). Branch `ga-22-gate-a-signed` from `main` @ 414ac16. Docs only.
- `docs/DECISIONS.md`: D-033 (all six §6 decisions accepted; archive only, no permanent delete; dependency audit before Gate B; Gate B order).
- `docs/reviews/2026-12-09_GateA_acceptance_review.md`: §6 marked, status signed off, CI on `main` confirmed.
- The owner checked GitHub Actions: CI is green on `main` after the GA-12 to GA-21 pushes. This closes the "not checked" item in GA-21.

**Known limits carried into Gate B:** LC-01 partial until LC-18 (packaged build); type checker, API contract alignment and pagination in the first Gate B ticket (D-026, D-032); project settings and the restore-preview marking in the second (D-033); the accepted evidence gaps in §4 of the acceptance review.

**Next, in order (D-033):**
1. Dependency vulnerability check (one tool run before Gate B; needs the network; owner go-ahead before it runs).
2. Gate B ticket 1: frontend spike (D-002) with the API contract alignment and pagination (D-032) and the type checker (D-026).
3. Gate B ticket 2: project settings, restore-preview marking of archived projects; archive stays the only removal.
4. LC-08.

## Previous ticket: GA-21 Gate A sign-off package (complete and committed; owner's marks recorded in GA-22)

**Branch:** `ga-21-gate-a-signoff` (from `main` @ 3910fb1). Docs only; no code, schema or dependency change.

**Changes**
- `docs/reviews/2026-12-09_GateA_acceptance_review.md` revised for sign-off: current checks, the independent review's verdicts beside each criterion, how M1 to M4 and L1 to L6 were closed, the remaining deferrals and gaps, and six owner decisions. The settled decisions (module split, independent review) were removed.
- Evidence matrix above brought up to GA-21.

**Commands and results (2026-12-09, Windows 11)**
- `scripts\smoke_windows.py` on `main` @ 3910fb1 with `PYTHONIOENCODING=utf-8`: **5/5 passed**. `start.bat` chose Python 3.11.1 for the copy. Without the variable, piping the output stopped the script at its first `print` with `UnicodeEncodeError` (non-ASCII folder names on a cp1252 console); recorded as a gap in the review, not fixed here.
- No code changed, so the GA-20 results (lint clean, 331 tests OK) stand.
- Three backspace bytes in the GA-16 section of this file (`scripts\bootstrap.py` written with `\b` read as a control character, the same slip as L1) were replaced with the intended backslash. A scan of STATUS.md and the review now finds no control bytes.

**Not done or not verified**
- CI on `main` after the GA-12 to GA-20 pushes was not checked here (`gh` is not installed).
- The owner has not marked §6 of the review yet.

**Next:** the owner marks §6; the marks go into DECISIONS.md as one owner-decided entry.

## Previous ticket: GA-20 Independent review Low findings (L2, L3, L5, L6; L4 scheduled; complete, committed and fast-forwarded into main)

**Branch:** `ga-20-low-findings` (from `main` @ 2282b92).

**Covers:** independent review L2 to L6. Owner decisions D-031 (L2 block all three month errors, L3 ignore safe nested entries and name unsafe ones) and D-032 (L4 as one Gate B ticket), plus the D-001 hash correction (L6). L5 needed no decision. No schema or dependency change.

**Changes**
- `launch_control/services/importer.py`: `next_month`; `import_data` refuses a reversed `release_window`, non-consecutive months and task months outside the months list; `archive_entries` keeps safe nested files (never read, reported under "Not imported"), skips folder entries, and names an unsafe entry in the error (`unsafe_entry`).
- `static/ui.js`: `refresh()` drops responses from a superseded call (`refreshes` counter).
- Tests: `test_import_hardening.py`: `test_month_rules_are_blocking_errors`, `test_month_rules_allow_a_one_month_window_and_unscheduled_tasks`, `test_safe_nested_entries_are_ignored_and_listed`, `test_unsafe_entries_are_named`; the "nested folder entry" case moved from refused to accepted. `test_import_synthetic.py`: `sub/evil.md` (and the Windows backslash form) removed from the refused names, `sub/../evil.md` and `sub//evil.md` added. `test_e2e.py`: `ProjectsAndImport.test_a_slow_response_from_an_earlier_switch_is_not_shown`.
- `docs/DECISIONS.md`: D-031, D-032, D-001 correction.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12.16, Edge)**
- Before each fix the new tests failed: L2 4 of 4 cases accepted (200); L3 nested files refused and unsafe names not in the message; L5 the browser test showed the slow project's task under the fast project once the held response arrived. The first L5 test version passed without the fix because the switch happened before the slow request started; it now waits until the request is in flight and asserts exactly one response was held.
- `git cat-file -t 5a86c69`: not a valid object; `git rev-list --max-parents=0 HEAD`: `af2b0f7`.
- Owner rerun of the private Phase I archive check (GA-13 command) after these changes: **Ran 1 test, OK** (not skipped); the archive meets the new month rules.
- Import tests: Ran 56, OK. Browser tests `-p test_e2e.py`: Ran 14, OK.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 47 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 331 tests, OK (skipped=1)**, 69 s, browser tests included.

**Not done or not verified**
- L4 is scheduled (D-032), not done.

**Next:** the Gate A sign-off (update the acceptance review with both reviews and the fixes since).

## Previous ticket: GA-19 Module split (independent review M3; complete, committed and fast-forwarded into main)

**Branch:** `ga-19-module-split` (from `main` @ fb98c82).

**Covers:** independent review M3 and F16 (D-002 module split), owner decision D-030 (2026-12-09): package layout with tests repointed to the real modules. No behaviour, schema or dependency change.

**Changes**
- New package `launch_control/` (23 files): `api/` (app, system, projects, tasks, gates, imports, backups), `services/` (session, common, backups, projects, tasks, gates, importer), `repository.py`, `migrations.py`, `schemas.py`, `errors.py`, `logs.py`, `launcher.py`, `state.py`. Generated from `app.py` by a script that moves each top-level statement whole (rewrites listed in D-030); unused imports removed with ruff.
- `app.py`: now only the entry point (`launch_control.launcher.main`).
- Tests (16 files): references repointed from `app.NAME` to the module that holds NAME; `test_migrations` now checks every package file for the spec schema path; two local variables named `state` in `test_startup` renamed to `outcome`.
- README: a "Code layout" section. D-030.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12.16)**
- Route table before (old `app.py`) and after (`launch_control.api.app`): identical (27 routes; paths, methods, order, handler names).
- First full run after the split: 1 error (a test-local variable `state` shadowed the module), fixed by renaming it.
- Test diff check: with the renames reversed mechanically, the old and new tests differ only in two comments, three lines re-wrapped by ruff, and the strengthened `test_migrations` check. No assertion changed.
- Mutation check: making `api/imports.py` call the pre-import backup through a module-level import (bypassing the patch) made `test_import_hardening::BackupTests.test_failed_backup_imports_nothing` fail; reverted.
- No module imports a copy of `DATA` (all use `state.DATA`); the real data folder was last written on 2026-12-08, before these runs.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 47 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 326 tests, OK (skipped=1)**, 65 s, browser tests included.
- `app.py --smoke` with a temporary non-ASCII `LC_DATA`: health check passed, exit 0.
- Owner rerun of the private Phase I archive check (GA-13 command) on the split code: **Ran 1 test, OK** (not skipped).

**Not done or not verified**
- Route handlers still hold transaction code and SQL through generic helpers (D-030 scope); no per-table repositories.
- `scripts/smoke_windows.py` was not rerun on the split code.
- The generator and repointing scripts are not committed (they ran once, in the session scratch folder).
- Low findings L2 to L6 are still open.

**Next:** the owner's Gate A decisions (both reviews), and the Low findings L2 to L6.

## Previous ticket: GA-18 Currency exponent and exact budgets on import (independent review M2; complete, committed and fast-forwarded into main)

**Branch:** `ga-18-currency` (from `main` @ 4b058c7).

**Covers:** independent review M2 (LC-07; spec 02 budget conversion), owner decision D-029 (2026-12-09). No schema or dependency change (`decimal` is in the standard library).

**Changes**
- `app.py`: `CURRENCY_EXPONENTS` and `NO_MINOR_UNITS`; `minor_units` converts exactly with the exponent and refuses extra decimals; `project_budget` refuses metal/testing codes and `budget_min > budget_max`; the source currency must match `^[A-Z]{3}$`; `exact_float` JSON hook refuses numbers a float cannot hold as written. Errors are 422 with the field (`project.currency`, `project.budget_min`, `project.budget_max`).
- `tests/test_import_hardening.py`: `CurrencyTests` (5 tests): exponents 0, 2, 3 and 4 (USD, EUR, JPY, KRW, BHD, CLF), refused extra decimals (USD, JPY, BHD), 8 refused currency codes, min > max refused and min = max allowed, a number with lost precision refused.
- README import notes: the currency and budget rules.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12.16)**
- Before the fix, `-p test_import_hardening.py -k CurrencyTests`: all 5 failed (for example JPY 1000 stored as 100000, BHD 1.125 as 112, "dollars!!" accepted).
- Owner rerun of the private Phase I archive check (GA-13 command, `LC_PHASE1_ZIP` set and then removed) after the change: **Ran 1 test, OK** (not skipped); the archive passes the new currency and budget rules.
- After: `-p test_import_hardening.py`: OK. Full suite `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 326 tests, OK (skipped=1)**, 66 s, browser tests included.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 23 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.

**Not done or not verified**
- Projects imported before this change keep their stored values; none are recomputed.
- Independent review M3 and Low findings L2 to L6 are still open.

**Next:** M3 (module split decision) and the owner's Gate A decisions.

## Previous ticket: GA-17 No open subtask under a done parent (independent review M1; complete, committed and fast-forwarded into main)

**Branch:** `ga-17-done-parent` (from `main` @ c3df689).

**Covers:** independent review M1 (LC-05), owner decision D-028 (2026-12-09), which also settles the reopen-subtask question D-017 left open. No schema or dependency change.

**Changes**
- `app.py`: `check_parent_open` and `CLOSED`; `add_task` refuses an open task with a done parent; `change_task` refuses moving an open task under a done parent and reopening or uncanceling a subtask of one. Refusals are 422 with the field (`parent_id` or `status`) and the parent's title; the write transaction rolls back, so nothing changes and nothing is audited.
- `tests/test_completion.py`: `DoneParentTests` (9 tests): the three refused paths (each checked unchanged afterwards, no reopen audit), done or canceled subtasks allowed, canceling a done subtask allowed, move-and-complete in one request allowed, reopening the parent first allows the subtask, and existing inconsistent rows do not block unrelated edits.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12.16)**
- Before the fix, `-p test_completion.py -k DoneParentTests`: the 3 refusal tests failed (the API returned 200), the 6 allowed-path tests passed.
- After: `-p test_completion.py`: Ran 33 tests, OK. Full suite `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 321 tests, OK (skipped=1)**, 78 s, browser tests included.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 23 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.

**Not done or not verified**
- The refusal message was not checked in the browser; the task form has a Parent field and shows field errors the same way as the dependency cycle error (GA-11b test), but no browser test covers this one.
- Imported archives can still contain an open subtask under a done parent; import was left unchanged (D-028).
- Independent review M2, M3 and Low findings L2 to L6 are still open.

**Next:** M2 (currency exponent and decimals on import), then the owner's Gate A decisions.

## Previous ticket: GA-16 Supported interpreter for local runs (independent review M4 and L1; complete, committed and fast-forwarded into main)

**Branch:** `ga-15-gate-a-review` (committed together with the GA-15 review documents). No app, schema or dependency change.

**Covers:** findings M4 and L1 of `docs/reviews/2026-12-09_GateA_independent_review.md`. Decision D-027.

**Changes**
- Local environment (not in Git): Python 3.12.16 installed with `uv python install 3.12` (owner-approved download). The old Python 3.15.2 `.venv` was renamed to `.venv-py315-old` (kept, excluded locally through `.git/info/exclude`; it can be deleted). A new `.venv` was built with `scripts\bootstrap.py` run by Python 3.12, then the dev lock was installed.
- `README.md`: the manual start command had a literal backspace byte (`scripts<0x08>ootstrap.py`, from GA-1); it now reads `scripts\bootstrap.py`. A scan of all tracked text files found no other control bytes.

**Commands and results (2026-12-09, Windows 11, `.venv` Python 3.12.16)**
- `<uv 3.12>\python.exe scripts\bootstrap.py`: "Dependencies ready", exit 0. `.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock`: succeeded.
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 23 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 312 tests, OK (skipped=1)**, 81 s, browser tests included.
- `.venv\Scripts\python.exe app.py --smoke`: health check passed, exit 0.
- Owner rerun of the private Phase I archive check (GA-13 command, `LC_PHASE1_ZIP` set and then removed) on the 3.12 venv: **Ran 1 test, OK** (not skipped).

**Not done or not verified**
- Python 3.11 is supported but is not in CI or the local venv.
- Independent review M1, M2, M3 and the Low findings are still open.

**Next:** the owner's decisions on the Gate A review (both review documents), then M1 (done parent with an open subtask) and M2 (currency exponent on import).

## Previous ticket: GA-15 Gate A acceptance review (drafts committed, awaiting owner decisions)

**Branch:** `ga-15-gate-a-review` (from `main` @ d72412e). Documentation only.

**Changes:** `docs/reviews/2026-12-09_GateA_independent_review.md`, the fresh-context review (accept with conditions; no High, four Medium, six Low findings). `docs/reviews/2026-12-09_GateA_acceptance_review.md`, the builder draft: checks run on `main`, spec 03 criteria status, F1 to F18 closure, open items and accepted gaps, risks for Gate B, and seven owner decisions (§6), none of them made yet.

**Commands and results (2026-12-09, Windows 11, project venv Python 3.15.2, `main` @ d72412e)**
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 23 files already formatted. `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 312 tests, OK (skipped=1)**, 63 s.

**Not done or not verified**
- The review was prepared by the builder session, not a fresh-context reviewer (spec 03); decision 5 asks the owner how to handle that.
- CI runs on `main` after GA-12 were not checked.

**Next:** owner marks the §6 decisions; they are then recorded in DECISIONS.md and Gate A is closed or the open items are scheduled.

## Previous ticket: GA-14 Clean-machine start (complete, committed and fast-forwarded into main)

**Branch:** `ga-14-clean-machine` (from `main` @ 2ca5585). Documentation only; no code, schema or dependency change.

**Covers:** LC-01 "clean clone starts" on a machine state without Python, and the offline run after install.

**Procedure and results (owner run, 2026-12-09, Windows 11 Home)**
- Package: `git archive --format=zip --prefix=LaunchControl/ 2ca5585` (57 entries, `start.bat` with CRLF, no `.venv`, database or private files), extracted into the Documents folder of a new local standard user account. Windows Sandbox and Hyper-V are not available on Windows 11 Home; no Python is registered machine-wide on this PC, so the new account starts without one.
- Step 2, no Python: `py --list` found no Python and `where.exe python` found no real interpreter. **As expected.**
- Step 4, `start.bat` without Python: printed that Python 3.12 or 3.11 was not found, with the python.org instruction. **As expected.**
- Step 6, after a per-user install of Python 3.12 from python.org, `start.bat` online: created `.venv`, installed the locked dependencies, opened the browser; a project and a task were created, a backup was made, Quit stopped the launcher. **As expected.**
- Step 7, `start.bat` offline: no install attempted, the browser opened with the project and task kept; Quit stopped it. **As expected.**

**Not done or not verified**
- Not run on a separate physical machine or VM; shared machine-wide components (the `py` launcher, Edge, Visual C++ runtimes) were present, as on a typical user's PC.
- The exact Python 3.12 patch version and any SmartScreen prompts were not recorded.
- No packaged production build exists yet (Gate D), so "offline production build" is covered by the offline start of the source package.

**Next:** the Gate A review against the evidence matrix below (GA-15).

## Previous ticket: GA-13 Private Phase I archive check (complete, committed and fast-forwarded into main)

**Branch:** `ga-13-private-archive` (from `main` @ 40e6c17).

**Covers:** LC-07 "actual private fixture imports 67/9/19/5/8". No app, schema or dependency change.

**Changes**
- `tests/test_app.py` now sets the same placeholder origin as `tests/support.py`. Before, the file only worked when another test module had been imported first, so running it alone (as the private check does) failed in `setUp` with an empty origin.

**Commands and results (2026-12-09, Windows 11, project venv)**
- Owner run, with `LC_PHASE1_ZIP` pointing at the private Phase I archive kept outside the repository, then unset: `.venv\Scripts\python.exe -m unittest discover -s tests -p test_app.py -k test_import -v`: **Ran 1 test, OK** (not skipped). The test checks the preview counts (67 tasks, 9 milestones, 19 months, 5 recurring tasks, 8 resources), that nothing is saved before confirming, 76 dependencies after saving, and that a re-import is reported as a duplicate. The import used a temporary data folder; the archive's name and contents are not recorded here.
- `-p test_app.py` alone without the archive: 4 tests, OK (skipped=1).
- Full suite: **Ran 312 tests, OK (skipped=1)**, about 74 s; ruff format check and pyflakes rules clean.

**Not done or not verified**
- The private archive was imported through the API test, not through the browser file picker; the browser test uses the synthetic equivalent.

**Next:** the clean-machine start (LC-01), done by the owner, then the Gate A review.

## Previous ticket: GA-12 Minimal CI (complete, committed as c95c1e9 and fast-forwarded into main)

**Branch:** `ga-12-ci` (from `main` @ bd3d045). The first GitHub Actions run on the pushed branch was green (reported by the owner, 2026-12-09).

**Covers:** LC-01 "CI" and "lint / unit smoke" for Gate A. Decision D-026 (owner-decided 2026-12-09): minimal CI now, type checker moved to Gate B. New CI dependencies `actions/checkout` v7.0.1 and `actions/setup-python` v7.1.0, pinned by commit hash. No app, server or schema change.

**Changes**
- `.github/workflows/ci.yml`: on every push and pull request, `windows-latest`, Python 3.12, hashed dev lock, ruff format check, ruff pyflakes rules (`--select F`), full unittest suite including the Edge browser tests. Read-only permissions, no secrets, 20-minute timeout.
- Five older test files reformatted with ruff so the repository-wide format check passes (`tests/fixtures/synthetic_phase1.py`, `tests/support.py`, `tests/test_characterisation.py`, `tests/test_import_synthetic.py`, `tests/test_partial_updates.py`); ASTs verified identical before and after.
- README: how CI runs and the same checks locally. D-026 in the decision log.

**Commands and results (2026-12-09, Windows 11, project venv)**
- `uvx ruff@0.14.10 format --check --line-length 120 .`: 23 files already formatted.
- `uvx ruff@0.14.10 check --select F .`: all checks passed.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 312 tests, OK (skipped=1)**, about 73 s.

**Not done or not verified**
- No type checker (Gate B, D-026).

**Next:** the private Phase I archive run (LC-07, done in GA-13), then the clean-machine start (LC-01).

## Previous ticket: GA-11b Browser tests and Gate A evidence (complete, committed as 9e4011b; main fast-forwarded to include GA-11a and GA-11b)

**Branch:** `ga-11b-e2e` (from `ga-11a-ui-fixes` @ e168f74). Before merging, the tip was checked on 2026-12-09: `.venv\Scripts\python.exe -m unittest discover -s tests` ran 312 tests, OK (skipped=1), browser tests included, about 85 s.

**Covers:** the automated browser and keyboard evidence for LC-04 to LC-07 (F14 "no browser automated test"), and the Gate A evidence matrix below. Decisions D-023 (Edge, split) and D-025 (harness, remembered project). New development dependency `playwright==1.65.3` (+ `greenlet==3.5.6`), approved in D-003 and D-023. No server or schema change.

**Changes**
- `requirements-dev.txt` pins Playwright; `requirements-dev.lock` regenerated with the README command. Only `greenlet` and `playwright` were added; no other pin changed.
- `tests/e2e_server.py` (starts the real launcher and writes the startup URL to a file) and `tests/e2e_support.py` (launcher process, Edge via Playwright, per-class data folder, error capture, helpers). These names are not test modules.
- `tests/test_e2e.py` (13 tests, 5 classes, each with its own launcher):
  - **ProjectsAndImport:** blank project and task, two projects kept apart; import through the file picker with the 67/9/19/5/8 preview; duplicate import (Cancel opens the existing project, nothing imported) and a deliberate copy whose edits do not touch the original; a malformed archive refused with nothing created; archive, **export downloaded as a file** and checked, unarchive
  - **TasksFlow:** search keeps focus, filters and board view survive a reload and are per project, Clear filters; completing a blocked task needs a waiver (blank refused, Escape saves nothing, notes stored); a stale edit is refused and the form keeps the input, then asks before discarding; a dependency cycle refused in the form with the field marked
  - **OverviewAndGates:** order pinned, overdue (last month) before this month, P0, unscheduled; only last month marked overdue; blocked task listed apart with its reason; a gate review refused without evidence, then passed, with history
  - **KeyboardAndAccessibility:** skip link first in the tab order and not changing the address, a project created by keyboard, focus to the heading and `aria-current` after navigation, New task by keyboard, Escape on a changed form asks with Cancel focused; a visible focus ring; no sideways scrolling at 640 px
  - **RestoreAndQuit:** backup, restore through the dialogs (lowercase refused, `RESTORE` accepted, rollback named), then Quit stops the launcher with exit code 0
- `static/ui.js`: the open project is remembered across reloads (D-025).
- README: how the browser tests run and skip.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2, Microsoft Edge 158.0.4370.61, Playwright 1.65.3)**
- `.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock`: installed greenlet and playwright. No browser was downloaded.
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 312 tests, OK (skipped=1)**, about 70 s, two runs on the final code. That is 311 passed (including the 13 browser tests) and the optional private-archive skip.
- With `LC_E2E=0`: **Ran 312 tests, OK (skipped=6)**: the 5 browser classes report "LC_E2E=0".
- `-p test_e2e.py` alone: **Ran 13 tests, OK** in 29 to 35 s, two runs on the final code.
- Mutation checks (scratch copy, not committed), each against `test_e2e.py`; every one was caught: Overview using the old priority-only order (order test); filters saved under one key for all projects (filters test); no discard question (keyboard and stale-edit tests); no focus move after navigation (keyboard test); skip link changing the address (keyboard test); blank waiver accepted (waiver test).
- `uvx ruff@0.14.10 format --line-length 120` and pyflakes are clean on the three new test files.
- First runs found two harness bugs (GET with a `null` body; a log file still locked after killing the launcher on Windows, now stopped through the shutdown API) and one app gap (the open project was not remembered across reloads, now fixed).

**Not done or not verified**
- No CI (LC-01). The browser tests need Windows with Edge; on other systems they skip.
- The private Phase I archive was not imported here (LC-07 asks for "actual private fixture"); the synthetic equivalent passes in the browser and the API tests, and `test_app.py` runs the private one when `LC_PHASE1_ZIP` is set.
- No screen-reader or real 200% zoom test; the 640 px viewport stands in for zoom.
- Spec E2E items outside Gate A (budget expense, weekly review, feedback-to-task) do not exist yet.

**Next:** the Gate A review against the evidence matrix below (the open items listed under it need owner decisions or the private archive). Gate B starts with the frontend spike (D-002).

## Previous ticket: GA-11a UI fixes and keyboard pass (complete, committed as e168f74 and fast-forwarded into main)

**Branch:** `ga-11a-ui-fixes` (from `main` @ e1975b9).

**Covers:** F14 (LC-04 to LC-06 UI items). The owner split GA-11 into 11a (this) and 11b (Playwright with installed Edge, Gate A evidence matrix) and deferred pagination to Gate B (D-023). UI rules in D-024. No server, schema or dependency change.

**Changes (`static/ui.js`, `static/index.html`, `static/style.css`)**
- **No native dialogs.** A single in-page dialog (`ask`) replaces every `alert`, `confirm` and `prompt`: archive, quit, import preview and duplicate, reopen rationale, waiver notes, and restore. Restore now picks the backup from a list and checks the typed `RESTORE` inside the dialog; the server check stays.
- **Form errors** appear under the form heading (`role="alert"`); the fields the server names get `aria-invalid` and focus. Cancelling a rationale or waiver leaves the form open and unsaved.
- **Unsaved changes:** Cancel, Escape and closing the tab ask before discarding a changed form.
- **Task order** (spec): pinned, overdue, priority, due date, creation order, on the Overview and the Tasks list and board. Month-only dates are overdue only after the month ends. Cards show **Pinned n** and **Overdue** as text, and the blocker reason.
- **Overview:** "Top n of N ready tasks", and a separate **Blocked** list with "n of N".
- **Search** covers titles and notes only (no ids, revisions or hidden fields), updates as you type, and keeps focus.
- **Filters** (search, status, board/list) are saved per project in the browser; the page is saved too. "Showing n of N tasks (filtered)" and **Clear filters** appear when a filter is active.
- **Keyboard and accessibility:** skip link, `aria-current` on the current page, focus to the page heading after navigation and after a re-render, visible focus ring, labelled search and status controls, labelled dialogs, board columns labelled with counts. Archived projects is now a normal page.
- A blocked-state fix: a whitespace-only waiver no longer counts as a waiver in the UI (matching the server).
- Tests: `tests/test_ui_static.py` (5 tests): no native dialogs, search fields, skip link and labelled dialogs, no inline script or style (CSP), filters saved per project.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 299 tests, OK (skipped=1)**. That is 298 passed and the optional private-archive skip. Two full runs on the final code, both OK; the runs during the ticket (294 tests, before the static tests) were OK too.
- Mutation check: putting a `confirm(` call back fails `test_no_native_dialogs`.
- Browser smoke (built-in browser, temporary data folder, synthetic Phase I fixture imported through the API, no dialogs stubbed):
  - order and overdue checked against crafted tasks for 2026-12-08: pinned 1, pinned 2, overdue P2, overdue P3, P0 by due date (a day before a month), then creation order; `2026-12` is not overdue on 2026-12-31 and is on 2027-01-01; a day is not overdue on that day
  - search: typing keeps focus; ids and "revision" do not match; "Showing 11 of 67 tasks (filtered)"; reload keeps the filter; a second project shows no filter; switching back restores it
  - New task: Escape with typed text asks "Discard changes?" with focus on Cancel; Enter keeps the form and the text; a blank title shows the server error in the form, marks and focuses Title
  - completing blocked T013: the completion-note error focuses that field; then the waiver dialog refuses a blank note, Escape leaves the task unchanged, and a note completes it with the waiver stored; focus returns to the heading
  - reopening T013 with done dependent T014 asks for a rationale and names T014 afterwards
  - restore: backup list, check summary, lowercase `restore` refused in the dialog, `RESTORE` restored and named the rollback file
  - keyboard: skip link focuses the heading without changing the address; Tab reaches Edit/Export/Archive with a visible ring; Archive opens with focus on Cancel and Enter cancels
  - 640 px wide (about 200% zoom on a 1280 px screen): toolbar wraps, nothing clipped
  - board view keeps focus on its toggle and is saved; Quit asks, then stops the server
  - the console shows only the 422 responses caused on purpose
- `uvx ruff@0.14.10 format --line-length 120` and pyflakes are clean on `tests/test_ui_static.py`. There is no JS linter (Node is not installed); the browser loaded the script without errors.

**Not done or not verified**
- The import dialogs (preview and duplicate) were not exercised in the browser, because the file picker cannot be driven here; GA-11b's Playwright tests can upload a file.
- No automated browser tests yet (GA-11b). No screen-reader test.
- Tasks have no due-date field in the API or forms; the order uses `due_date` when present (imports can set it) and the planning month otherwise.
- No pagination (D-023, Gate B). No global search across projects, quick add or keyboard shortcuts (spec items for later gates).
- The restore preview still counts archived projects without marking them.

## Previous ticket: GA-10 Projects (complete, committed as f3f89ca; main fast-forwarded to include GA-9 and GA-10)

**Branch:** `ga-10-projects` (from `ga-9-backup-restore` @ 4da981f). Before merging, both branches were reviewed and checked on the tip: 294 tests OK (skipped=1), pyflakes clean, ruff format clean, `--smoke` exit 0.

**Covers:** F15 (LC-04): archive/unarchive, minimal per-project JSON export, list ordering. Decision D-022. No schema change, no new dependencies.

**Changes (`app.py` unless noted)**
- **`POST /api/v1/projects/{id}/archive`** and **`/unarchive`** `{revision}`: set or clear `archived_at` (UTC), bump the revision, record `project.archived` / `project.unarchived` audit events. A stale revision is 409; archiving an archived project (or unarchiving an active one) is 409; an unknown project is 404.
- An archived project stays read-only and hidden: detail and all edits are 404 (the existing rule). Nothing is deleted.
- **`GET /api/v1/projects?include_archived=true`** adds archived projects after the active ones.
- **`GET /api/v1/projects/{id}/export`** (active or archived): `{format: "launch-control-project-export", version: 1, exported_at, schema_version, project, tables}`. Every table with a `project_id` column, all rows including archived ones, creation order, one read snapshot. Sent as an attachment with an ASCII file name `launch-control-<name>-<YYYYmmdd>.json`. Not importable; the portable v2 archive stays LC-17.
- **Order:** the project list is active first, then name ignoring case (Unicode case folding), exact name, creation time, id. Previously it was a binary `ORDER BY name`. Detail lists now all have an `ORDER BY`: months by month, tasks, recurrences, resources and dependencies in creation order (gates unchanged, plan order).
- **Import:** a duplicate whose existing project is archived returns `archived: true`; the UI says to unarchive it instead of trying to open it.
- **UI (`static/ui.js`):** Overview has **Export project** and **Archive project** (with a confirmation). The sidebar has **Archived projects**, listing each with **Export** and **Unarchive**. Export fetches with the CSRF header and saves through a blob link.
- README: a Projects section (archive, export, what the export holds, order).
- Tests: `tests/test_projects.py` (16 tests):
  - archive hides the project and keeps its rows; unarchive brings it back; audit events per project only
  - an archived project refuses detail, project edit, task create/edit/complete and gate create (all 404), with no change
  - double archive and unarchive of an active project are 409; a stale revision is 409 and changes nothing
  - unknown project, bad bodies and a bad `include_archived` value; session, CSRF and origin required (export too)
  - re-import of an archived project reports `archived: true`
  - export of an archived imported project: every table, the 67/9/19/5/8/76 synthetic counts plus an archived task, the import record, audit history, only that project's rows; no session secrets; creation order; Unicode kept; safe file names; 404 for an unknown project; export changes nothing
  - order: case-insensitive project names with ties, identical names, and stable detail lists

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 294 tests, OK (skipped=1)**. That is 293 passed and the optional private-archive skip. Two full runs, both OK (before and after formatting).
- Mutation checks (scratch copy, not committed), each against `test_projects.py`; every one was caught: no audit event, 3 failing; no already-archived check, 1; case-sensitive order, 1; archived not listed last, 1; export skips archived tasks, 1; export refuses archived projects, 1; months unordered, 1; no `archived` flag on re-import, 1 error.
- Browser smoke (built-in browser, temporary data folder with a non-ASCII name, `confirm` stubbed, started through a scratch wrapper that captured the startup URL):
  - two projects listed as `alpha`, `Zebra Ünïcode`
  - **Export project** produced `launch-control-alpha-20261208.json` with 32 tables and the notice; no console errors from the download
  - **Archive project** removed `alpha` from the list, showed the notice, and it appeared under **Archived projects** with its UTC time
  - **Export** from the archived list included `archived_at` and the `project.archived` audit event
  - **Unarchive** brought it back, selected and on Overview
  - the log has the archive, unarchive and export lines with project ids only (no names, paths or tokens); Quit stopped the server
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_projects.py`. Pyflakes is clean.

**Not done or not verified**
- Whether the browser pane actually wrote the file to a downloads folder was not checked; the saved content was read from the blob.
- An archived project cannot be viewed in the app, only exported (D-022).
- No permanent delete (D-022). No settings screen (also in F15, spec "Settings"); left for a later ticket.
- The export has no import and no attachments (none exist yet); portable v2 is LC-17.
- The export is built in memory; it was not measured on a large project.
- The UI still uses `confirm()` and `prompt()` (F14, GA-11).
- The restore preview's project counts and names include archived projects without marking them (review note, for GA-11).

## Previous ticket: GA-9 Backup and restore (complete, committed as 4da981f and fast-forwarded into main)

**Branch:** `ga-9-backup-restore` (from `main` @ bdc9dff).

**Covers:** F11 (LC-02). The owner approved the restore design and chose to prune only daily backups (D-021). No schema change, no new dependencies.

**Changes (`app.py` unless noted)**
- **Verified backups.** `write_backup(kind)` copies with the SQLite backup API into a `.partial` file, switches the copy to a single-file journal, checks `quick_check` and the schema version, and only then renames it to `<kind>-<YYYYmmdd-HHMMSS>-<id>.sqlite`. A failed write or check leaves no file.
- **Kinds:** `manual` (Create backup), `daily`, `pre-import` (GA-8 import), `pre-restore`, and the existing `pre-migration`. Files from before GA-9 have no kind and are listed as manual.
- **`GET /api/v1/backups`** lists backups newest first: `{filename, kind, created_local, size}`.
- **Daily backup on first use.** On the first `/api/v1` request of each local day, a database that has projects gets a `daily` backup, unless one exists for today. It never fails the request; errors go to the log. Only the launcher turns this on, so in-process tests and `--smoke` are unaffected.
- **Retention (D-021):** only `daily` backups are pruned, after each daily backup. The newest of each of the 7 most recent days that have one is kept, plus the newest of each of the 4 most recent ISO weeks. Other kinds are never deleted automatically.
- **`POST /api/v1/restore/preview`** `{filename}`:
  - only a name that matches the backup pattern and exists in `backups/`, otherwise 404
  - copies it to `DATA/restore-staging/`, then checks `integrity_check`, `foreign_key_check` and the schema version; a newer version is refused, version 0 is "not a Launch Control database", and an older one is upgraded in staging (the backup file is untouched)
  - returns `{restore_id, filename, version, upgraded_to, counts, current, project_names}`; failures are 422 and leave no staging file
  - there is one pending preview at a time, and a restart drops it
- **`POST /api/v1/restore`** `{restore_id, confirm: "RESTORE"}`:
  - a wrong confirmation is 422 on `confirm`; an unknown, replaced or used preview is 409
  - new requests wait and open connections finish first (`DatabaseGate`; 409 after 30 s)
  - a verified `pre-restore` backup of the live data is written; if that fails, nothing is restored (500)
  - the staged copy is written into the live database with the backup API in one write transaction, so a failure leaves the live data unchanged (500 naming the rollback file); a failed check afterwards puts the rollback copy back
  - returns `{restored, rollback_backup}` and logs both file names
- **`DatabaseGate`:** `db()` connections share the database; the restore needs it alone. Shared use is re-entrant per thread, so the pre-import backup inside an import cannot deadlock against a waiting restore.
- `migrate()` takes a `path` and `backup_first`, used only for the staging copy.
- **UI (`static/index.html`, `static/ui.js`):** **Restore backup** lists up to 20 backups by number, shows the check result and backup-versus-current counts, and needs `RESTORE` typed. Afterwards it reloads the project list and names the rollback file.
- README: backups, kinds, retention, restore and manual inspection.
- Tests: `tests/test_backup_restore.py` (27 tests):
  - backups: verified single file and listing; no file left after a failed write or a failed check; kinds parsed and other files ignored; the import backup is labelled
  - retention over 40 days, two backups a day: other kinds kept, and pruning is stable
  - daily backup: off by default; once a day through a request; empty workspace skipped; failures logged without breaking the request; pruning
  - restore: a full roundtrip (data, rollback content, WAL mode, staging cleared, the app keeps working, a preview is used once, and undo by restoring the rollback copy)
  - refusals: confirmation, unknown or replaced or restarted preview, bad names; a non-SQLite file; a readable database that fails the integrity check; a byte-damaged backup; a newer version; a non-Launch Control database; broken references
  - an older backup upgraded in staging (synthetic 0002 migration)
  - failures: a write failure into live (page-size mismatch) and a failed rollback backup both leave the data unchanged
  - session, CSRF and origin required; the restore waits for an open request
  - the gate: timeout, nested shared use, new requests waiting
  - **crash:** a separate process killed part-way through writing a backup into the live database leaves it intact (integrity ok, original data)

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 278 tests, OK (skipped=1)**. That is 277 passed and the optional private-archive skip. Four runs, all OK (three before and one after removing two unused test imports).
- Mutation checks (scratch copies, not committed), each against `test_backup_restore.py`: no exclusive gate, 2 failing tests; no integrity check, 1; no foreign key check, 1; pruning every kind, 1; no confirmation check, 1; a non-re-entrant gate, 6; no newer-version refusal, 3; no rollback backup, 2. The first integrity-check mutation survived, because the byte-damaged fixture fails earlier as unreadable; a fixture that opens but fails `integrity_check` was added.
- Browser smoke (built-in browser, temporary data folder with a non-ASCII name, `prompt` and `confirm` stubbed):
  - Create backup saved `manual-…`
  - typing `restore` in lowercase was refused with the message and ref, and nothing changed
  - `RESTORE` replaced two projects with the backed-up one and named the `pre-restore` file
  - restoring that `pre-restore` file brought both projects back, and a reload kept them
  - staging was empty afterwards; the log has the restore lines and no local paths
  - Quit exited with code 0
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_backup_restore.py`. Pyflakes is clean.

**Not done or not verified**
- The user cannot choose the backup location (spec "user can choose location"). Backups stay in `DATA/backups`.
- There are no attachments yet, so there are no attachment hashes to check.
- Restore works only from files in the backups folder; there is no upload.
- Nothing warns when backups use a lot of space, and non-daily backups grow without limit.
- The daily backup was not seen in the browser smoke (it starts only once a project exists at the day's first request); the tests cover it.
- Writes wait while a restore or a pre-import backup runs; this was not measured on a large database.
- The UI uses `prompt()` (F14, GA-11).

## Previous ticket: GA-8 Import hardening (complete, committed as bdc9dff and fast-forwarded into main)

**Branch:** `ga-8-import-hardening` (from `main` @ 56c20d2).

**Covers:** F10 (LC-07), and owner decision D-019 (imported gate and task status). No schema change, no new dependencies.

**Changes (`app.py` unless noted)**
- **Canonical digest.** The duplicate check uses SHA-256 over `project.json` re-serialised with sorted keys plus the guides by name. Repacking, recompressing, reformatting the JSON, adding a README or wrapping the files in a folder no longer creates a second project. Projects imported before GA-8 stored the raw ZIP digest, which is still matched.
- **Skip or clone.** A duplicate preview returns `{duplicate: true, id: <existing>, counts, resources, digest, warnings}`, and a duplicate commit without `clone` writes nothing and takes no backup. `clone: true` imports a separate copy, with `clone_of` in its audit event.
- **Source validation.** A Pydantic model of the Phase I document (`PhaseOneSource`, strict types, length limits, ASCII months, non-negative finite budgets and hours, task priority and status values) runs before any write. Errors are 422 with field paths, for example `tasks.3.priority`. Reference errors also name the record: missing gate or dependency, self or repeated dependency, duplicate task, gate, month or recurring-task id, and a task from another project. `NaN`/`Infinity` and duplicate keys are refused with a clear message, and a UTF-8 BOM is accepted. Studio, engine, north star, estimate, gate and task month may be null.
- **Warnings** in every preview (`warnings: [{code, message, field?, count?, files?}]`):
  - `unknown_field`, grouped by path with a count (for example `tasks[].color`). Unknown fields are kept: the import record now stores the **original `project.json` text**.
  - `ignored_files`: entries other than `project.json` and the numbered guides.
  - `gate_status_reset` and `task_status_reset` (D-019, below).
- **Imported status (D-019).** Every gate is imported as `pending`, and a `done` task as `not_started`, because Phase I has no evidence or completion notes. Each changed record gets an audit event (`milestone.imported`, `task.imported`) with the source status. Other task statuses are kept; an unknown task status is still a 422.
- **Single-folder ZIP.** An archive whose entries all sit in one top-level folder (with or without its directory entry) is accepted. Deeper nesting, a mix of folder and root files, and unsafe folder names (`..`, empty, drive or backslash) are refused.
- **Namespaces.** Months (external id = the month), recurrences, guides (external id = file name) and the import record now use the `phase1` namespace, like gates and tasks.
- **Backup only on a real commit.** The digest, validation, references and duplicate check all run first. The backup is taken inside the import transaction while it holds the write lock, so it is exactly the state before the import. A rejected commit leaves no backup. If the backup fails, nothing is imported (500 with a clear message). The commit response includes the backup file name.
- A `project.imported` audit event records the digest, counts and `clone_of`.
- **UI (`static/ui.js`):** the import confirmation lists the counts by name and up to 12 warnings. For a duplicate it asks whether to import a separate copy; Cancel opens the existing project.
- README: the import workflow.
- Tests:
  - `tests/test_import_hardening.py` (24 tests): repack variants found as duplicates; changed content is not; legacy digest; clone; a 22-case type table and a 9-case reference table, each with its field path; NaN, duplicate keys, version, BOM, nullable fields; unknown-field and ignored-file warnings with the original text stored; gate and task status rules with audit; single-folder and refused layouts; namespaces; no backup on five kinds of rejected commit; the backup holds the pre-import state; a failed backup imports nothing.
  - `tests/test_import_synthetic.py`: the duplicate test checks the new response, and the isolation test uses `clone` (a repack is now a duplicate).
  - `tests/fixtures/synthetic_phase1.py`: `build_archive` can wrap entries in a folder and choose the compression. Default output is byte-identical.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 251 tests, OK (skipped=1)**. That is 250 passed and the optional private-archive skip. Four runs on the final code, all OK.
- Mutation checks (scratch copies, not committed), each against the import tests: raw-ZIP digest instead of canonical, 5 failures; keeping imported gate status, 1; keeping done tasks, 1; backup before checks, 5; no single-folder support, 5; no unknown-field warning, 1.
- Browser smoke (built-in browser, temporary data folder with non-ASCII name, file picker and `confirm` stubbed):
  - a folder-wrapped archive with a passed gate, a done task, an unknown field and a README imported; the confirmation listed all four warnings
  - the Roadmap showed every gate pending with no evidence
  - re-import: Cancel opened the existing project with no new backup; OK imported a separate copy
  - two backups for two commits; the log has only request lines, no source text
  - Quit exited with code 0
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_import_hardening.py` (unrelated reformatting in other files reverted). Pyflakes is clean; the old unused variable in `load_import` is gone with the rewrite.

**Not done or not verified**
- The private Phase I archive was not imported. If it uses gate or task status values other than the documented ones, gates still import (as pending, with a warning), but an unknown **task** status is refused with its field path.
- Budgets are converted with a fixed factor of 100. The spec asks for the currency exponent (JPY has none); this is not in GA-8's scope.
- Merge by external-ID mapping with a per-field diff (spec) is not implemented; only skip or clone.
- The source status of a gate is only in the audit log; Review History does not show it.
- macOS archives with `__MACOSX/` entries are refused as mixed layouts.
- No API or UI lists import records or audit events.

**Next ticket:** GA-9 Backup and restore (restore overwrites the live database, so it needs owner approval).

## Previous ticket: GA-7 Gate reviews (complete, committed as 56c20d2 on main)

**Branch:** `ga-7-gate-reviews` (from `main` @ b5aa8ca).

**Covers:** F4 (LC-06), and the Overview gate part of F14. No schema change (`milestones.actual_date` and `audit_events` already exist), no new dependencies.

**Changes (`app.py` unless noted)**
- **`POST /api/v1/projects/{p}/milestones/{i}/review`** with `{decision, review_note, evidence?, revision}`:
  - `decision` is one of the five gate states.
  - **Every decision needs a review note** (trimmed, non-blank). Passing also needs non-blank evidence, from the body or already stored. Omitted or `null` evidence keeps the stored evidence.
  - Passing sets `actual_date` to today. A re-review of a passed gate keeps the first date; any other decision clears it.
  - Each review appends a `milestone.reviewed` audit event (previous status, new status, evidence, note, actual date) in the same transaction, and bumps the revision.
  - Stale is 409, and concurrent reviews have one winner.
- **`GET /api/v1/projects/{p}/milestones/{i}/reviews`** returns the history, newest first, from the audit log: `{items: [{at (UTC, ISO with Z), previous_status, status, evidence, review_note, actual_date}], next_cursor: null}`. Later edits never rewrite it.
- **PATCH no longer changes gate state (F4).** It edits title, acceptance criteria and target month. Resending `status`, `evidence` or `review_note` unchanged is accepted; changing them is 422 naming the field and pointing to Review.
- **Create** refuses a non-pending `status` or any `evidence` or `review_note` with a 422. Before, these were silently ignored. The old UI body (`status: "pending"`, nulls) is still accepted.
- **`POST …/tasks/{id}/complete`:** a `null` `completion_note` now means "use the stored note", like omitting it (found by the smoke test, see below).
- **Milestone order:** `GET /projects/{id}` returns milestones in plan order: by target month, unscheduled last, then as created or imported.
- **UI (`static/ui.js`):**
  - The milestone Edit form has the planning fields only. A new **Review** form (decision, evidence, review note) and **History** button are on each Roadmap card, which also shows status, target month, pass date, evidence and the last review note.
  - The Overview's "Next milestone" is the first pending or ready-for-review gate in plan order (F14), with its evidence state and a Review button. Deferred and failed gates are listed in a warning line, not shown as "next".
- README: the milestone workflow.
- Tests:
  - `tests/test_gate_reviews.py` (17 tests): the pass rules, a note for every decision, stored and null evidence, defer and fail with a rationale, pass dates, rejections that change nothing, scope and auth, concurrency, append-only history (order, content, unchanged by later edits, per gate), create and PATCH refusals, and plan order.
  - `tests/test_characterisation.py`: the F4 whitespace-evidence and audit expected-failure markers are removed (both now go through Review). The pass test uses Review, and a new test checks that PATCH cannot pass a gate.
  - `tests/test_partial_updates.py`: the GA-5 gate tests that passed gates through PATCH now use Review, plus a test that PATCH refuses review fields.
  - `tests/test_completion.py`: null note on complete.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 227 tests, OK (skipped=1)**. That is 226 passed and the optional private-archive skip. **No expected failures remain.** The suite was run 3 times before the null-evidence fix and once after, all OK.
- Mutation checks (scratch copies, not committed): with the review audit removed, 5 tests failed; with the PATCH lock removed, 8; with the evidence check removed, 2; with milestone ordering removed, 1.
- Browser smoke (built-in browser, temporary data folder, two runs):
  - **Run 1 found a bug:** the review form sends `null` for a blank evidence box, which was rejected as "Input should be a valid string". Deferring needed evidence, and a pass without evidence gave a type error instead of the rule. Fixed (null keeps the stored evidence) and covered by tests.
  - Run 2:
    - the new-gate and Edit forms show only planning fields, and Roadmap cards are in plan order
    - a pass without evidence shows "Evidence is required to pass a gate"
    - a pass with evidence records the date and shows in History
    - deferring works, and renaming the deferred gate keeps its status
    - the Overview shows the next open gate and flags the deferred one
  - The audit rows matched. The log has no evidence or note text. Quit exited with code 0 both times.
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_gate_reviews.py`. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Not done or not verified**
- Imported gate status is still taken verbatim (`passed` without evidence, or an unknown value). This is listed for GA-8 ("status validation").
- There is no link between a gate and its tasks in the review (for example, open tasks under a gate being passed). The spec does not require it.
- Review history is not paginated (`next_cursor` is always null).
- Other F14 items (search over JSON, task ordering, `alert()`, unsaved-change warning) remain for GA-11.
- Open question from GA-6 still stands: reopening a subtask under a done parent is not restricted.

**Next ticket:** GA-8 Import hardening.

## Previous ticket: GA-6 Completion consistency (complete, committed as b5aa8ca on main)

**Branch:** `ga-6-completion-consistency` (from `main` @ d7bc654). The changes are not committed yet.

**Covers:** F2 and F3 (LC-05), and owner decisions D-004 (reopen rule) and D-005 (parent completion). No schema change (`task_dependencies.waiver_note` and `audit_events` already exist), no new dependencies.

**Changes (`app.py` unless noted)**
- **Per-edge waivers (F3):**
  - `waivers` in a task PATCH, and in the new complete endpoint, maps predecessor id to a note; `null` clears it.
  - Notes are trimmed, 1 to 2,000 characters; blank is rejected.
  - Waivers apply after `dependencies`, so a new edge can be waived in the same request.
  - A key that is not a predecessor of the task is 422 `invalid_reference` naming `waivers.<id>`.
  - A waiver change bumps the task revision. Resending the same note changes nothing.
- **Completion rules** (`check_completion`), on both PATCH and complete:
  - evidence is required
  - **no open subtasks (D-005)**: open means not done, not canceled and not archived; the error names them
  - **every predecessor done or waived**: a canceled predecessor counts only when waived; the error names the unmet ones
  - Clearing a waiver that a done task relies on is rejected.
- **`POST /api/v1/projects/{p}/tasks/{i}/complete`** (spec §8), body `{revision, completion_note?, waivers?}`:
  - An omitted note uses the stored one.
  - Everything happens in one transaction: if any rule fails, no waiver is kept.
  - An already done task is 422.
- **Reopen rule (F2, D-004):** a task leaving `done` (to any other status, canceled included) while done tasks rely on it through unwaived edges is 422 naming `rationale`. The message lists those tasks.
  - With `rationale` (trimmed, non-blank) the change goes through. The dependents are not changed, and the response lists them as `affected_dependents: [{id, title}]`.
  - A `rationale` on any other edit is 422, so it is never silently dropped.
  - Waived edges and archived dependents do not count as affected (D-017).
- **Audit events** (`audit_events`, append-only, inside the same transaction, so failed requests leave none):
  - `task.completed` records via (create, edit or complete), the note and the waivers relied on.
  - `task.reopened` records the new status, the rationale and the affected dependents.
  - `dependency.waived` and `dependency.waiver_cleared` record the edge, the note and the previous note.
- **UI (`static/ui.js`):**
  - When an edit is refused for a missing rationale, the form asks for one with `prompt()` and resends the same edit.
  - When completion is refused for unfinished predecessors, it asks for a waiver note for each one, then resends. Cancelling leaves the task unchanged and the form open.
  - After a reopen, the notice lists the dependents that are still done.
  - Error text no longer repeats a field error that only restates the message.
- Tests:
  - `tests/test_completion.py` (23 tests): waivers (set, clear, same-request edges, invalid keys and notes, audit), the complete endpoint (stored note, atomic waivers, rejections, scope, auth), parent completion (open, done, canceled, archived and nested subtasks), reopen (every target status, rationale handling, waived or archived dependents, unrelated edits), and audit content with rollback.
  - `tests/test_characterisation.py`: the F2/D-004 and D-005 expected-failure markers are removed.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 209 tests, OK (skipped=1, expected failures=2)**, four full runs. That is 206 passed and the optional private-archive skip. The remaining expected failures are F4 ×2 (whitespace evidence, gate audit), for GA-7.
- Mutation checks (scratch copies, not committed): ignoring waivers failed 6 tests; removing the reopen check failed 6; removing the subtask check failed 3.
- Browser smoke (built-in browser, temporary data folder, `prompt` stubbed to answer or cancel):
  - Reopening a done predecessor through the edit form asked for a rationale, saved, and listed the still-done dependent.
  - Completing a task behind a canceled predecessor asked for one waiver note and saved.
  - Cancelling the rationale prompt left the task done and showed the error once.
  - Quit exited with code 0.
  - The audit rows matched, and the log contained no notes, titles or token.
  - The first smoke run caught a syntax error in the new UI code (a literal line break in a string), fixed before this run.
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_completion.py`. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Not done or not verified (open questions for the owner)**
- Reopening a **subtask** of a done parent, or moving an open task under a done parent, is not blocked. D-005 covers completing the parent only.
- An explicit `blocker` text or `blocked` status does not need anything beyond the normal completion note. Waivers cover blocking by dependencies (D-017).
- There is no API or UI to read the audit log yet.
- Imported tasks are not checked against these rules (GA-8).
- The UI uses `prompt()` and `alert()` (F14, GA-11). The UI does not call the complete endpoint; the edit form keeps using PATCH, which applies the same rules.

**Next ticket:** GA-7 Gate reviews.

## Previous ticket: GA-5 Partial updates and dependency endpoints (complete, committed as d7bc654 on main)

**Branch:** `ga-5-partial-updates` (from `main` @ 7762fe3). The changes are not committed yet.

**Covers:** F1 and F9 (LC-05). No schema change, no new dependencies, no UI change.

**Changes (`app.py` unless noted)**
- **Partial PATCH (F1)** for tasks, milestones and projects. Only the keys present in the body are written (`model_dump(exclude_unset=True)`).
  - Omitted fields and dependency edges are untouched.
  - An explicit `null` clears a nullable field. `null` for `title`, `name`, `priority`, `status` or `dependencies` is a 422 naming the field.
  - A body with only `revision` changes nothing and keeps the revision. A stale revision is still 409.
  - PATCH responses now include the new `revision` (`{"ok": true, "revision": n}`).
  - Order of checks: 404 (missing or other project), then 409 (stale), then 422 rules.
- **Task `dependencies` in PATCH** sets the exact predecessor set. Only the difference is written: unchanged edges keep their `waiver_note`, and an edge-only change bumps the task revision. Resending the same set does not.
- **Rule checks on merged state** (D-016):
  - Task completion rules run when a task becomes done, or when its evidence or predecessors change while done. An unrelated edit (title, rank) to a done task is no longer blocked by a pre-existing inconsistency, such as a reopened predecessor (F2, GA-6).
  - The gate pass rule runs when a gate becomes passed, or when its evidence or review note changes while passed. A passed gate cannot lose its evidence, and an imported passed gate without evidence can still be renamed.
- **Dependency endpoints** (spec §8):
  - `POST /api/v1/projects/{p}/tasks/{i}/dependencies` with `{predecessor_id, revision}` returns **201** with `{task_id, predecessor_id, revision}`.
  - `DELETE /api/v1/projects/{p}/tasks/{i}/dependencies/{pred}?revision=N` returns 200 with the same shape.
  - Both bump the task revision and need session, CSRF and Origin like every mutation.
  - Errors: duplicate edge, missing or other-project predecessor 422 `invalid_reference`; self or cycle 422 `validation`, naming `predecessor_id`; unfinished predecessor on a done task 422; stale 409; missing task, edge or project 404; missing or invalid `revision` 422.
- **Cycle check (F9):** `graph()` is now Kahn's algorithm with in-degree counts, O(V+E); it is still used by import. Edits use `reaches()`, a single iterative walk from the new predecessors, O(V+E). A new task skips the walk, because it has no dependents.
- **Write lock:** task, milestone, project and dependency writes take `BEGIN IMMEDIATE` before reading, so rules are checked against the state that is written. Without it, two concurrent opposite edges could form a cycle (shown by mutation test).
- Tests:
  - `tests/test_partial_updates.py` (37 tests): partial PATCH for all three record types, null handling, no-op and stale revisions, waiver notes kept, rollback of a failed PATCH, completion and gate rules on merged state, both endpoints (success, every rejection, scope, validation, auth), concurrent opposite edges (5 rounds, exactly one wins), and a 10,000-task chain (graph under 1 s, a cycle rejected and an edit saved under 3 s).
  - `tests/test_characterisation.py`: the F1 ×2 expected-failure markers are removed, and so is the F4 "title edit does not unpass gate" marker, which this fix also covers (the review calls it "F1 applied to gates").

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 186 tests, OK (skipped=1, expected failures=4)**, three runs in a row. That is 181 passed and the optional private-archive skip. The remaining expected failures are F2/D-004, D-005, and F4 ×2 (whitespace evidence, gate audit).
- Mutation checks (scratch script, not committed):
  - With the write lock disabled, the concurrency test failed in 3 of 3 runs (a cycle formed, or both requests succeeded).
  - With the pre-GA-5 `graph()`, the 10,000-task chain took **13.1 s**, against under 1 s now.
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_partial_updates.py`; every diff hunk is GA-5 code. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Not done or not verified**
- No browser smoke run. The UI is unchanged and still sends full bodies, which the tests cover (`test_full_ui_body_still_works`, `test_valid_ui_shaped_bodies_still_accepted`).
- The UI does not use the new dependency endpoints yet.
- Existing create endpoints still return 200, not the spec's 201. Only the new endpoint returns 201 (D-016).
- `If-Match` is not supported; revisions go in the body or, for DELETE, the query.
- `detail()` still loads the whole project, so a 10k-task project page is slow regardless of F9.

**Next ticket:** GA-6 Completion consistency (D-004 and D-005 are decided).

## Previous ticket: GA-4 Session hardening (complete, committed as 7762fe3 on main)

**Branch:** `ga-4-session-hardening` (from `main` @ f90336e). The changes are not committed yet.

**Covers:** F6 (LC-03). This is a security change, approved by the owner on 2026-12-08. The owner chose localStorage for the CSRF value (D-015). No schema change, no new dependencies.

**Changes**
- `app.py`:
  - `new_run_secrets()` issues a fresh startup token, session and CSRF value. The launcher calls it at every start, and earlier values stop working.
  - The startup token is **single use**. It also **expires** after `TOKEN_TTL` = 600 s, and an expired or refused token is never revealed as such.
    - Redemption is atomic under a lock, so 8 concurrent exchanges have exactly one winner.
    - A wrong token, or a request without the right Origin, does not use it up.
  - `same_secret()` compares in constant time on UTF-8 bytes. Missing or non-ASCII values are rejected (401/403), never a 500.
  - Every `/api/v1` request, GET included, needs the session cookie **and** the `X-CSRF` header. Mutations still also need the exact Origin.
  - `GET /api/v1/session` is **removed**. The CSRF value is returned only by the one successful token exchange, so a cookie leaked to another loopback port cannot be turned into access.
  - The refusal messages tell the user what to do: use the opened tab, or restart.
- `static/ui.js`:
  - The CSRF value is kept in `localStorage`, which is scoped to this origin including the random port.
  - Reloads and new tabs work while the app runs. A reused startup link falls back to the stored value.
  - The stored value is removed on a 401/403 and on Quit.
  - API errors now carry `status`.
- Tests:
  - `tests/test_session.py` (15 tests):
    - single use, wrong-token and origin-refusal cases that do not consume the token
    - expiry, concurrency (one winner), non-ASCII inputs, cookie attributes
    - rotation invalidates the old cookie
    - reads need CSRF, the cookie alone cannot obtain CSRF from any endpoint, and the resume endpoint is gone
    - forged cookie is 401; health and static files stay open
  - The F6 expected-failure marker is removed.
  - The harness (`support.py`, `test_app.py`) issues fresh secrets per test.
- README: session troubleshooting.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 149 tests, OK (skipped=1, expected failures=7)**. That is 141 passed and the optional private-archive skip. The remaining expected failures are F1 ×2, F2/D-004, D-005 and F4 ×3. Three further full runs also passed.
- Browser smoke (built-in browser, two runs, temporary data folders):
  - the startup link opened a session and the hash was stripped
  - a reload and a second tab both worked
  - the used link in a new tab was refused by the server (log shows `POST /api/session 403`) and the tab fell back to the stored session
  - with localStorage cleared, `GET /api/v1/projects` and `GET /api/v1/session` both returned 403 using the cookie alone, and the page showed the no-session guidance
  - Quit cleared localStorage and the server exited
  - the startup token never appeared in the log
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_session.py`. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Residual risks**
- The startup token still appears once in the OS browser-launch command line, and in the URL until the page strips it. It is useless after first use or 10 minutes.
- The CSRF value sits in the browser profile's localStorage until Quit or a refusal clears it. It is worthless after the app stops, and is never reissued for the same run.
- Another local OS user, or malware, is outside the threat model (spec §Security).

**Next ticket:** GA-5 Partial updates and dependency endpoints.

## Previous ticket: GA-3 Validation and errors (complete, committed as f90336e and merged to main)

**Branch:** `ga-3-validation-errors` (from `main` @ 7f17466), fast-forwarded into `main`.

**Covers:** F7, F8 and F18, plus 404 on scope mismatch (LC-03). No schema change, no new dependencies (Pydantic already ships with FastAPI).

**Changes (`app.py` unless noted)**
- **Error envelope:** every error is `{code, message, field_errors, request_id}`, with no stack traces or secrets.
  - Codes: `malformed` 400, `unauthorized` 401, `forbidden` 403, `not_found` 404, `conflict` 409, `length_required` 411, `too_large` 413, `unsupported_media_type` 415, `validation` 422, `invalid_reference` 422 (FK and uniqueness errors), `internal` 500.
  - `fail()` raises an `ApiError`. FastAPI validation errors become `field_errors` with dotted field paths. Invalid JSON, or a body that is not an object, is 400.
  - An unhandled exception is caught in the middleware, logged with a traceback, and answered with a 500 envelope that carries only the request id.
- **Request id:** a server-generated 16-hex id on every response (`X-Request-ID`). A client-supplied id is ignored.
- **Pydantic request models** with `extra="forbid"` for projects, tasks, milestones, import and session. Their fields mirror what the UI sends, and omitted fields keep the pre-GA-3 defaults, so PATCH semantics are unchanged (F1 stays for GA-5).
  - Strict types: no string-to-number or bool-to-int coercion.
  - ASCII months (`YYYY-MM`, with `""` treated as empty).
  - Length limits: titles 500; long text 20,000; workstream 100; blocker 2,000; studio and engine 200; ids 64; up to 500 dependencies, each listed once.
  - `estimate_minutes` 0 to 10,000,000; `pinned_rank` ±1,000,000.
  - `revision` is required on PATCH.
  - A null milestone `acceptance_criteria` is stored as `""` (F18).
- **Body size (F8):** POST, PATCH and PUT need `Content-Length`. It must be ASCII digits (otherwise 400) and at most 12 MB (otherwise 413). Both are decided before the body is read, and a body without the header is 411. The middleware no longer buffers the body.
- **Scope:** an edit to a task, milestone or project that does not exist in the URL's project is 404 (it was 409). 409 now means a stale revision only. Task and milestone existence is checked before any other rule.
- **Import:** source values that SQLite cannot bind (for example `studio` as an object) give 422 instead of 500. Months in imports are ASCII-only.
- **Local log** (`DATA/logs/launch-control.log`, rotating 1 MB × 5, set up by the launcher):
  - one line per request: id, method, path without query, status, duration
  - startup, the listening port, migration results, stop and startup errors
  - unhandled exceptions with a traceback
  - a redacting formatter replaces the token, session and CSRF values, and the data, app and home paths, in every line
- **UI (`static/ui.js`):** `api()` reads the body as text, so a non-JSON response gives a readable error. Error messages show the envelope message, each field error and `(ref <request id>)`.
- **Tests:**
  - `tests/test_validation_errors.py` (27 tests): envelope shape on every error path; a type-fuzz table over every field of every endpoint; UI-shaped bodies still accepted; 404/409/422 semantics; F18; size checks driven through raw ASGI to prove the body is never read; a 500 envelope with log redaction; request logging without bodies, queries or tokens; rotation.
  - `tests/test_characterisation.py`: the F7 and F18 expected-failure markers are removed. A PATCH without a revision now expects 422 instead of 409, and a cross-project edit expects exactly 404.
  - `tests/test_startup.py`: the smoke run also checks the log file.
- README: where the log is and what it contains.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 134 tests, OK (skipped=1, expected failures=8)**. That is 125 passed and the optional private-archive skip. The 8 remaining expected failures are F1 ×2, F2/D-004, D-005, F4 ×3 and F6. Three further full runs also passed.
- Browser smoke (built-in browser, temporary data folder):
  - created a project
  - created a milestone with blank acceptance criteria (F18), which succeeded
  - tried to pass the gate without evidence, and the error showed the message and its ref
  - a forced invalid task showed both field errors and a ref
  - the log matched the refs and contained no token, bodies or paths
  - Quit exited with code 0
- `uvx ruff@0.14.10 format --line-length 120` applied to the changed Python files. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Behaviour changes to know about**
- Unknown JSON fields are rejected with 422 (they used to be ignored).
- Requests without `Content-Length` are rejected with 411. Browsers and the test client always send it.
- `pinned_rank`, `estimate_minutes`, months and ids are type-checked strictly.

**Not done or not verified**
- Errors are still shown with `alert()` (F14, GA-11).
- Import source validation is limited to "no 500"; full checks are GA-8.
- Logs are not exposed in the UI.
- The smoke checklist was not re-run.

**Next ticket:** GA-4 Session hardening (security change, needs owner approval).

## Previous ticket: GA-2 Migrations (complete, committed as 7f17466 and merged to main)

**Branch:** `ga-2-migrations` (from `main` @ 4bf81cd), fast-forwarded into `main`.

**Covers:** F5 from the Gate A review (LC-02). No table, column or index changed, and `user_version` stays at 1. Existing databases need no work and get no backup on start.

**Changes**
- `migrations/0001_initial.sql`: byte-identical to `docs/spec/schema.sql` as committed in 4bf81cd. Its LF-normalised SHA-256 is pinned in the tests. The runtime no longer reads `docs/spec/`.
- `app.py` migration runner (`load_migrations`, `split_sql`, `pre_migration_backup`, `migrate`); `init()` now calls `migrate()`:
  - File names must be `NNNN_name.sql`, numbered from 0001 with no gaps or duplicates. Files are split into statements with `sqlite3.complete_statement`, which respects quotes, comments and trigger bodies.
  - Rejected before anything runs: transaction-control statements (BEGIN, COMMIT, END, ROLLBACK, SAVEPOINT, RELEASE, VACUUM), empty files and incomplete trailing SQL.
  - If the database is newer than the app, it is refused (`Unsupported database version …`) and left unchanged, with no backup.
  - A version-0 database that already has tables is refused as "not a Launch Control database".
  - A fresh, empty database is built to the latest version without a backup.
  - Before an existing database is upgraded, a backup-API copy goes to `backups/pre-migration-v<old>-to-v<new>-<time>-<id>.sqlite`. The copy is verified (`quick_check` and `user_version`) before any change. If the backup fails, nothing is migrated.
  - All pending steps run in one `BEGIN IMMEDIATE` transaction, followed by `PRAGMA foreign_key_check` and then the `user_version` bump. Any failure rolls everything back, and the error names the file and the kept backup.
  - The launcher prints the backup name after an upgrade. Migration errors stop startup with exit code 1 and a message, without a traceback.
- `tests/test_migrations.py` (14 tests): the hash pin and numbering of shipped migrations; the runner and pre-GA-2 `executescript` produce an identical `sqlite_master`; the runtime does not read the spec document; and, on a populated database under a non-ASCII path, these runner cases:
  - no-op at the current version
  - a fresh database
  - an upgrade from v1 to v3, with data preserved and a verified backup
  - `init()` runs pending steps, and runs again without a second backup
  - a failing step rolls back the whole upgrade
  - a deferred FK violation rolls back
  - a backup failure blocks the migration
  - newer, foreign and invalid migration sets are refused
  - a missing folder is refused
- README: "Database upgrades" under Recovery, and an updated "Scope and deviations".

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 107 tests, OK (skipped=1, expected failures=10)**. That is 96 passed; the skip and the expected failures are unchanged.
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py` and `tests/test_migrations.py`. Pyflakes is clean apart from the pre-existing unused variable in `load_import`.

**Not done or not verified**
- No real v1 workspace was migrated; there is no v2 migration yet. Upgrades were tested only with synthetic migrations on synthetic data.
- Pre-migration backups are not pruned. Retention is GA-9.
- Migrations that need `PRAGMA foreign_keys=OFF` (SQLite table rebuilds) are not supported, because the pragma cannot change inside a transaction. A future migration of that kind needs a runner extension, as noted in D-011.
- `scripts/smoke_windows.py` was not re-run for GA-2; the startup path is covered by the `--smoke` subprocess tests.

**Next ticket:** GA-3 Validation and errors.

## Previous ticket: GA-1 Startup reliability (complete, committed as 4bf81cd and merged to main)

**Branch:** `ga-1-startup-reliability` (from `main` @ d907fed), fast-forwarded into `main`.

**Covers:** F12 and F13 from the Gate A review (LC-01). No schema change, no new dependencies.

**Changes**
- `scripts/bootstrap.py` (new, standard library only). It prepares `.venv` for start.bat:
  - creates the venv only with Python 3.11 or 3.12
  - installs `requirements.lock` with `--require-hashes`, then checks that the packages import
  - writes `.venv/launch-control-install.json` (lock SHA-256 and Python version) only after both steps succeed
  - removes a stale sentinel before reinstalling, and reinstalls when the lock or the Python minor version changes
  - keeps a partial venv, so the next start retries the install
  - a matching sentinel means no pip call, so later starts work offline
- `start.bat` (rewritten):
  - uses the existing `.venv`, otherwise `py -3.12`, then `py -3.11`, then `python` on PATH
  - runs the bootstrap, then `app.py %*`
  - pauses only on failure
- `app.py` launcher (`main()` and helpers):
  - binds a random free 127.0.0.1 port by default (`SO_EXCLUSIVEADDRUSE` on Windows) and hands that socket to uvicorn, so there is no gap in which another program could take the port
  - `LC_PORT` pins a port; if the port is invalid or busy, startup exits with a message and leaves the other program alone
  - an exclusive OS lock on `DATA/instance.lock` refuses a second instance on the same data folder; the OS releases the lock if the process dies
  - a helper thread polls `/api/health` with no proxy and opens the browser only once it answers; if the server never becomes healthy, it is stopped
  - new flags: `--no-browser` and `--smoke` (start, pass the health check, stop)
  - exit codes: 0 stopped, 1 error, 2 bad configuration, 3 already running, 4 port unavailable
  - console output never includes the token or data paths, and encoding errors are escaped
- `POST /api/v1/shutdown` (session and CSRF required, like every mutation) returns 202 and stops uvicorn gracefully. It returns 409 when the app was not started by the launcher.
- UI: a **Quit** button with a confirmation; afterwards the page says the app has stopped.
- `tests/support.py`: sets a fixed placeholder origin for in-process tests, because the launcher now sets the origin at runtime.
- `tests/test_startup.py` (30 tests):
  - bootstrap sentinel logic, with pip faked
  - port parsing and binding; an occupied port is left working
  - instance lock
  - browser timing
  - shutdown endpoint authorisation
  - real `app.py` subprocess runs against a data path with spaces and non-ASCII characters (smoke, second instance, busy port, bad `LC_PORT`, newer DB version refused without a traceback)
  - an in-process run that stops through the shutdown endpoint
- `scripts/smoke_windows.py` (new): the scripted Windows smoke checklist (see README).
- README: startup, troubleshooting and smoke-checklist sections.

**Commands and results (2026-12-08, Windows 11, project venv Python 3.15.2)**
- `.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 93 tests, OK (skipped=1, expected failures=10)**. That is 82 passed, the same optional private-archive skip, and the same 10 expected failures as GA-0. `test_startup.py` was run 5 more times on its own: all OK.
- `.venv\Scripts\python.exe scripts\smoke_windows.py`: **5/5 passed** in `%TEMP%\lc smoke …\Launch Contrôl 空白 app`, with data in `…\données 空白 data`.
  1. Offline first run (unreachable index): fails, keeps `.venv`, writes no sentinel.
  2. Recovery run: installs from the lock and passes the health check. start.bat chose Python 3.11.1, because 3.12 is not installed here; it did not choose the newer 3.15.
  3. Offline second run: starts without installing.
  4. Pinned busy port: clear error, and the other listener is still up.
  5. Second instance: clear "already running" error.
- Browser check (built-in browser, temporary data folder): the token session was established after the health check, the Quit button stopped the server (process exit code 0), the stopped page was shown, and there were no console errors.
- `uvx ruff@0.14.10 format --line-length 120` applied to `app.py`, `scripts/` and `tests/test_startup.py`. Pyflakes found nothing in the new files. One pre-existing unused variable in `load_import` was left alone (out of scope).

**Not done or not verified**
- No clean Windows VM was used (no Python preinstalled, non-admin user). Double-clicking start.bat from Explorer was not exercised; the checklist calls it through `cmd /c`.
- `node --check` was not run, because Node is not installed.
- The startup token is still reusable and travels in the URL hash. That is F6, scheduled for GA-4.
- If Python is missing entirely, start.bat prints a message; this path was not exercised here.

**Next ticket:** GA-2 Migrations (needs owner approval for schema handling).


## Previous ticket: GA-0 Repository baseline (complete, committed as d907fed)

**Branch:** `ga-0-repo-baseline` (from `main` @ 5a86c69, the as-received baseline). GA-0 changes are not committed yet.

**Changes**
- Git repository initialised; `.gitattributes` added (LF text, CRLF `*.bat`); `.gitignore` extended.
- Dependency files:
  - `requirements-dev.txt` (adds httpx 0.29.0)
  - `requirements.lock` and `requirements-dev.lock`: hashed, universal, Python ≥3.11
  - Versions match the existing `.venv` exactly.
- `tests/fixtures/synthetic_phase1.py`: deterministic, generic Phase I-shaped archive (67 tasks / 9 gates / 19 months / 5 recurrences / 8 guides / 76 edges). Contains no private data.
- `tests/support.py`: shared harness (isolated temp data dir, authenticated client).
- `tests/test_import_synthetic.py` (24 tests): LC-07 preview, commit, mappings, duplicate handling, digest, isolation and 14 rejection cases, each asserting rollback.
- `tests/test_characterisation.py`:
  - green tests pin current correct behaviour (security, projects, tasks, milestones, backup, init)
  - 10 expected-failure tests encode known defects F1, F2, F4, F6, F7, F18 and decisions D-004, D-005
- Formatting only, no behaviour change: `app.py` and `tests/test_app.py` (ruff; AST identical) and `static/ui.js` (whitespace-only; content-identical check).
- README test instructions; `docs/DECISIONS.md` created; review addendum F18.

**Commands and results (2026-12-08, Windows 11, Python 3.15.2 project venv)**
- `.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock`: succeeded.
- `.venv\Scripts\python.exe -m unittest discover -s tests -v`: see the final run recorded at the end of this file.
- AST comparison before and after ruff: identical for `app.py` and `tests/test_app.py`.
- `ui.js` non-whitespace comparison: identical. `node --check` was not run because Node is not installed.
- Browser smoke test (built-in browser, temporary data dir, port 8799), all passed with no console errors:
  - token bootstrap
  - create project
  - create task and dependent task (shown blocked)
  - board view
  - backup
  - reload resumes the session
  - create milestone
- Found F18 during the smoke test.

**Known defects:** see docs/reviews/2026-12-08_GateA_technical_review.md (F1–F18). None were fixed in GA-0, by design.

**Not done in GA-0:** CI configuration (no remote repository yet), Playwright (GA-11), Windows clean-machine smoke test (GA-1).

**Next ticket:** GA-1 Startup reliability, then GA-2 migrations. See the review §6 for the full sequence.

## Gate A evidence matrix (as of GA-21, 2026-12-09)

Status: **met** = every listed criterion has passing automated evidence; **partial** = some criterion has no evidence or is only checked by hand. Test names are `file::Class.test` or `file::test`; all files are in `tests/`. Commands and runs are in the ticket sections above.

| Ticket | Criterion (spec 03) | Status | Evidence | Gap |
|---|---|---|---|---|
| LC-01 | Clean clone starts | met | `test_startup.py`: fresh install from the hashed lock writes the sentinel, stale sentinel reinstall, `--smoke` starts and stops, browser opened only after the health check, pinned port in use exits 4; `scripts/smoke_windows.py` (path with spaces and non-ASCII, offline second run, second instance) run in GA-1 and again on the split code in GA-21 (5/5); clean-account start from a `git archive` ZIP with no Python, then Python 3.12, online and offline (GA-14) | Owner run on a new local user account, not a separate machine or VM |
| LC-01 | Lint / typecheck / unit smoke | met (typecheck deferred, D-026) | `.github/workflows/ci.yml` (GA-12): repository-wide ruff format check, pyflakes rules and the full suite (331 tests at GA-20) with browser tests on a Windows runner | Type checker moved to Gate B by D-026 |
| LC-01 | Offline production build after install | partial | `scripts/smoke_windows.py` offline first and second runs (GA-1); offline start on the clean account (GA-14) | No packaged build exists yet (Gate D) |
| LC-02 | Migration of an empty DB | met | `test_migrations.py`: fresh database gets the latest version, upgrade backs up first, failing step and FK violation roll back, newer database refused | — |
| LC-02 | FK isolation | met | `test_characterisation.py`: cross-project links and edits rejected, detail scoped; `test_validation_errors.py`: task and gate in another project are 404 and unchanged; `test_partial_updates.py`: foreign predecessor refused | — |
| LC-02 | Backup and restore | met | `test_backup_restore.py` (27): verified backups, retention, restore roundtrip, damaged and newer backups refused, rollback copy, crash during restore; `test_e2e.py::RestoreAndQuit` through the UI | Backup location not configurable |
| LC-02 | Non-ASCII path | met | `test_e2e.py` data folder `data folder ü` for every browser test; `scripts/smoke_windows.py`; GA-9 and GA-10 browser smokes | — |
| LC-03 | Reject hostile origins and hosts | met | `test_characterisation.py::test_rejects_wrong_host_and_origin`, `test_mutations_require_csrf_and_origin`; `test_session.py::test_exchange_requires_origin` | — |
| LC-03 | Missing token | met | `test_session.py`: token works once, wrong token does not use it up, expiry, reads need CSRF, CSRF not obtainable from the cookie | — |
| LC-03 | Invalid project | met | `test_characterisation.py::test_unknown_project_is_404`; `test_projects.py`: unknown and archived projects 404 | — |
| LC-03 | No secrets in logs | met | `test_validation_errors.py::test_unexpected_exception_is_500_envelope_and_logged_without_secrets`, `test_requests_are_logged_without_bodies_queries_or_tokens`; `test_projects.py::test_export_has_no_session_secrets` | — |
| LC-04 | Two projects isolated | met | `test_import_synthetic.py::test_two_imports_with_identical_external_ids_stay_isolated`; `test_e2e.py::ProjectsAndImport` (blank projects, and an edit in an imported copy leaves the original unchanged) | — |
| LC-04 | Archive and export | met | `test_projects.py` (16); `test_e2e.py::ProjectsAndImport.test_archived_project_can_be_exported_and_unarchived` (downloaded file checked) | The JSON export is not importable; the project file is (LC-17, `test_portable.py`) |
| LC-04 | Keyboard navigation | met | `test_e2e.py::KeyboardAndAccessibility` (skip link, keyboard-only project and task forms, focus after navigation, dialogs, focus ring, 640 px) | No screen-reader test. Since LC-18a every page is checked: `test_accessibility.py` |
| LC-05 | Cycle and cross-project rejection | met | `test_partial_updates.py` cycle tests (PATCH, add, concurrent, long chain); `test_characterisation.py::test_cross_project_links_rejected`; `test_e2e.py::TasksFlow.test_dependency_cycle_is_refused_in_the_form` | — |
| LC-05 | Stale revision | met | `test_validation_errors.py::test_stale_revision_is_409`; `test_partial_updates.py::test_stale_revision_is_checked_before_business_rules`; `test_e2e.py::TasksFlow.test_stale_edit_is_refused_and_the_form_keeps_the_input` | — |
| LC-05 | Completion waiver | met | `test_completion.py` (24); `test_e2e.py::TasksFlow.test_completing_a_blocked_task_needs_a_waiver` | — |
| LC-05 | Board persistence | met | `test_e2e.py::TasksFlow.test_filters_and_board_persist_per_project` | Stored per browser, not in the database |
| LC-06 | Gate evidence | met | `test_gate_reviews.py` (17); `test_e2e.py::OverviewAndGates.test_gate_review_needs_evidence_and_keeps_history` | — |
| LC-06 | Month precision | met | `test_e2e.py::OverviewAndGates.test_overview_order_month_precision_pins_and_blocked` (this month not overdue, last month overdue); month-only values validated in `test_validation_errors.py` | Edge days (last day of a month, time zones) checked by hand in GA-11a only |
| LC-06 | Pinned priorities | met | same Overview test (pins first, lower first) | — |
| LC-06 | Blocked tasks | met | same Overview test (listed apart with reason); `test_completion.py` blocking rules | — |
| LC-07 | Actual private fixture imports 67/9/19/5/8 | met | Owner run of `test_app.py::Tests.test_import` with `LC_PHASE1_ZIP` (GA-13, 2026-12-09; rerun after GA-18, GA-19 and GA-20, all OK): counts, 76 dependencies, duplicate detection; `test_import_synthetic.py` and `test_e2e.py::ProjectsAndImport` with the synthetic equivalent | Private archive checked through the API test, not the browser file picker |
| LC-07 | Rollback of a malformed archive | met | `test_import_synthetic.py` rejection tests (malformed JSON, references, cycle, unsafe entries, sizes); `test_import_hardening.py`; `test_e2e.py::ProjectsAndImport.test_malformed_archive_is_refused_and_changes_nothing` | — |
| LC-07 | Duplicate import safe | met | `test_import_synthetic.py::test_identical_archive_reimport_selects_existing_project`; `test_import_hardening.py` canonical digest; `test_e2e.py` duplicate and copy | Merge by external ID not done (D-020) |

**Open before Gate A can be called complete:** nothing outstanding to run. The independent review's M1 to M4 and L1 to L3, L5, L6 are fixed (GA-16 to GA-20); L4 is scheduled for Gate B (D-032). The owner's marks on §6 of `docs/reviews/2026-12-09_GateA_acceptance_review.md` decide the remaining partial row (packaged offline build, Gate D) and the noted gaps.

## Final GA-0 test run
`.venv\Scripts\python.exe -m unittest discover -s tests`: **Ran 63 tests, OK (skipped=1, expected failures=10)**.
- 52 passed.
- 1 skipped: the optional private-archive import, because `LC_PHASE1_ZIP` is unset.
- 10 expected failures: all confirmed to fail on their intended assertion, with no crashes.
