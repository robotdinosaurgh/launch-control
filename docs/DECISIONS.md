# Decision log

Newest first. Each entry: date, decision, rationale, consequences. Supersede entries rather than editing them.

## 2026-12-13 — A first guide beside the user guide

**D-079 A guide for new users is a document of its own, `docs/GETTING_STARTED.md`** (owner asked for it, 2026-12-13; the wording is the builder's). It walks through a first project and says in a few lines what each page is for; the README links it, and `tests/test_licences.py` checks its links with the other public documents. `docs/USER_GUIDE.md` is unchanged and stays the reference for every rule. *Rejected:* rewriting the user guide in its place, which would lose detail that the README and SECURITY.md link to. No change to the program. *Consequence:* a page that is added or renamed is described in both documents.

## 2026-12-13 — The virtual machine's second snapshot

**D-078 Release tests start from a snapshot that already has the standard account** (owner, 2026-12-13). "clean-standard" is "clean" plus the standard local account, signed in once, and nothing else; `packaging/CHECKLIST.md` says how it is made and that "clean" is kept. The 0.1.1 test started from it. *Why:* the account was made by hand for every run. The record of a run names its snapshot.

## 2026-12-12 — 0.1.1, the first public release

**D-077 Work continues in the public repository, and 0.1.1 is its first release.** Owner-decided on 2026-12-12; the wording of the documents is the builder's. No change to the program, the schema, the API or the dependencies: only the version number.
- **The public repository is where work happens** (owner). The private one is a frozen record: it keeps the history before 0.1.1, the `v0.1.0` tag and the 0.1.0 release. *Rejected:* keeping both in step, which commits every change twice.
- **Nothing of the old history goes to the public repository.** In the owner's working folder it is a branch of its own and a second remote, and the old tag is not kept there, so that pushing all tags cannot publish it. docs/RELEASE.md says so under "Not part of a release".
- **0.1.1 rather than publishing the 0.1.0 package**: that package's `BUILD.txt` names a commit that is not public (D-076). The new package is built from the public repository by docs/RELEASE.md, whose steps are unchanged; its introduction now describes a public release.
- **The changelog entry says that only the version number changed**, and repeats the known limitation of D-075, which is still unexplained.
- **`frontend/package.json` keeps its own version**, 0.1.0: it names the UI's build package, which is not shipped, and changing it changes the lock.

## 2026-12-12 — Before a public repository: the history check

**D-076 The public repository starts from a fresh history; this one stays private.** Owner-decided on 2026-12-12 after a check of the whole history (docs/RELEASE.md, "Not part of a release"). No change to the program, the schema, the API or the package.
- **What the check found.** 76 commits and the `v0.1.0` tag, every version of every file, every message, the dangling local commits, the release notes and the logs of all 36 CI runs, read with `check_package.py`'s rules and the owner's private words. No token, key, data file or real path into a user's folder. The name of the owner's private project was in `CLAUDE.md`, `docs/spec/CLAUDE.md`, two spec files and this log, from the baseline commit on. The owner's GitHub account name is the author of every commit and is in every CI log.
- **A new repository with one first commit** (owner), under the owner's present account, whose name therefore becomes public. This repository is kept private as the record. *Rejected:* rewriting this history, which changes every commit hash anyway and leaves the CI logs and three temporary debug commits on GitHub to delete by hand.
- **All records stay, reworded** (owner). The spec, STATUS.md, this log, the reviews and `CLAUDE.md` go public; the project's name became "the owner's private project" or the like in seven lines. This once, entries of this log and the spec were edited in place: a superseding entry would leave the name in.
- **The hours estimate and weekly time budget left the build plan; the record counts of the private roadmap stay** (owner). The counts are the shape of the synthetic fixture and of its tests.
- **Consequence: the released 0.1.0 package names a commit that will not be public** (`BUILD.txt`, 8793082). A public release needs a new version built from the public repository, by docs/RELEASE.md.
- **The copyright holder is the owner, under the GitHub account name** (owner; supersedes the holder in D-073 and D-074). "Robot Dinosaur Digital LLC" does not exist yet, so it cannot hold the copyright. `LICENSE`, `NOTICE` and `README.md` name the account; if the company is formed, the copyright is assigned to it and the notice changes in a new version. The account name must come off the private-words list, or the package check refuses these three files.

## 2026-12-12 — LC-19c Release, after the CI failure

**D-075 0.1.0 is published with one CI failure unexplained, and failing browser tests now explain themselves.** Publishing and the notes' wording owner-decided on 2026-12-12; the rest are builder choices. No change to the program or the package.
- **What happened.** The first CI run on `main` since LC-08d, at the tag, failed 2 of 1123 tests. One was a test fault (the runner's temporary folder in its short Windows form), fixed. The other, archiving a resource, kept the previous notice once. Its cause was not found: it passed about 20 times here, under a slowed browser, added latency, UTC and CI's order, and 40 times in a row on CI alone; it failed once in two full CI runs.
- **Published anyway** (owner). Only the repository's collaborators see the release, nothing is lost if an archive does not happen, and waiting would only end when the failure recurs. The notes say so under Known limitations. A fix, if one is needed, is 0.1.1: a tag never moves (D-074).
- **A failing browser test prints the page's last 80 requests and answers and what it showed** (heading, notice, form, question), on stderr, with the origin, tokens and fragments left out. So a failure seen only on CI is no longer a guess. Whether a test failed is read in tearDown from unittest's result. *Rejected:* `_outcome.success`, which unittest sets again while tearDown runs (found by the tests); a Playwright trace for every test, which would need storing CI artifacts.
- **Hunting a failure on CI uses a throwaway branch**, deleted afterwards, and costs Actions minutes (Windows counts double in a private repository): the owner approves it each time.

## 2026-12-12 — LC-19c Release

**D-074 A private release, from a tag on `main`, of a package that records its commit, checked by a script before anything is pushed.** Publishing, test machine, copyright holder and tag place owner-decided on 2026-12-12; the rest are builder choices. No schema, API, UI or dependency change. The steps are `docs/RELEASE.md`.
- **0.1.0 is a private release** (owner). A draft GitHub Release in the private repository holds the ZIP and its `.sha256`. The owner publishes the draft; nothing becomes public. *Rejected for now:* making this repository public, and a new public repository with a fresh history. The spec, `CLAUDE.md` and this log name the owner's private project, and the baseline commit holds the private alpha as received. Going public needs a check of the whole history first, which no script does yet.
- **The clean machine is a VirtualBox virtual machine** from Microsoft's Windows evaluation image (owner). It is set up by the owner, outside the repository, so the repository gains no dependency. `packaging/CHECKLIST.md` has the steps. They use a standard account, no Guest Additions and no shared folder, a "clean" snapshot to start from, and the network turned off for the offline step. This completes D-071's "a clean virtual machine is still needed before a public release".
- **The copyright holder stays "Robot Dinosaur Digital LLC" for 0.1.0** (owner); to be revisited before anything is public.
- **`main` is fast-forwarded to the release commit, and `v0.1.0` is an annotated tag there** (owner). The 33 commits from LC-08e to LC-19c become `main` without a merge commit. The tag is made only after the build, the smoke and the virtual machine have passed on that commit. A tag never moves, so a failure means a new release commit, not a new tag on another commit.
- **The package says what it was built from.** `BUILD.txt` holds the version, the commit, and whether the working tree was clean. A changed tracked file or an untracked file that is not ignored counts as modified, because the build could take it in. A build from a modified tree still works for development, and says so. *Rejected:* refusing to build a modified tree, which every development build is.
- **`scripts/release.py` checks; it does not publish.** It needs the private words and has no `--without-private-words`: a release is never checked without them. It reports every failure, not only the first. It checks the dated CHANGELOG entry, a clean tree, the annotated tag on HEAD that `main` contains, the ZIP's `.sha256`, the ZIP's one folder and program, and `BUILD.txt` against the tag's commit. It runs `check_package.py`'s checks with the private words on the unpacked ZIP and on the working tree. Then it writes the release notes from the CHANGELOG entry and prints the `gh` command for a draft. Pushing and creating the release stay steps a person approves.
- **No separate source archive or SHA256SUMS file.** The source is the tag, identified by its commit hash. The one package has its `.sha256`. *Rejected:* a `git archive` ZIP, which would repeat the tag. GitHub adds its own archives of a tag to every release.
- **The CHANGELOG is dated in the release commit, not before.** Until then it says "not yet released", and a test accepts only a date or those words.

## 2026-12-12 — LC-19b Public docs and licence review

**D-073 MIT, with every bundled part's notice, and the build stops when one would be missing.** Licence, copyright holder, security channel and contributions owner-decided on 2026-12-12; the rest are builder choices. No schema, API, UI or dependency change. The review is `docs/reviews/2026-12-12_LC-19b_licence_review.md`.
- **Launch Control is under the MIT License** (owner), as the spec proposed. Every shipped dependency is permissive, and PyInstaller's bootloader has an exception for programs of any licence, so nothing restricts the choice. `LICENSE` and `NOTICE` are in the repository and in the package (`LICENSE.txt`, `NOTICE.txt`).
- **Copyright holder: Robot Dinosaur Digital LLC, for now** (owner). To be revisited once development is complete; the names are not cleared (spec §1). The NOTICE calls "Launch Control" a working name and grants no trademark right.
- **Security reports go through GitHub's private vulnerability reporting** (owner); no address is published. The owner turns it on in the repository's settings. **Issues only, no pull requests yet** (owner).
- **The runtime's C libraries ship with their upstream notices** (`packaging/licenses`, copied to `licenses\runtime`). python-build-standalone's `LICENSE.txt` does not hold them, as python.org's does. The texts are those of the versions in the build, downloaded once with the owner's approval and committed; the build downloads nothing. *Rejected:* fetching them at build time (the build would need the network beyond the package index), and writing them from memory (copyright lines would not match upstream).
- **The build checks what the program contains, not only the lock.** It reads PyInstaller's analysis, maps each file to its installed distribution through `RECORD`, and stops when the program contains a package that `requirements.lock` does not name; it also stops on a DLL that `RUNTIME_DLLS` does not list, and on an OpenSSL other than 3 (its notice is Apache-2.0). This found setuptools and packaging, build tools that PyInstaller had taken into the program without any import by it; the spec now excludes them.
- **`docs/DEPENDENCIES.md` is the inventory, checked by a test.** `tests/test_licences.py` fails when a Python or npm lock names a package or version that the list does not, when the list names something no lock or runtime has, or when a shipped licence is copyleft other than PyInstaller's bootloader. *Rejected for now:* a generated SBOM file (CycloneDX or SPDX), which would need a tool as a new dependency; the list and the package's `licenses\README.txt` carry the same facts.
- **The README is the public front page.** The page-by-page guide moved unchanged to `docs/USER_GUIDE.md`, the developer sections to `docs/DEVELOPMENT.md`. "If startup fails" stays in the README, where `bootstrap.py` points.

## 2026-12-12 — LC-19a Template

**D-072 A generic template, shipped as a short JSON file and used as a project file.** The split and the form were owner-decided on 2026-12-12; the rest are builder choices. No schema or dependency change; two routes added.
- **LC-19 is built in three parts** (owner-decided): (a) the template; (b) public docs and licence review: LICENSE, NOTICE, dependency inventory, CHANGELOG, SECURITY, CONTRIBUTING and a public README; (c) the release: clean virtual machine, source tag, checksums and publishing. The licence of Launch Control's own code is decided at (b) (owner).
- **A template becomes a project file and goes through the import's checks** (owner's choice of form). `templates/<name>.json` names a database version and holds records with readable keys in place of IDs, and only the columns it fills. When it is used, it is written into an empty database of that version, where the schema fills in every other column and today's times. Then it is packed as a project file in memory and read by `portable.read`, which runs the migrations, the rules of every column (D-066) and the check of the dependency graph. So a template of an older version still works after a migration, as an old project file does. *Rejected:* committing a built `.launchcontrol.zip`, which `check_package.py` refuses as a data file (D-070), cannot be read in a review, and would need rebuilding after each migration. Also rejected: a table of templates in the database (a schema change), and the Phase I format (spec 02), which holds only milestones, months, tasks and recurring tasks.
- **The project's details come from the form, the records from the template.** `POST /api/v1/templates/{t}/projects` takes the body of `POST /projects`, with the same checks. The template keeps only its own settings, here the release gate. **New project** has a **Start from** field, with a blank project chosen until another option is picked. The form lists each template with its description.
- **Every use is a separate project:** new IDs, today's times, revision 1. Only an audit event `project.created_from_template` is in its history. No backup is taken, as for a blank project, because nothing that is here changes.
- **Nothing in the template is the user's own work.** No record has a day, an estimate, a score or a budget. Tasks, two milestones and the launch and support lists are counted from the release (D-041, D-063), so they get days only when the user plans the release. Risks are open and unscored, the one decision is an open question, and every check is open. This does not change D-062, "the list starts empty": a blank project's lists still do. The template is chosen by the user, and its guide says that everything in it is a suggestion.
- **A template's records are records that the app's own forms would make.** The schema's defaults are not always the app's: a release check has no status in the schema, and is required unless told otherwise. The test passes each record through the create model of its page, and checks the release page's rules for its lists. A template this version cannot use (a reference to no record, an unknown column, a newer database) raises `TemplateError`, a fault of the program; the tests find it, not a user.
- **Generic only** (spec §9: the public package holds a generic sample project only). `templates/` is among the files `check_package.py` reads, and the package's spec bundles it beside `static` and `migrations`. `smoke_package.py` makes a project from it in the built package.

## 2026-12-11 — LC-18d Windows package

**D-071 The Windows package: PyInstaller, one folder, in a ZIP.** Tool, form and test machine owner-decided on 2026-12-11; the rest are builder choices. No schema or API change; one build-only dependency.
- **PyInstaller 6.22.3, one-folder mode** (owner-approved). It is the tool the spec names, and it bundles the Python the tests run on (3.12.16), which still gets security fixes. It is a build-only dependency in its own hashed lock, `requirements-build.lock` (with altgraph, packaging, pefile, pyinstaller-hooks-contrib, pywin32-ctypes and setuptools), installed into `.venv-build`, never with the app. Its bootloader in `LaunchControl.exe` is GPL-2.0 with an exception that allows programs of any licence. One folder rather than one file: nothing is unpacked to a temporary folder at each start, and it is flagged less by antivirus programs. No UPX, for the same reason. *Rejected:* Python's embeddable distribution, which has no new 3.12 binaries after 3.12.10, so it would ship an older 3.12 or a Python the tests have not run on.
- **A ZIP of one folder, no installer** (owner-decided). Extract and run; no administrator rights; uninstall is deleting the folder; data stays in `%LOCALAPPDATA%\LaunchControl` as with start.bat. The ZIP has a `.sha256` beside it, and its entries are in a fixed order with a fixed time. *Rejected for now:* an installer (Inno Setup), a second tool.
- **The program's own files are found from where it runs.** `state.program_folders` gives `_internal` (PyInstaller's folder) for the program's files, and the folder of `LaunchControl.exe` for the install. The log replaces both with `<app>`. The version is one constant, `launch_control.__version__`, used by the log, the health answer, the API description and the build.
- **After a failure the window waits for Enter**, as start.bat pauses, so the reason can be read; only when someone can press it (a real console: on Windows, `isatty()` is also true for NUL).
- **The package carries every licence it needs:** `licenses\` holds the licence files of each bundled Python package (the build stops if one has none), PyInstaller's, Python's, and a list of all of them and of the runtime DLLs. The UI packages' notices stay in `static/licenses.md`. A full licence review stays in LC-19.
- **`check_package.py` counts two more names as generic** (D-070): Windows' built-in `Administrator` account (also `ADMINI~1`), whose build paths are inside the DLLs of Python, OpenSSL and libffi, and `Barney`, the example in a docstring of Python's `ntpath`. The account's own name is still refused, and so is any other user folder.
- **Tested here; the clean test is the owner's** (owner-decided). `scripts/smoke_package.py` runs the built ZIP with no Python on its PATH, its own `LOCALAPPDATA` and a path with spaces and non-ASCII characters. `packaging/CHECKLIST.md` is for a new standard Windows account on this PC (no Windows Sandbox or Hyper-V on Windows 11 Home); a clean virtual machine is still needed before a public release.
- **The data folder's permissions stay as documented** (owner-decided, D-070).

## 2026-12-11 — LC-18c Security

**D-070 How offline, private data and dependencies are checked.** Plan owner-approved on 2026-12-11; no schema, API or dependency change.
- **Dependency check: once, as a tool, not in CI** (as D-033). `uvx pip-audit` against both hashed locks and `npm audit` against the UI lock found nothing. They send package names and versions to public advisory databases. *Rejected for now:* a step in CI, which would put a networked tool into every run; the owner can still add it.
- **Offline is checked by every browser test.** Their server runs with outgoing connections and name lookups refused and printed (`tests/offline_guard.py`), and each test fails on such a line, or on a request of a page outside the app's origin (also one the Content-Security-Policy blocked). The browser's own pages (`edge://`, such as its list of downloads after a file is saved) are not requests of the app. So every page and form the browser tests open is also an offline check, without a walk of its own. `tests/test_security.py` plants both kinds to show they are noticed. *Rejected:* routing every browser request through Python to abort it, which would slow every browser test; the policy already blocks loads, and the check notices them.
- **The code is checked too:** nothing in `launch_control` starts a program (spec: no shell execution), and only the launcher imports a network module or `webbrowser`. The compiled UI names no address to load: the addresses in it are XML namespaces and React's error texts, listed one by one.
- **`form-action 'self'` is added to the Content-Security-Policy.** It is the one directive that does not fall back to `default-src`. The UI sends no form anywhere; this only closes the way for injected markup.
- **No private data in a package: `scripts/check_package.py`.** It reads the files a package is made from, or a built package, and refuses data files, tokens in their published forms, paths into a user's folder, the account's own name, and the owner's private words. The words come from a file outside the repository, so the names they protect never enter Git (CLAUDE.md: never hardcode the owner's private project). It must be told `--without-private-words` to run without them, so a forgotten list is never a silent pass. The suite runs it without words on the working tree. LC-18d runs it with the list on the built package. *Rejected:* a list of email addresses, which a package of third-party code has by the hundred in its notices; the owner's own address goes in the list.
- **The data folder's permissions are measured and documented, not changed** (owner's choice of default). In `%LOCALAPPDATA%` only the account, administrators and the system can read it. A folder chosen with `LC_DATA` on another drive is usually readable by every account on the computer, and the README says so. *Not done:* setting permissions, which needs Windows security calls (ctypes) or a program (`icacls`), against "no shell execution".

## 2026-12-11 — Quit defect

**D-069 The server runs on asyncio's selector event loop.** Builder choice; no schema, API, UI or dependency change.
- **Cause.** A browser closes connections with answers it no longer wants, such as when another page is chosen. On Windows, asyncio's default loop (proactor) then fails with WinError 10054 while it closes its side, and does not count that connection as closed. uvicorn waits at the end until that count is zero (`Server.wait_closed`, Python 3.12.1 and later), which never happens. No connection was open and no request was running in the runs that hung.
- **The selector loop does not have this fault.** It is part of Python, and the default everywhere but on Windows. It is chosen with uvicorn's own `loop` setting. What it lacks on Windows, the app does not use: starting other programs from the loop, and more than about 500 connections at once.
- *Rejected:* a limit for stopping (`timeout_graceful_shutdown`). It hides the fault, and it cuts off what is still running: with 3 seconds, a backup that took 4 was answered with an error. Quit goes on waiting for a running request, and a test checks it.
- *Rejected:* correcting asyncio from our code. It would change private parts of Python that differ between versions.

## 2026-12-11 — LC-18b Performance

**D-068 What is measured, and what was changed for it.** Builder choices within spec §9 (Overview under 2 s after a start, ordinary lists under 500 ms, with 10 projects of 10,000 tasks and 50,000 reports); no schema, API or dependency change.
- **The measure is a script, `scripts/measure_performance.py`,** with the real launcher, HTTP and Edge, and synthetic data of the size in the spec. The spec gives no number for the other modules; they have a lot for one developer (2,000 issues, 10,000 observations). *Rejected:* times as tests, because they depend on the computer and fail for no reason.
- **The test counts work instead:** the steps SQLite takes for each list, in a project and in one twice the size. Four times the work fails. It finds every list that was slow for this reason before.
- **The daily backup is written beside the requests** (supersedes part of D-021: "on the first API request"). Reading goes on. A request that can change something waits until it is written, so the backup still has the data as it was before the first change of the day. Quit waits for it too, and the data folder stays locked until it is done. As before, a failure is logged and blocks nothing. *Rejected:* letting changes through as soon as the copy is taken and only its check and compression are left. That would save some seconds once a day, with a large project, and is harder to get right.
- **Backups are compressed at the lowest level.** Half the time for 250 MB, and the file is a tenth larger. Older backups are read as before.
- **A start removes a backup that was not finished** (`*.partial`, only with a name this app gives).
- **Each connection may use 64 MB of memory for the database** instead of 2 MB, as far as a request needs it, and gives it back at the end. This alone halved the time for the feedback lists.
- **No new index.** Grouping once, and going through a list once for its total and its page, was enough for every list except the search in feedback. *Not done:* a search index (FTS5) for that. It would be a schema change and a second copy of the texts, which "Remove text" would have to clear too (D-057).
- **The Time page no longer waits for the list of open tasks** before it shows the timer.

## 2026-12-11 — LC-18a Accessibility

**D-067 What the UI is measured against, and how.** Builder choices within spec §3 and §9; no schema, API or dependency change.
- **LC-18 is built in four parts:** (a) accessibility; (b) performance; (c) security; (d) the Windows package. The package comes last because it contains the result of the others, and because its tool is a new dependency that needs the owner.
- **The measure is WCAG 2.2 AA,** as far as it can be measured: contrast, names, headings, size of targets, reflow at 200% and 400% zoom, and the keyboard. This is not a claim of conformance: nobody has tried the app with a screen reader yet.
- **The checks are our own** (`tests/accessibility_audit.js`), and a test plants problems to show that they are found. *Rejected for now:* axe-core, which knows more rules but is a new development dependency; the owner can still add it.
- **They run over a project with rows in every table,** on every page and the forms it opens, so a new page is checked without a new test. *Consequence:* the test suite takes about a minute longer.
- **A message stays in view until it is dismissed, replaced, or another page or project is chosen.** *Rejected:* hiding it after some seconds, because slow readers would miss it (WCAG 2.2.1), and repeating it beside each button.
- **The browser title names the page, not the project.** Browsers keep titles in their history and can copy it to other devices.
- **A narrow window opens the Calendar as an agenda.** Month and week stay one click away. *Rejected:* smaller text in the month.

## 2026-12-10 — LC-17 Project file, backups page

**D-066 The project file, and the page Backups and transfer.** Carries out "Portable format v2" of spec 02. Builder choices; no schema or dependency change.
- **An import only adds a project.** It never merges with one that is here or replaces one. The same project can be imported again as a separate copy with its own name, when the user asks for that. *Rejected:* merging, because nobody could tell which of two changed records is right, and replacing, which a backup does for everything and with a way back.
- **IDs stay as they are unless one is in use here.** Then all of them are new, also those inside JSON columns and in the audit history, and the links stay together. So the first import on another computer is the same project, and a copy never points at the original.
- **One project in each file.** The format allows several; this version refuses them. The whole workspace moves as a backup, which already exists. *Rejected:* a second way to move everything.
- **The old JSON export stays, as readable JSON.** It cannot be imported. *Rejected:* removing it, because it can be read without the app.
- **Every value is checked before it is stored** (`services/portable_rules.py`, a rule for each column of each table; a test fails when a migration adds one without). A file can come from anybody, and what passes must not break a page or become a link, a path or a reference that the app would not have made. The rules are those of what is stored, not of the forms, so that a project with old records can still be imported.
- **An export reads its own file back as an import would,** and fails if that would be refused, with the name of the record. *Rejected:* finding out on the other computer. *Consequence:* an export takes about twice as long.
- **An older file goes through the migrations,** in a database in memory that starts at the version of the file. So the same steps update a file and a database. A newer file is refused.
- **The import carries out exactly the preview or nothing** (409 if the file or the projects here changed), in one transaction, with a backup just before it. Attached files are stored before the rows count: if it stops between them, unused files can stay behind, but no record is without its file.
- **A file comes in parts of 6 MB, as JSON like every request.** The limit for a request stays 12 MB, and the checks on requests (D-015) have no exception. One file at a time is kept in `import-staging`, until it is imported, given up, or the app starts again. *Rejected:* a form upload, which a page of another site can send without being asked first.
- **Limits are those of the spec:** 100 MB packed, 500 MB unpacked, and 200 MB for the records. Nothing is unpacked to disk by a name in the file, and no more is read than its list says.
- **Archived records, removed attachments' records and the audit history are in the file,** because the export is the user's whole data. The export says so before it starts, with the fact that nothing is encrypted.
- **Folder names of this computer are taken out of the location of an asset** (spec 02: no absolute local paths). Its last part stays. Texts are never searched or changed: a path that the user wrote into a note stays. *Consequence:* after a round trip the location of an asset must be entered again.
- **A running timer runs on after an import,** from the same start, and the preview says so. The app never ends a timer by itself (D-064).
- **Restoring is on the new page and no longer in the sidebar,** with every backup in a table instead of the newest 20 in a list. **Create backup** stays in the sidebar, where it is one click. The page also shows where the data and the backups are.
- **A backup from another computer is still put into the backups folder by hand** (D-021). The page says how. *Not offered:* uploading, renaming or deleting backups, another place for them, and CSV, Markdown or calendar files.

## 2026-12-10 — LC-16b Import from GitHub

**D-065 A file from GitHub, not a connection.** The owner chose this from three ways: a file, a read-only connection with a token, or leaving GitHub out. Builder choices below; no schema or dependency change.
- **The app does not connect to GitHub and takes no token.** The user saves GitHub's own answers with `gh`, and the page shows the two commands. *Consequence:* tokens cannot get into exports or logs from the app, and it cannot push anything (spec §4). Nothing is up to date by itself. *Rejected:* a script that fetches the file, which would be the same connection in another place.
- **One format: the REST API's issues and milestones,** as one list, several lists after one another, or lists in a list, because `gh` saves page by page. Both commands can write to one file. *Rejected:* the formats of `gh issue list --json` and of CSV tools, which have other names for the same things.
- **The mapping is explicit (spec §4).** The user says for each label, and for the rest, whether an issue becomes an issue, a task or nothing; whether milestones are imported; and whether closed items are. Nothing is guessed from the name of a label. An issue whose labels say different things is left out with that reason. The choices of the last import of a repository are filled in the next time.
- **What GitHub says is not more than it knows.** A closed defect becomes "fixed, not verified"; one closed as not planned or as a duplicate becomes "will not be fixed", with the fact that GitHub closed it as its reason. Both stay unresolved until somebody here looks at them. A severity is never set. A milestone closed on GitHub stays pending, because only a review passes a gate. A closed task is done with that fact as its note, and does not count as completed in the week of the import.
- **Three states are compared:** here, on GitHub now, and on GitHub at the last import. So a change only there, a change only here, and a conflict are told apart. A change only here is kept without a question. Only marks (hashes) of GitHub's last state are stored, in the table `imports`, not a second copy of the texts.
- **Nothing here is replaced without a tick for that field.** Ticked in advance is only what changed on GitHub alone, and never a target day (no deadline changes silently). What is not ticked is settled until GitHub changes it again. Changes go through the same rules as an edit by hand, so a task with open subtasks cannot become done; then nothing at all is imported.
- **A status is a difference only if GitHub can tell it apart.** In progress and blocked are both open there; verified and fixed are both closed.
- **An item keeps its record.** Its number and its repository identify it, so other labels or rules never make a second one, and one that was archived here is not brought back. An item that is missing in the file is not touched. A file older than the last import is not taken for a change.
- **As for the CSV import (D-060):** the import carries out exactly the preview or nothing (409 if anything would be different now), in one transaction, with a backup just before it.
- **Only needed fields are kept.** Accounts, comments and reactions are never read. GitHub tokens that somebody pasted into a title, a text or a label are replaced and reported. This finds GitHub's own forms of tokens, not other secrets.

## 2026-12-10 — LC-16a Time tracking

**D-064 Sessions, the timer and overlaps.** Builder choices within spec §4 and §5; no schema or dependency change, the table existed.
- **LC-16 is built in two parts:** (a) time tracking; (b) the GitHub read adapter. Part (b) would be the app's first connection to the internet, so it waits for the owner, as the AI provider did (D-059).
- **The running timer is a row in the database with a start and no end.** The page only shows how long ago the start is, so a reload, a closed browser or a restart cannot stop or change it. *Rejected:* counting in the browser, which loses time when the page closes.
- **The timer works in whole minutes,** as the stored durations do. Less than a minute is not recorded, and the timer runs on.
- **The app never ends, pauses or corrects a timer by itself,** and does not look for idle time (spec: no surveillance). After 12 hours the page asks whether it was forgotten. After 24 hours **Stop** is refused, and the user enters when the work ended. *Rejected:* stopping it after a limit, because the recorded end would be made up.
- **One timer for each project.** *Rejected:* one for the whole app, or a warning about a timer in another project: no project shows data of another. *Consequence:* timers of two projects can run at the same time without a warning.
- **A session has a start and an end, or only a day and the time worked.** A day is stored as a day, never with made-up hours (spec §5). It cannot be compared with other sessions, so it never causes a warning.
- **The time worked can be less than the time from start to end,** for breaks, and never more. Without it, all the time counts.
- **An overlap is a warning, not an error.** Saving is refused once, with the sessions it shares time with, and goes through when the user confirms. Only a changed time asks again. Stopping the timer never asks; it says afterwards. Overlaps are worked out when read, marked in the list, and counted beside the totals, where shared time counts in each session. *Rejected:* taking shared time out of the totals, because the app cannot know which session it belongs to.
- **An end that is not after the start is refused, with a hint about midnight.** *Rejected:* reading it as the next day, which would turn a typing error into a session of 23 hours.
- **A session belongs to the day it started on, with all its time.** On the Time page, days are those of the browser's time zone; in a weekly review those of this computer, as its other figures (D-051).
- **A weekly review shows the recorded time and never fills in the hours.** They are the user's own statement and can include work that was not recorded. A review finished before this ticket has no such figure, and shows none instead of zero.
- **The actual time of a task is the sum of its sessions,** shown beside its estimate on the Time page and never stored. An archived task keeps its sessions.
- **The audit log keeps corrections of times and tasks, and archived sessions,** but not the notes.

## 2026-12-10 — LC-15c Launch day and support

**D-063 The launch-day checklist and the support reviews.** Carries out part (c) of D-060 with the columns of D-061. Builder choices within spec §4 and §5; no schema or dependency change.
- **The launch list ends with the release day, and support starts the day after:** 0 days or less, and 1 or more. Every entry must say its days, and stays in its list. *Rejected:* any number in either list, because the same work could then be in both.
- **The day of an entry is worked out when read, never stored.** It is counted from the actual release day, or from the planned one until a release is recorded. With only a preferred month it is a tentative span, as for tasks (D-041).
- **Only an open entry has a day.** One that is done or left out is a record, which a later correction of the release must not seem to move. It keeps its days from the release. *Consequence:* it leaves the calendar. A finished task stays there, because its date is stored.
- **A changed release day moves them in the same preview as tasks and milestones,** because the day of a review is a deadline too. The preview names them, a new or changed entry makes it out of date (409), and the audit log keeps the days before and after.
- **What "done" needs differs.** A support review needs what it found, because without that it says nothing. A launch step needs nothing and has a **Done** button, because on the day there is no time for a form; a note is possible. Both can be left out with a reason, like a waived check.
- **Neither list holds up the release gate,** and no entry in them can be required. The gate is decided before the release. What must be true for it belongs in the checks of the gate.
- **Finishing the launch list does not record the release,** and recording the release closes nothing. The user does both.
- **Both lists start empty,** as the checks of the gate do (D-062).
- *Consequence:* LC-15 is complete. `GET /release-checks` without `kind` still answers with the checks of the gate only.

## 2026-12-10 — LC-15b Release page

**D-062 The planned day, the recorded release and the release checklist.** Carries out D-042 and part (b) of D-060. Builder choices within spec §4 and §5, except where marked; no dependency change.
- **Stored release days become planned days, by a migration** (owner-approved): `0007_planned_release_days.sql`, database version 7, without new columns. Replaces the point of D-061 that no migration moves them. The app never said that such a day was a release (D-041), so nothing is claimed or lost by it. For a day that has passed, the app then asks whether the game was released. *Rejected:* a mark in each project's settings that tells confirmed days from old ones, which every reader of the release day would have to check for good.
- **An actual release day is always one that the user recorded.** It cannot be in the future. Recording it is the same preview and confirmation as changing the planned day, because dates are counted from the actual day once it is known, and from the planned one until then.
- **After the release the planned day stays as it was,** so plan and result can be compared. A release recorded by mistake can be taken back. The audit log keeps every change of either day, with the dates it moved.
- **A release can be recorded whatever the state of the gate.** It is a fact, and refusing it would only make the record wrong.
- **A check of the checklist is open, done with evidence, or waived with a reason.** The text of one state must be cleared to choose another, so old evidence never stands for a new check; the audit log keeps it, and every change of whether a check is required.
- **The release gate does not pass while a required check is open.** Its own waiver is the override, kept in the review history as it was. *Rejected:* one more reason field in the review, as for assets and issues (D-047, D-055): those records have no waiver of their own, and a check has.
- **The page shows what blocks the release, and no score or "ready"** (spec §3). With nothing to list, it says that this proves nothing. It also counts the issues without a severity, which nothing checks.
- **The list starts empty.** *Rejected:* suggested checks, because which ones matter depends on the game.
- **The release day and the choice of the gate are on the Roadmap as well,** because they were there and the Release page can be hidden. Hiding it does not turn the check off.
- *Consequence:* a project that has a release gate can always pass it as before until it has a required check. A database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-10 — Schema for the Release page

**D-061 A planned release day and three lists of release checks.** Owner-approved schema change on 2026-12-10: migration `0006_release_plan.sql`, database version 6. One migration covers LC-15b and LC-15c.
- **`projects.planned_release_date`:** the planned day, apart from `actual_release_date`, as D-042 decided.
- **`release_checks.kind`:** the list an entry belongs to: `gate`, `launch` (the launch day) or `support` (after the release). *Rejected:* support reviews as tasks or milestones counted from the release, because the launch-day checklist would still have no place of its own.
- **`release_checks.relative_days`:** the day of an entry counted from the release, as for tasks and milestones (D-041, D-042).
- **No stored day is moved by the migration.** `actual_release_date` still holds a planned or a past day, and the app reads only that until LC-15b. That ticket carries out D-042: future days become planned days, and the user confirms past ones. *Rejected:* moving them in the migration, because it cannot ask the user.
- *Consequence:* nothing reads the new columns yet. A database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-10 — LC-15a Analytics

**D-060 Observations, rates and the CSV import.** Builder choices within spec §4; no schema or dependency change, the table existed.
- **LC-15 is built in three parts:** (a) analytics; (b) the Release page with the gate checklist, its evidence, and what blocks the release; (c) the launch-day checklist, the actual launch and support reviews. Analytics comes first because it depends on nothing in the other two, and they need the owner's choice about the planned release day (D-042).
- **An observation is what one source showed for one metric on one day.** There is one for each metric, source, unit and day; a second is refused. Sources are never added up, because the same people can be in several. Names that differ only in capitals or spaces get the spelling already in use.
- **A blank value is an observation too: looked up, not known.** It is never zero: the chart has a gap with a mark there, and every count says how many are not known. A day without an observation is not a gap; the line joins the days around it.
- **A rate is a part of a whole.** It needs a denominator, the name of what is counted, and a value from 0 to the denominator. A denominator of 0 is kept as what was seen, but gives no rate. A rate is worked out when read, never stored, and always shown with its denominator. *Rejected:* values above the denominator, such as 3,000 minutes of 20 players. They would show as 15,000%, and the rule also finds two columns that were mixed up. An average is entered as a value of its own.
- **What the denominator counts is kept in the unit,** as "wishlists out of visits". The table has no column for it, and the unit of a rate is both. *Rejected:* a new column, which needs a schema change and adds nothing that the unit does not say.
- **Numbers are sent as text and refused unless they are plain:** 1,234 or 12% could be read in two ways. At most 15 digits, 6 of them decimals, which the table gives back exactly. They are not money: amounts belong to the budget, in whole minor units.
- **Every row of a CSV file is accounted for:** new, already there with the same numbers, or rejected with its reason. Rejected rows stop the import unless the user confirms that they are left out, with their number on the button. *Rejected:* refusing the whole file for one bad row, because files from a store often cannot be corrected at the source.
- **An import never replaces anything.** A row with other numbers than those recorded is rejected, also when the recorded value is not known. Two rows that contradict each other are both rejected, because the app cannot know which is right.
- **Only what was previewed is imported,** in one transaction, with a backup before it. The digest covers the file, the choices and the outcome of every row; if any of them changed, the answer is 409.
- **Columns are chosen by the user, or found by their exact names.** Fields that are not in the file can be the same for every row, so a file with one column for each metric is imported once for each. Days must be year-month-day: 03.04. and 04/03 are not guessed.
- **The chart is drawn by the app itself** (about 150 lines), without Recharts, which spec §2 names. It is one line for one series, and a library would add a dependency for it. It always has zero on its axis and draws at most the latest 1,000 observations, and says so. If later charts need more, a library is the owner's decision.
- *Consequence:* the audit log keeps every change of a number, day or name, and for an import its counts and series, but not its rows. Each import adds a backup, and backups made before an import are never deleted by the app.

## 2026-12-10 — LC-14b left out

**D-059 No direct connection to an AI provider for now.** Decided by the owner on 2026-12-10. Settles part (b) of D-058.
- **Copy and paste already covers the need** (D-058): any AI can be asked, with the same preview and the same checks of its answer.
- **The build plan allows it:** optional integrations can be deferred without blocking the core.
- *Consequence:* LC-14 is complete with LC-14a, and LC-15 is next. The app still makes no connection to other computers and keeps no key. If the connection is wanted later, it needs a new decision on the provider (a service on the internet, or a program on this computer) and on where a key is kept (the Windows credential store, or asked in each session), and it can use the preview and checks of LC-14a.

## 2026-12-10 — LC-14a Suggestions by an AI, by copy and paste

**D-058 An AI is asked by hand, and its answer is checked and stays a suggestion.** Builder choices within spec §4, §6 and §7; no schema or dependency change, the table existed.
- **LC-14 is built in two parts:** (a) this one, which needs no network: the text to ask with, the check of the answer, and suggestions beside the review; (b) an optional connection to a provider, which needs the owner's choice of provider and of where its key is kept. Part (a) is also the "manual copy/paste alternative" of spec §4, and part (b) can use its preview and checks.
- **The user sees all that the AI gets.** It is the report's text without personal details, with the rules of D-056, and the app's question. Source, author, address, build and project name are not in it. Characters that cannot be seen are written as numbers, because a text can hide instructions in them.
- **The report is one JSON string in the question,** so no text can end it and continue as instructions. *Rejected:* marks around the text, which a hostile text could contain.
- **One report is asked about at a time,** so the text of one cannot change what is said about another. *Rejected:* asking about many at once, although it is quicker.
- **An answer is refused as a whole** unless it has exactly the asked form and every excerpt is in the text that was given, character by character. Only a block of code around it is taken off. *Rejected:* repairing answers, because it is not clear what the AI meant.
- **The answer belongs to the text the user saw** (`digest`). If the words to remove or the app's question changed since, it is refused.
- **An answer changes nothing else:** no review, rating, theme, task, count or filter. A suggested **critical** is not a rating either. The user takes it over by saving their review, which starts filled in only where they had not judged yet. The suggestion stays as it was, marked as used or rejected.
- **`category` in spec §6 is a list here,** as in the review (D-057). Themes are not suggested, because they are not in the answer of spec §6.
- **The wording has a version,** stored with each answer. A test fails when the wording changes without a new version.
- **Remove text also deletes the suggestions** for that report, because they quote it. This extends D-057.
- *Consequence:* the words to remove are neither stored nor logged (D-056), and neither is the text that was given to the AI. The audit log keeps the AI, the model and the wording's version, but no text. The app cannot know what the AI's provider does with the text; the form says so.

## 2026-12-10 — LC-13c Feedback

**D-057 Feedback, its review by hand, and themes.** Carries out part (c) of D-055. Builder choices within spec §4 and §6; no schema or dependency change, the tables existed.
- **The original text is stored exactly as entered and no route changes it.** The form for a review shows it read-only. A wrong paste is archived and entered again.
- **A review is one manual analysis per report** (`analyses`, provider and namespace `manual`, the report's id as external id, so the database allows only one). LC-14 can put other analyses beside it. *Rejected:* columns on `feedback`, which need a schema change and mix what was written with what was made of it.
- **One ID in one source is one report, and is refused a second time.** Sources that differ only in capitals get the spelling already in use.
- **The same text asks the user** (409 `same_text`), because two people can write the same. Capitals, spaces and line breaks do not count. Two different IDs in one source are two reports and are not asked about. So every entry is a separate report, by its ID or by the user's decision, and can be counted. *Rejected:* dropping it silently, and a "duplicate of" link as for issues, which spec §6 does not ask for.
- **Sentiment and severity are separate,** and blank is not judged, never harmless. Critical feedback without a linked issue is flagged until it has one or the user decides that no action is needed, because the release gate only checks issues.
- **Statuses are about the proposed action:** not reviewed, proposed, approved, no action, verified. Proposed, approved and verified need an action; verified needs a note on how it was checked.
- **A task is made only when the user asks, and only for an approved action.** It is linked to the report, and the description is the action, not the report's text.
- **A theme never shows a count alone:** it has the number of all reports, the time range with the reports that have no day, the sources and every sentiment, so praise and criticism stay visible next to each other.
- **Remove text deletes for good** (spec §6): the text, author, address, ID and hash. The report stays counted with its review. It exists here, unlike for creators and playtests, because the text cannot be cleared by editing.
- **Every connection now overwrites deleted content in the database file** (`PRAGMA secure_delete=ON` in `repository.db()`). A test found the removed text still in the file: earlier edits had left copies in free space. It applies to all records.
- **Archiving gives the source ID back,** so the report can be entered again; the audit log keeps it.
- *Consequence:* the audit log keeps every change of status, categories, sentiment and severity, but no text. Earlier backups and exports keep a removed text. Confidence, listed in spec §6, is left for analyses by AI (LC-14).

## 2026-12-10 — LC-13b Playtests

**D-056 Sessions, sample size and the redacted report.** Carries out part (b) of D-055. Builder choices within spec §4; no schema or dependency change, the table existed.
- **One entry is one session with one tester.** Without a day it is planned: it needs what it is meant to find out, has no results, and is not counted. This lets the question be written before the answers.
- **Observed and reported are separate in the form, the list, the figures and the report.** Minutes played and playing again count as observed, the rating as reported. The spec does not define "replay"; here it means that the tester played again without being asked, which is something seen, not an opinion.
- **Every figure says how many sessions it is based on,** and what nobody noted is never a no or a zero. Ratings are shown as counts, without an average. *Rejected:* an average, because it looks exact with three testers.
- **A tester code needs a letter and a digit and has no spaces.** That keeps out most names and addresses, and lets the report find the code inside a text. T-07 and t-07 are one tester. It is needed once the session took place, because the sample size counts different testers.
- **The consent note is optional and its absence is flagged.** A session without one is not in the report, which says how many were left out. The app does not read what the note says.
- **The report is redacted by rules the user can see, not by guessing.** It leaves out codes, consent notes and exact days, removes details with a fixed form (addresses, @names, phone numbers with +, user folders), and removes the words the user lists. Words that were not found are named, because they may be spelled differently. The app cannot recognize names and says so next to the report. *Rejected:* an automatic search for names, which would miss some and seem safe.
- **What is saved is exactly the text that was shown,** and it disappears when the words, the build or the sessions change. It is plain text, so no note can become a heading, a link or code in another program.
- **The words to remove are neither stored nor logged,** because they are mostly names of testers.
- *Consequence:* the audit log keeps that a consent note was added, changed or removed, without its text, and the day, build and tester code of an archived session. Personal data in notes cannot be deleted for good yet: earlier backups keep it, as for creators (D-054).

## 2026-12-10 — LC-13a Issues and the critical gate

**D-055 Issues, duplicates and the release gate.** Builder choices within spec §4 and §5; no schema or dependency change, the table existed.
- **LC-13 is built in three parts,** as LC-10 to LC-12 were: (a) issues and the gate's check of critical ones; (b) playtests; (c) the manual feedback workflow. Issues come first because playtests and feedback lead to them.
- **The release gate refuses unresolved critical issues unless a reason is given.** This is the rule the owner chose for assets (D-047), applied to issues: the reason has its own field, names each accepted issue with its revision, and is kept in the review history with the issues as they were. A passed gate stays passed when a critical issue is found later; the Overview and Roadmap show it. *Rejected:* one reason for assets and issues together, because it would not show which was meant.
- **Only a verified fix, or no defect, resolves an issue.** A fix nobody checked does not, and neither does **will not fix**: the defect is still in the game. *Rejected:* treating "will not fix" as closed for the gate, which would let a critical issue pass it without a reason in the review.
- **Closing needs a verification text:** how the fix was checked, or why there is none. An issue that is opened again must have it cleared, so an old check never stands for a new fix. The audit log keeps it.
- **A new issue is unrated, and that is never read as harmless.** The gate does not check unrated issues; the Issues page and the Roadmap say how many there are.
- **A duplicate stays, linked to its original, and only the original counts.** An original is never a duplicate itself, so there are no chains or loops. It cannot be archived while it has duplicates.
- **A duplicate cannot be more severe than its original when it is linked or rated,** so linking never takes a critical issue out of the gate's sight. Lowering the original later is the user's own, audited decision.
- **A report can be linked to an original that is already resolved,** for example one about an old build. The form shows the status of each original.
- **Archive is for entries made by mistake.** It takes a critical issue out of the gate's check; the question says so, and the audit log keeps its severity and status.
- *Consequence:* the audit log keeps every change of severity, status, verification and original, before and after. Evidence files can hold personal data from a player's computer; nothing is redacted.

## 2026-12-10 — LC-12c Creators and outreach

**D-054 Creators, the AI policy and the opt-out.** Carries out part (c) of D-052. Builder choices within spec §4; no schema or dependency change, the tables existed.
- **The AI policy is what a creator says about games made with AI** (the spec does not define it): unknown, accepts, has conditions, or refuses. It starts as unknown and is flagged until it is looked up. Any other answer needs its source and the day it was read. Unknown may have them too: looked up, nothing found.
- **The app does not judge a policy against the project.** It does not know whether a game counts as made with AI, so a creator who refuses such games is still suggested, with the policy beside the name.
- **Nothing is sent, and nothing addresses several creators at once.** A contact belongs to exactly one creator and is a record of what the user did. Without a day it is a draft, which is not a contact. The day cannot be in the future.
- **Suggested outreach is worked out when read:** due follow-ups first, the oldest on top, then creators not contacted yet. Only the latest contact counts, so a newer one replaces the follow-up of the one before.
- **An opt-out is final for the app.** The creator is never suggested, no new contact is accepted (409) and a draft cannot become one. What happened before can still be corrected. The check and the write are one transaction.
- **A creator who opted out cannot be archived.** Without the entry, the same person could be added and written to again. *Rejected:* archiving and matching new creators by contact, because several creators can share one agency address.
- **Taking back an opt-out is possible and asks first.** The audit log keeps each opt-out, its removal and each change of policy; it holds no contact address or message.
- *Consequence:* an opt-out counts for one project, because projects never read each other's records. Personal data of a creator cannot be deleted for good yet; spec 02 names a privacy deletion, which needs its own ticket.

## 2026-12-10 — LC-12b Campaigns and posts on the calendar and the Overview

**D-053 Marketing dates.** Carries out part (b) of D-052. Builder choices within spec §3 and §4; no schema or dependency change.
- **A post is on the calendar once.** Until it is published it is on its planned day or time; after that, on the day it was published, which is a record and cannot be dragged. *Rejected:* showing both, as for milestones, because most posts are published on the day they were planned for. The plan stays in the post.
- **A campaign with only a first or only a last day is on that day,** named "Campaign starts" or "Campaign ends". The app does not draw an end nobody entered.
- **In the agenda a campaign is one entry with its days in words,** on the first of them in the period. The agenda repeats an entry on each of its days, and a campaign of weeks buried everything else. Events of several days are repeated as before.
- **Dragging follows D-039:** it asks first, and a timed post keeps its clock time in its own time zone. A campaign moves with both of its days and without its posts; the question says so.
- **Opening an entry on the calendar opens the form of the Marketing page,** so a post can be marked as published there.
- **The calendar shows campaigns and posts also when the Marketing page is hidden,** as it does for tasks and milestones: hidden pages only leave the menu (GB-4). The Overview leaves its marketing parts out, as it does for the other hidden pages.
- **The Overview** has a notice for overdue posts and, when there are any, the first five planned or active campaigns and the next five planned posts, each with the total. Posts without a plan are only on the Marketing page.
- **The calendar feed has its own module** (`services/calendar.py`, moved out of `services/events.py`), because it now reads marketing records, which use the time rules of events.

## 2026-12-10 — LC-12a Marketing: campaigns, content and posts

**D-052 Campaigns, content and posts.** Builder choices within spec §4, except where marked; no dependency change.
- **LC-12 is built in three parts (owner-decided on 2026-12-10):** (a) campaigns, content and posts; (b) both on the calendar and the Overview; (c) creators and outreach.
- **A post is planned for a whole day, or for a time in a named time zone** (owner-approved schema change): migration `0005_post_timezone.sql` adds one optional column; existing rows do not change. The rules for times are those of events (D-039). *Rejected:* times without their zone, and days only.
- **The app never posts, sends or looks up anything.** A post is a record of what the user plans and does. An address is shown as a link and never opened by the app.
- **One piece of content has any number of posts,** also several on one platform. The platform is free text, with suggestions.
- **Whether a post is planned, overdue or published is worked out when read and never stored.** A planned day has passed when the next one starts; a planned time, when it is over. Nothing becomes published by itself: the user enters the day, which cannot be in the future.
- **Canceled content is not overdue,** and what was published of it stays published.
- **The publication is a day, not a time.**
- **Results are five counts (views, likes, comments, shares, clicks), a note and the day they were read.** They need a publication day. A blank count is not known, which is not zero. Only the latest counts are kept; observations over time belong to Analytics (LC-15).
- **Linked assets show their rights,** and those without cleared rights stand out. Nothing is refused: only the release gate checks rights (D-047).
- **A campaign with content cannot be archived,** so no content silently loses its campaign. Archiving content takes its posts out of the lists; their rows do not change.
- *Consequence:* a database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-10 — LC-11c Weekly review

**D-051 Weekly reviews and their fixed figures.** Builder choices within spec §4, except where marked; no dependency change.
- **Hours are typed in and stored as whole minutes** (owner-approved schema change): migration `0004_review_minutes.sql` adds one optional column; existing rows do not change. *Rejected:* leaving hours out until time tracking (LC-16).
- **Finishing a review stores its figures once, and nothing changes them after that.** The texts, hours and priorities stay correctable, and the audit log keeps each change, before and after (owner-decided). *Rejected:* fixing the texts too, which makes a typing error permanent.
- **Until then it is a draft,** and its figures are worked out when read. Finishing cannot be undone. A week can be finished before it is over; the question then says that later work in it will not be counted.
- **The figures are copies, not links:** names and amounts as they were, with the currency, so renaming, archiving or deleting a record does not reach them.
- **Two groups of figures, named as such:** what happened in the week (tasks completed, milestone reviews, decisions, spending, what the review before had planned), and how the project stood when the review was finished (task counts, budget, risks, assets). The second group is not the state at the end of an older week, because the app keeps no such history.
- **A week is Monday to Sunday, by this computer's clock.** Completed tasks come from the audit log, in the week they were last completed; one that is no longer done does not count. Tasks imported as done have no completion day and are in no week.
- **A project has one review per week, and an archived one keeps its week** (the table allows no second one). It can be brought back, unlike other archived records.
- **Priorities are text,** at most three. They do not pin or change tasks.
- The Overview shows the latest finished review's priorities, and says when last week has no finished review. It is a plain line, not a warning.
- *Consequence:* a database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-10 — LC-11b Decisions

**D-050 Decisions and what supersedes them.** Builder choices within spec §4; no schema or dependency change, the table existed.
- **A superseded decision is fixed.** It cannot be edited, archived or superseded again, and its links stay. Only its revision goes up, so a form opened before is refused (409).
- **Superseding makes a new decision**, and the link is set only then. One decision has at most one successor, so a chain never forks or loops. The request names the revision of the earlier decision, so it never replaces a text the user has not seen.
- **The status is worked out when read and never stored:** open (no decision yet), decided, or superseded. An open question cannot be superseded or supersede: there is no decision to replace or to replace it with.
- **A decision can still be corrected while it is the latest.** The audit log keeps every change of the question, alternatives, decision, rationale, evidence and decision date, before and after. The app does not show that history yet. *Rejected:* fixing a decision as soon as it is saved, which makes a typing error permanent.
- **Archive is for entries made by mistake.** Archiving the latest decision makes the one before it current again; the confirmation says so.
- **Open questions come first, then decisions, then superseded ones,** each with the latest decision date first. A decision date needs a decision; a decision without a date is allowed.
- **A revisit date is a reminder only,** also on open questions. After that day the Overview and the Decisions page say so. It is not on the calendar.
- **Decisions link to milestones (the spec's gates) and tasks.** A link is information only and never passes a gate. `services/links.py` now handles both kinds.

## 2026-12-10 — LC-11a Resources

**D-049 Resources, their versions and Markdown.** Builder choices within spec §4 and §7, except where marked; no schema or dependency change, the tables existed.
- **LC-11 is built in three parts (owner-decided on 2026-12-10):** (a) resources; (b) decisions that can supersede each other; (c) the weekly review with a fixed snapshot.
- **Markdown is shown by a small renderer of our own** (owner-decided), `frontend/src/markdown.tsx`. It makes React elements and never an HTML string, so HTML in a guide is shown as typed. *Rejected:* react-markdown, a new dependency with many packages.
- **It knows** headings, lists, task lists, quotes, code, tables, rules, emphasis and links. Anything else stays visible as typed.
- **Only http and https addresses become links.** Other addresses, such as the file name of another guide, are shown as text. Pictures are never loaded; one with a web address becomes a link.
- **The text is stored exactly as typed or imported**, up to 5 million characters, the size of a guide the import accepts.
- **A changed text is kept as a version.** The first change also keeps the text before it, dated when the resource was made, so the original of an imported guide is never lost and existing data needs no migration. A change of the title, tags or source makes no version.
- **No version can be edited or removed.** Using an earlier text saves it as a new version on top.
- **Search covers the title, text, tags, file name and source address** of the open project, and shows the first line that matches. *Not built:* one search over all kinds of records (spec §3).
- **Tags ignore capitals** and cannot contain a comma, because they are typed as a list with commas.
- **Files follow the evidence rules (D-046)**: PDF, pictures and plain text, only ever downloaded, and included in backups.
- *Consequence:* `GET /projects/{id}/resources` no longer returns the text; read one resource for it. Every version is stored whole, so a long guide that is edited often makes the database grow.

## 2026-12-10 — LC-10c Risk register

**D-048 Risks.** Builder choices within spec §4, except where marked; no dependency change.
- **Risks get a `rationale`** (owner-approved schema change): migration `0003_risk_rationale.sql` adds one optional column; existing rows do not change. *Rejected:* sharing the mitigation field, or leaving the rationale out.
- **The statuses are open, mitigating, accepted and resolved** (owner-decided). Only resolved is over: an accepted risk can still happen, so it counts as unresolved. *Rejected:* only open and resolved.
- **The score is likelihood times impact, worked out when read and never stored.** While either is not known there is no score, and the page says "Not scored".
- **Unresolved risks come first, then the highest score;** those without a score follow. Resolved risks stay in the list and can be opened again.
- **The audit log keeps every change of the likelihood, impact, rationale or status,** before and after. The app does not show that history yet.
- **A review date is a reminder only.** After that day an unresolved risk is marked, and the Overview and the Risks page say so. It is not on the calendar.
- **Archive is for entries made by mistake,** and its confirmation points to Resolved for a risk that is over.
- Task links are shared by assets and risks, in `services/links.py`.
- *Consequence:* a database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-10 — LC-10b Release gate and unresolved licenses

**D-047 The release gate refuses unresolved assets unless a reason is given.** Owner-decided on 2026-12-10, except where marked; no schema or dependency change. Passing the release gate while any asset is without cleared rights (D-046: unknown, needs review or not allowed) is refused, unless the user writes a reason. *Alternative rejected:* only a warning.
- *Rationale:* spec §3 to §5 (a gate is never silently passed; release overrides are auditable).
- **One milestone per project is chosen as the release gate**, and only that one checks assets. *Rejected:* every milestone, or several marked ones.
- **While none is chosen, milestones pass as before**, and the Overview and Roadmap say that nothing checks the open assets. *Rejected:* refusing every pass.
- **The choice is in the project's `settings_json`** (`release_gate_id`). The service checks that the milestone belongs to the project. *Rejected:* a column, which needs a migration.
- **The review history keeps the reason and every unresolved asset**, with its name and rights at that time.

Builder choices:
- **The reason has its own field**, apart from the review note. One that is not needed is refused, never dropped or recorded as an override.
- **A reason covers only what the user saw.** The request names each accepted asset with its revision; a new or changed one is refused (409).
- **A passed gate stays passed** when an asset loses its clearance later or is added; the Overview and Roadmap show it. Recording a pass again is checked again.
- **Changing the release gate is audited** (`project.release_gate_changed`), because it moves the check. A milestone that is already passed can be chosen; open assets then show as for any passed release gate.
- *Consequence:* hiding the Assets page does not turn the check off.

## 2026-12-10 — LC-10a Assets and license evidence

**D-046 Assets and their rights.** Builder choices within spec §4 and §8, except where marked; no schema or dependency change, the tables existed.
- **LC-10 is built in three parts (owner-confirmed on 2026-12-10):** (a) assets, license evidence and linked tasks; (b) the gate check for unresolved licenses; (c) the risk register.
- **Where an asset came from is never an approval** (spec). Rights start as `unknown`, and only a review changes them to `needs_review`, `cleared` or `not_allowed`. As for gates (D-018), edits cannot set them, every decision needs a note, and the history is in the audit log with the license, source and evidence hashes it was based on.
- **Only `cleared` is resolved.** Unknown, needs review and not allowed are all shown as open, and listed first.
- **Clearing needs a license or permission entered, but not a file** (owner-decided on 2026-12-10). Own work has no license file. A cleared asset without a file says "No evidence file".
- **A clearance covers what was reviewed.** Changing the origin, version, source or license, or removing evidence, takes it back to `needs_review`, audited and shown to the user. `not_allowed` is never softened by an edit.
- **Adding or removing evidence raises the asset's revision**, so a review by someone who has not seen that change is refused (409).
- **Evidence uses the receipt rules (D-044)**, now shared in `services/attachments.py`, and also accepts UTF-8 plain text, because licenses are usually text files. Markup is stored as `.txt` and only ever downloaded. Backups include it.
- **The source address must be http or https.** It is shown as a link and never fetched. The file location is a note that is never opened; it is in the project export as typed.
- **An unlinked task keeps its link row, archived**, so linking again restores it.
- *Consequence:* archiving an asset also ends its open question about rights. The confirmation says so, and the audit log keeps its rights at that time.

## 2026-12-10 — LC-09c Scenario calculator

**D-045 A scenario is a question, not a record.** The spec gives only the name. The owner decided on 2026-12-10 what it does: try another budget or planned costs and see what would remain, with nothing saved to the real budget. The other points are builder choices; no schema or dependency change. With it, the three-part split of LC-09 (D-043) is carried out.
- **Nothing is stored**, not even the scenario: it is gone when the page or the project changes. Keeping named scenarios needs a new table, so a schema change for the owner to decide.
- **The server calculates**, with the same exact amounts and totals as the budget (`POST /projects/{id}/budget/scenario`).
- **Two figures:** remaining is the budget less spending. *Left if every allocation is also used up* takes, for each category, the larger of its allocation and its spending. A cost within an allocation therefore changes the first but not the second, so planned money is not counted twice.
- **A result is shown only while it answers the inputs on the screen** and the current budget.
- **No forecasts:** no sales, income or break-even estimates.

## 2026-12-10 — LC-09b Receipts

**D-044 Receipt files, and backups that include them.** The owner decided on 2026-12-10 that backups include the receipt files (spec §7). The other points are builder choices; no schema or dependency change, the tables existed.
- **A backup with files is one ZIP**: `workspace.sqlite`, `blobs/<sha256>` and `manifest.json` with the size and hash of each entry. This holds for every kind of backup, also before an upgrade, import or restore. A workspace without files still gets a plain `.sqlite` backup, and older backups still restore. *Alternative rejected:* one shared folder of files beside the backups. It saves space, but a backup copied elsewhere would be incomplete. *Consequence:* each backup repeats all files, so disk use grows with them (up to 11 daily backups are kept).
- **A missing or damaged file does not stop a backup.** It is named in the manifest and reported, because the rest of the data must still be saved. The restore preview warns about files that neither the backup nor the current data has.
- **A changed ZIP is refused before anything is touched:** entry names, sizes and hashes must match the manifest exactly. Entry names are never used as paths. A restore first adds the files, then replaces the database; if the files cannot be added, nothing else changes.
- **Files are stored by SHA-256** in `blobs` in the data folder. Equal files are kept once. **Nothing deletes a stored file**: removing a receipt archives its record. Deleting one for privacy is not possible in the app yet.
- **The content decides what a file is**, not its name: PDF, PNG, JPEG, WebP and HEIC only. A file is checked against its hash and sent only as a download.
- **At most 8 MB per file**, because a request holds 12 MB and base64 adds a third. Spec §7 says 25 MB for imports; more needs another way to upload. At most 20 receipts per expense.
- **The project export** has no files and lists their hashes in `files_not_included` (spec 02).

## 2026-12-10 — LC-09a Budget and expenses

**D-043 Budget, allocations and expenses.** Builder choices within spec §4, §5 and §8; no schema or dependency change, the tables existed.
- **LC-09 is built in three parts (proposed, as for LC-08; the owner has not decided it yet):** (a) budget, allocations, expenses, refunds and exclusions; (b) receipts, which also change what a backup contains; (c) the scenario calculator.
- **Amounts travel as decimal text and are stored as integer minor units.** Only `services/money.py` converts, exactly. Responses carry both forms. The UI only groups digits and never adds. Signs, thousands separators and extra decimals are refused, never guessed or rounded. One entry is at most 10^13 minor units.
- **Every request with an amount names the currency the user saw.** If the project's currency changed in another tab, it is refused (409): 100 USD must not become 100 JPY.
- **Refunds** are entered as a kind with a positive amount and stored negative (spec §5). Spent is expenses less refunds.
- **Excluded entries** are only in their own total, never in spent, remaining or a category.
- **The budget is chosen by the user.** The estimates from an import are notes. Without a chosen budget nothing is shown as remaining.
- **One allocation per category**, and categories match ignoring capitals, so nothing is counted twice. Spending without an allocation is shown as not planned.
- **All recorded expenses count, whatever their date.** Future costs belong in an allocation.
- **Foreign expenses** need the original currency and amount together with the user's own amount in the project's currency. The conversion note is optional.
- **Archived, not deleted**, with an audit entry. Changes to amounts, exclusions and the budget are audited with the old and new value.
- *Consequence:* an archived expense or allocation with an amount still fixes the project's currency (D-038), and cannot be brought back in the app yet.

## 2026-12-09 — LC-08d Milestones counted from the release

**D-042 One release day for now, and release-relative milestones.** The owner accepted both recommendations on 2026-12-09. They settle the two points D-041 left open.
- **One release day, planned or past, stays until the Release page (LC-15)** (owner-decided). That ticket adds a planned day separate from the actual one, with the confirmation of the launch: future days become planned days, and the user confirms past ones. Until then the audit log keeps every earlier release day.
- **Milestones get `relative_days`** (owner-approved schema change): migration `0002_milestone_relative_days.sql` adds one optional column; existing rows do not change. It is the first upgrade of a released schema.
- **The rules are those of tasks (D-041):** a tentative span while only the preferred month is known, no target set by hand at the same time, and moves only through the preview.
- **A passed milestone never moves** (owner-approved); pending, ready for review, deferred and failed ones do. Taking back a pass takes up the current release day, and the app says so.
- **Imported gates are not read for dates.** "N days after launch" in their text stays text until the user enters the days.
- `docs/spec/schema.sql` stays the original reference. The migrations define the real schema.
- *Consequence:* a database opened by this version cannot be opened by an older one. The backup made before the upgrade can.

## 2026-12-09 — LC-08c Release-relative dates

**D-041 Dates counted from the release.** Carries out part (c) of D-039. Builder choices within spec §3, §5 and §8; no schema or dependency change, the columns existed.
- **A task can be due a number of days before or after the release.** The due date then follows from the release day and cannot also be set by hand or dragged. A date the user typed is never replaced: it must be cleared first. Clearing the days keeps the date as an ordinary one.
- **The release day is one exact day, planned or past**, stored in `actual_release_date`. The app makes no claim that the game was released; confirming the launch belongs to the Release page (LC-15). Without future days, "21 days before release" could have no date until it was too late. *Alternative for the owner:* a separate planned day, which needs a new column.
- **A month is not a day.** While only the preferred month is known, such a task has no due date. It shows a tentative span (a month wide) and is not on the calendar or overdue because of it.
- **Preview, then commit** (`/rebaseline/preview`, `/rebaseline/commit`). The commit carries a digest of the preview and is refused (409) if the project or any listed task has changed. The audit log keeps the old and new date of each task. Changing the preferred month shows the tentative dates it moves, then saves with the project form; the API's project `PATCH` does not require that preview, because no stored date changes.
- **Only open tasks move.** Done and canceled tasks keep their dates as a record. A task reopened after the release day changed takes up the new day, and the app says so.
- *Consequence:* milestones cannot be counted from the release (spec 02 asks for it for gates such as "N days after launch"). That needs a new column, so a schema change for the owner to decide. Events have the column, but it is not used yet.

## 2026-12-09 — LC-08b Recurring tasks

**D-040 Recurring tasks.** Carries out part (b) of D-039. Builder choices within spec §5; no schema or dependency change, the columns existed.
- **A schedule is an interval in days or weeks and a first day**, both or neither. The cadence in words stays a note as written or imported, and is never read as a schedule: an imported "every 2-4 weeks" has no schedule until the user sets one.
- **Tasks are created only on request.** The user chooses a period, sees the exact days and confirms. Opening the app or finishing a task creates nothing. A request may create at most 100 tasks; a longer period is refused, not cut short.
- **One task per occurrence, for good.** The occurrence key is the scheduled day, unique per rule in the database. A task that was moved, finished, canceled or archived still uses its occurrence, so asking again never brings it back.
- **Created tasks are ordinary tasks** with a due date on the scheduled day and the rule's title, workstream and acceptance criteria; priority is P1. Editing or archiving a rule never changes them. After a schedule change, the confirmation says how many tasks from the earlier schedule are in the period.
- **Scheduled days are calendar dates**, not times, so clock changes cannot shift them.
- *Consequence:* "monthly on the 1st" cannot be expressed. It needs a new column, so a schema change for the owner to decide.

## 2026-12-09 — LC-08a Calendar

**D-039 Calendar, events and time zones.** The owner approved the packages and the split on 2026-12-09; the other points are builder choices.
- **LC-08 is three tickets (owner-decided):** (a) due dates, events and the Calendar page; (b) recurring tasks; (c) release-relative dates with a preview.
- **Packages (owner-approved):** `@fullcalendar/react` 7.1.5, `@full-ui/headless-calendar` 7.1.5 and `temporal-polyfill` 1.0.9 ship with the UI as `calendar.js` and `calendar.css`, loaded when the Calendar is first opened (with `@fullcalendar/core`, `temporal-spec` and `temporal-utils`: 6 packages, MIT and Apache-2.0, no premium plugins). `tzdata` 2026.6 (Apache-2.0) joins the Python locks, because Python on Windows has no time zone data of its own.
- **Events** have whole days, or times with an IANA time zone, never both. Times are stored in UTC and shown in the browser's time zone. A clock time that a clock change skips is refused; one that happens twice must say which is meant. No schema change: the table existed.
- **An edit that says when an event is replaces all of its date fields**, so days and times can never be mixed by a partial edit.
- **A milestone's target day and month are one target.** Setting the day sets the month; a month that contradicts the day is refused. A task's due date and planning month stay independent, because a planning month is not a deadline.
- **Months are not days (spec §5):** tasks and milestones with only a month are listed under the calendar, never placed on it.
- **Dragging** asks first, shows the old and new date, and moves only that entry (spec §3). Moved to another day, an event keeps its clock time in its own time zone, also across a clock change. The day a milestone passed cannot be dragged: it is a record. Everything a drag does can also be done in the forms, which the keyboard reaches.
- **Events are archived, not deleted** (spec §8), with an audit entry. They cannot be brought back in the app yet.

## 2026-12-09 — GB-4 Project settings

**D-038 Project settings.** Carries out D-033 point 4. Builder choices within that scope; no schema change, the columns existed.
- **Fields:** platforms, team size, stage, currency, release window, north star and hidden pages join name, studio, engine and preferred release month. Stage is free text, because the spec names no stages. **Edit project** opens one form, from Overview or the new Settings page.
- **The currency cannot change while the project has amounts** (a budget, allocation or expense other than zero). The same stored number would silently mean something else, and the spec rules out automatic conversion. An allowed change is written to the audit log. *Consequence:* an imported project with a budget keeps its currency until budgets can be edited (the Budget page).
- **The release window** may be half open but may not end before it starts. Changing release months moves no task or gate. The spec's preview of the impact on relative tasks comes with relative dates, which cannot be entered yet.
- **Hidden pages** (spec §3 "hide unused modules per project") only leave the menu; their data stays. Tasks, Roadmap and Resources can be hidden. Stored in `settings_json`; other settings in that column are kept.
- **Restore preview** counts archived projects separately and marks them by name. `project_names` became `projects: [{name, archived}]`; the only client is our own UI.

## 2026-12-09 — GB-3 React UI

**D-037 The React UI (GB-3).** Carries out D-035. The owner approved the package list on 2026-12-09; the other points are builder choices.
- **Packages, pinned exactly with a lock file:** `react` and `react-dom` 19.3.1 ship with the app. `vite` 8.4.2, `@vitejs/plugin-react` 6.3.1, `typescript` 7.0.2, `@types/react` 19.3.3 and `@types/react-dom` 19.3.0 only build it. Packages are installed with `--ignore-scripts`. Node 24 is needed only to change the UI and in CI; `start.bat` still needs only Python.
- **Compiled files are committed** in `static/` with fixed names (`index.html`, `app.js`, `app.css`, `licenses.md`). The server serves the first three by name, as before, under the same Content-Security-Policy. CI builds them again and fails on any difference. `licenses.md` carries the licence notices of the shipped packages; it is not the licence review of LC-19.
- **API types are generated** from `docs/openapi.json` by `scripts/generate_api_types.py`, our own small script; `openapi-typescript` does not support TypeScript 7. A test fails when they are out of date.
- **Pages load only what they show.** Intended differences from the old UI: the Tasks list and each board column show 100 tasks at a time with **Show more**; search waits 0.15 s after typing and accepts 200 characters (the API limit); opening a page loads current data instead of redrawing data loaded earlier; a task form can open before its parent and predecessor choices have arrived, and keeps the task's links if saved early.
- If saving works but the refresh after it fails, the form closes and the error is shown at the top of the page. The old UI kept the form open, which invited saving twice.

## 2026-12-09 — GB-2 API contract

**D-036 Paginated, typed API (spec §8).** Implements D-032 and the type checker of D-026. mypy was chosen by the owner; the other points are builder choices within D-032.
- **Lists** return `{items, next_cursor, total}`: projects, tasks, milestones, gate reviews, months, recurrences, resources, backups. `limit` is at most 100 (the default). `total` is an addition to the spec: it counts what matches the filters, so a client can show "n of N". Cursors hold the sort key of the last item, so rows added or removed between pages do not shift the rest; a cursor for another list, order or day is refused (422).
- **`GET /projects/{id}` returns only the project.** Its records are separate lists. `GET /projects/{id}/tasks/{task}` reads one task.
- **The server works out task order, search, `blocked` and `overdue`** (rules of D-024, unchanged). Filters: `q`, `status`, `open`, `blocked`; `sort` is `next` (spec §3 order, the default) or `created`. `today` is the user's local date; the default is the server's, which is the same computer. Each task lists its predecessors with title, status and waiver.
- **Create requests return 201.** `POST /imports/commit` returns 200 when the archive was already imported and nothing was created.
- **Paths:** `/import` became `/imports/preview` and `/imports/commit`; `/projects/{id}/export` became `/exports/{id}`; `/backup` became `/backups`; `/restore` became `/restore/commit`. The old paths are gone: the only client is the bundled UI.
- **Kept differences from spec §8:** projects are archived with `POST .../archive` and `.../unarchive`, not `DELETE` (D-022, D-033); the revision is sent in the body or query, not `If-Match`; a commit sends the archive again with the preview's digest, so nothing is staged on the server.
- **`docs/openapi.json`** is generated from the request and response models by `scripts/export_openapi.py`; client types will come from it in GB-3. A test fails when it is out of date. The app does not serve it.
- **mypy 2.4.1** checks `launch_control` (`mypy.ini`), run with `uvx` locally and `pipx` in CI, pinned, not a project dependency (as ruff, D-008). Tests and scripts are not type-checked.
- *Consequence:* the current UI follows every page to rebuild the whole project, so it opens a 10,000-task project more slowly (about 3.0 s, was 2.0 s) until GB-3 loads only what it shows.

## 2026-12-09 — Frontend stack (owner-decided)

**D-035 The UI moves to React, TypeScript and Vite.** Settles the question D-002 left for the Gate B spike; evidence in `docs/reviews/2026-12-09_GateB_frontend_spike.md` (GB-1).
- The owner decided to adopt the stack. The proposals put to the owner with that question, and not objected to, are the working plan: **compiled files are committed**, so `start.bat` needs only Python, and CI rebuilds them and fails on any difference (CI must first confirm the identical-build result); **order:** GB-2 API contract, response models, pagination and Python type checker; GB-3 port of the UI with no behaviour change; GB-4 project settings (D-033 point 4); then LC-08.
- Node 24 is a development tool only. Adding the npm packages to the repository happens in GB-3.
- *Rationale:* Gate B adds several data-heavy pages and a calendar; typed clients catch contract mismatches. *Consequence:* a build step and an npm lock file to maintain; `static/ui.js` stays in use until GB-3 replaces it.

## 2026-12-09 — Dependency check before Gate B (owner-decided)

**D-034 FastAPI and Starlette upgrade after the dependency check.** The D-033 check (`pip-audit`, GA-23) found five advisories in Starlette 0.50.0. None was exploitable as the app is written, but the request guard read `request.url`, which one of them concerns.
- **FastAPI 0.128.2 → 0.166.0 and Starlette 0.50.0 → 1.10.0** (owner-decided "upgrade before Gate B"). Both locks regenerated with the README command; no other locked version changed.
- **New transitive dependency `opentelemetry-api` 1.46.1**, required by FastAPI since 0.142.0 (owner-approved, chosen over staying on FastAPI 0.141.1 with a directly pinned Starlette). It is the tracing API only: without an SDK and exporter its calls do nothing and nothing is sent. No OpenTelemetry SDK or exporter may be added; a test fails if one is installed.
- **The guard decides on `r.scope["path"]`**, the path the router uses, never on `request.url`, which Starlette rebuilds from the Host header and the request target. A test reads the guard's source to keep it that way, and hand-built ASGI requests check hostile Host values and targets without a leading `/`.

## 2026-12-09 — Gate A sign-off (owner-decided)

**D-033 Gate A accepted.** The owner marked §6 of `docs/reviews/2026-12-09_GateA_acceptance_review.md` on 2026-12-09:
1. **Gate A is accepted** as a usable private roadmap (spec 03), on the evidence in that review, the independent review (`2026-12-09_GateA_independent_review.md`) and the fixes GA-16 to GA-20. The owner confirmed the owner-reported runs: CI green on Python 3.12 (including `main` after the GA-12 to GA-21 pushes, checked on GitHub Actions), the private Phase I import, and the clean-account start.
2. **The packaged offline build** (LC-01 third criterion) is deferred to LC-18 in Gate D. LC-01 stays partial until then.
3. **The evidence gaps** listed in §4 of the review are accepted for Gate A.
4. **Project settings, the restore-preview marking of archived projects, and removal** go into one small Gate B ticket. **Archive stays the only way to remove a project: no permanent delete.** This makes D-022 owner-approved. A permanent delete is irreversible and would not remove the project from older backups; it can be asked for later as its own decision.
5. **Dependency audit:** one vulnerability check before Gate B starts, run as a tool (for example `uvx pip-audit` against the hashed locks), not added as a project dependency. It sends only package names and versions to a public vulnerability database. Licence review stays with LC-19.
6. **Gate B order:** (1) the frontend spike (D-002), together with the API contract alignment and pagination (D-032) and the type checker (D-026); (2) the settings ticket from point 4; (3) LC-08.

## 2026-12-09 — Independent review Low findings (owner-decided)

**D-031 Phase I months, nested archive entries and stale project data.** Independent review L2, L3 and L5.
- **Months (L2, spec 02 "invalid months … are blocking errors"):** the import is refused, with the field named, when `release_window` ends before it starts (`project.release_window`), when the months list is not consecutive in order (`months.N.month`, the first month that does not follow the one before), and when a task's month is not in the months list (`tasks.N.month`). A one-month window and tasks without a month are allowed.
- **Nested archive entries (L3):** a file in a subfolder is never read. If every part of its path is safe (no empty part, `.`, `..`, backslash or colon), it is listed under "Not imported" like an extra top-level file; folder entries are skipped. An unsafe entry still refuses the archive, and the message now names it. On Windows, Python's `zipfile` reads a backslash in an entry name as `/`, so such an entry is a (never read) nested file there.
- **Project switch (L5):** `refresh()` in `ui.js` numbers each call and drops a response that arrives after a newer call started, so a quick second switch never shows the first project's data. A browser test holds one project's response in the page to make the race certain.

**D-032 API contract alignment is one Gate B ticket.** Independent review L4. Create endpoints returning 200 instead of 201 (D-016), lists returned bare instead of `{items, next_cursor}`, no pagination of `GET /projects/{id}` (D-023; 0.59 s and 7.4 MB on a 10k-task project in the review), and path differences from spec §8 (for example `/import` against `/imports/preview` and `/imports/commit`) are aligned together in one ticket early in Gate B, with the frontend spike (D-002), because each change also changes the UI client. Until then they are known limits.

**D-001 correction (independent review L6).** The as-received baseline commit is `af2b0f7` ("Baseline: Gate A private alpha as received, plus technical review"), the repository's root commit. `5a86c69`, named in D-001 and in the GA-0 notes, does not exist in this repository (history was rewritten after D-001 was written). Diff reviews of all work since the baseline against `af2b0f7`.

## 2026-12-09 — Module split (owner-decided)

**D-030 The code is the `launch_control` package; tests point at the real modules.** Completes the split D-002 asked for (independent review M3, earlier review F16), before Gate B.
- Layout: `api/` (FastAPI app, guard, error handlers, one `APIRouter` per area), `services/` (tasks, gates, projects, importer, backups, session, common), `repository.py` (connections, `DatabaseGate`, generic row helpers, audit), `migrations.py`, `schemas.py`, `errors.py`, `logs.py`, `launcher.py`, and `state.py` for shared runtime state. `app.py` stays as the entry point that `start.bat` and the smoke script run.
- The split was mechanical, by a generator script (not committed): each top-level statement moved whole, by name. The only rewrites: shared state is read and written as `state.NAME` (its `global` statements removed); `@app.<verb>` became `@router.<verb>`; calls of `backup` and `write_backup` from other modules go through the `services.backups` module so tests can patch them; a local variable `state` in `main()` became `outcome`. The route table (paths, methods, order, handler names) is identical before and after.
- Tests were repointed by a second script: `app.NAME` and `(app, "NAME"` now name the module that holds NAME; no assertion changed. The source check that the runtime does not read `docs/spec/schema.sql` now scans every package file.
- *Scope:* this is a split, not a rewrite. Route handlers still open their transactions and call the generic helpers; SQL is still written in services and routes, and there is no repository class per table. Moving route bodies into service functions happens when each area is next changed.
- *Rationale:* Gate B adds several modules; separating them now, with the 326-test suite as the safety net, costs less than later. *Consequence:* code and tests import from `launch_control.*`; `app.py` no longer holds application code. D-002's module split is done.

## 2026-12-09 — Currency and budget amounts on import (owner-decided)

**D-029 Budgets use the currency exponent, exactly.** Independent review M2; spec 02 ("convert to integer minor units using the currency exponent").
- The source `currency` must be an uppercase 3-letter code. `CURRENCY_EXPONENTS` in `app.py` lists the ISO 4217 currencies that do not use 2 decimal places (0: BIF CLP DJF GNF ISK JPY KMF KRW PYG RWF UGX UYI VND VUV XAF XOF XPF; 3: BHD IQD JOD KWD LYD OMR TND; 4: CLF UYW). Every other code uses 2, so an invented but well-formed code is accepted with 2. Codes without minor units (XAG XAU XBA XBB XBC XBD XDR XPD XPT XSU XTS XUA XXX) are refused.
- Amounts are converted exactly (decimal arithmetic on the number as written), never rounded. An amount with more decimals than the currency allows refuses the import, naming the field. `budget_min` greater than `budget_max` refuses the import.
- Any JSON number in `project.json` that a float cannot hold exactly as written (more than about 17 significant digits) refuses the import. Numbers are still parsed as floats, so the canonical digest (D-020) and duplicate detection are unchanged.
- *Rationale:* stored money must never change silently (CLAUDE.md), and Budget (LC-09) builds on these minor units. A full ISO list was rejected because a missing code would block a valid archive. *Consequence:* an archive with a lowercase or non-ISO currency, over-precise amounts or a reversed budget range that imported before is now refused until the source is fixed. Only import writes currency and budgets today.

## 2026-12-09 — Open work under a done parent (owner-decided)

**D-028 No open subtask under a done parent.** Completes D-005 from the other side and settles the question D-017 left open (reopening a subtask under a done parent). Independent review M1.
- Refused with 422, and nothing changed or audited: creating an open task (not done, not canceled) with a done parent (`field: parent_id`); moving an open task under a done parent (`field: parent_id`); changing a done or canceled subtask of a done parent to an open status (`field: status`). The message names the parent and says to reopen it first; reopening the parent follows D-004.
- Allowed: done or canceled subtasks under a done parent, canceling a done subtask, moving a task under a done parent while completing it in the same request (the completion rules then apply), and edits that neither open nor move a subtask.
- Rows that already break the rule (from before this decision, or written directly) are not repaired and do not block unrelated edits. Import is not changed by this decision.
- *Rationale:* the same invariant D-005 enforces at completion, with no silent state and no automatic change to the parent (CLAUDE.md). *Consequence:* adding work under a finished parent takes two steps (reopen the parent, then add); D-017's "not restricted" sentence on reopening subtasks is superseded.

## 2026-12-09 — Local interpreter (owner-approved)

**D-027 Local acceptance runs use a supported Python.** The project `.venv` is built with Python 3.12 (installed with `uv python install 3.12`), the version `start.bat` prefers and CI uses. Recorded test results come from that venv; a result from any other interpreter must name it. *Rationale:* independent review M4 found the local evidence was produced on Python 3.15.2, which README and D-009 do not support. *Consequence:* the old 3.15.2 venv is kept aside locally as `.venv-py315-old` until the owner deletes it; earlier ticket results recorded on 3.15.2 stay as they were, and the GA-16 run on 3.12 covers the same suite.

## 2026-12-09 — Gate A CI scope (owner-decided)

**D-026 Minimal CI in Gate A; type checker moved to Gate B.**
- Spec 03 LC-01 asks for "CI" and "lint/typecheck/unit smoke". The owner decided Gate A gets a minimal CI and the type checker moves to Gate B, with the frontend spike (D-002), where TypeScript is already being decided.
- `.github/workflows/ci.yml` runs on every push and pull request on `windows-latest` with Python 3.12: install `requirements-dev.lock` with `--require-hashes`, `ruff==0.14.10 format --check --line-length 120 .`, `ruff check --select F .` (ruff's implementation of the pyflakes rules, so one pinned tool does both), and the full `unittest` suite. The browser tests run on the Edge that ships with the runner; nothing is downloaded by Playwright.
- `actions/checkout` and `actions/setup-python` are third-party CI dependencies, pinned by commit hash with the tag in a comment. The workflow has read-only `contents` permission, keeps no checkout credentials and uses no secrets. Ruff stays a tool, not a project dependency (D-008).
- To make the repository-wide format check pass, five older test files were reformatted; their ASTs were verified identical before and after (as in D-006).
- *Rationale:* CI catches a missed local run at low cost; a type checker on the current untyped `app.py` would be a large change with little Gate A value. *Consequence:* the LC-01 "typecheck" criterion stays partial for Gate A by decision; CI results depend on GitHub Actions being available, but the app and local tests do not.

## 2026-12-08 — GA-11b browser tests

**D-025 Browser test harness and remembered project.**
- `playwright==1.65.3` (with `greenlet`) is a development dependency in `requirements-dev.txt` and the hashed `requirements-dev.lock`. It is not in `requirements.txt`, so `start.bat` does not install it. The tests use `channel="msedge"`; `playwright install` is never run.
- The browser tests start the real launcher (`app.main`) in a subprocess with a temporary data folder whose name has a space and a non-ASCII character, and read the one-time startup URL that the launcher would open. Each test class has its own launcher and browser context; each test its own page. They stop the launcher through the shutdown API, as Quit does. Any page error, and any console error other than a failed request, fails the test.
- They run with the normal suite and skip themselves with the reason when Playwright or Edge is missing, or when `LC_E2E=0`. *Rationale:* acceptance evidence should run by default on the owner's machine, but a clone without the dev lock must still pass.
- **The open project is remembered** in the browser (`localStorage` key `lc_project`), like the saved filters (D-024), so a reload stays on the same project instead of jumping to the first one by name. Found while writing the tests.

## 2026-12-08 — GA-11 scope and UI choices

**D-023 GA-11 split, browser tests and pagination (owner-decided).**
- GA-11 is split. **GA-11a**: F14 UI fixes and the keyboard pass, committed on its own. **GA-11b**: Playwright E2E tests and the Gate A evidence matrix.
- Playwright (D-003) drives the **Microsoft Edge already installed** on Windows (`channel="msedge"`), not a downloaded browser; the tests skip when Edge is missing. Adding the package and re-locking happens in GA-11b.
- Pagination of `GET /projects/{id}` is **deferred to Gate B** and recorded as a known limit.

**D-024 UI rules (GA-11a).**
- **Dialogs:** `alert`, `confirm` and `prompt` are replaced by one in-page dialog. Escape or Cancel always means no. Destructive questions (archive, stop, discard changes, import a copy) start with focus on Cancel.
- **Form errors** stay in the form under its heading; the fields the server names are marked and focused, so nothing typed is lost. Leaving a changed form (Cancel, Escape, closing the tab) asks first.
- **Task order** follows spec §3: pinned (lower pin first), then overdue, then priority P0 to P3, then due date, then creation order. "P0" in the spec is read as the priority order. A month-only date counts as its last day and is overdue only after the month ends; a day date is overdue after that day; the local date of the browser is used. Done and canceled tasks are never overdue. The Overview shows ready tasks and, separately, blocked ones, each with "n of N".
- **Search** covers external id, title, description, workstream, acceptance criteria, completion note and blocker, not ids or hidden fields.
- **Saved view:** search text, status filter and board/list are kept per project in this browser (`localStorage`), and the last page globally. Each project has its own filters, and an active filter shows "Showing n of N tasks (filtered)" with **Clear filters**, so no filter is hidden.
- **Keyboard:** a skip link (handled in script, because a `#hash` in the address is read as a startup token), the current page marked with `aria-current`, focus moved to the page heading after navigation or when the focused control disappears, a visible focus ring, labelled search and status controls.

## 2026-12-08 — GA-10 project choices

**D-022 Archive, export and list order.**
- **Archive** sets `projects.archived_at` (UTC); **unarchive** clears it. Both need the current revision, record an audit event (`project.archived`, `project.unarchived`) and are refused with 409 if the project is already in that state. No rows are deleted or changed.
- **An archived project is read-only and hidden.** Detail and every edit return 404, as before GA-10. It is listed only with `GET /projects?include_archived=true`, and can be exported or unarchived. Re-importing its source reports `duplicate` with `archived: true`. *Rationale:* the spec asks for archive plus "archived project can export"; reusing the existing 404 rule means no route can modify an archived project by mistake.
- **Export** is `GET /projects/{id}/export`: one JSON document `{format: "launch-control-project-export", version: 1, exported_at, schema_version, project, tables}`. `tables` holds every table with a `project_id` column (found from the schema, so later tables are included), all rows including archived ones, in creation order, read in one snapshot. It is a minimal, readable export, not the portable v2 ZIP (LC-17), and there is no import for it. The file name is ASCII only (accents dropped, other characters replaced).
- **Order:** projects are listed active first, then by name ignoring case (Unicode case folding), then by exact name, creation time and id. Detail lists have a defined order: gates in plan order (GA-7), months by month, other lists in creation or import order.
- **Delete** is not offered. *Rationale:* archive covers "remove from view" without risk; permanent deletion can be decided later with its own safeguards.

*Consequences:* an archived project cannot be viewed in the app, only exported; unarchive it to look at it.

## 2026-12-08 — GA-9 backup and restore choices (owner-approved)

**D-021 Backups, retention and restore.**
- **Every backup is verified** (`quick_check`, schema version) before it gets its final name, and is a single self-contained file. The name starts with its kind: manual, daily, pre-import, pre-migration or pre-restore.
- **Daily backup** on the first API request of each local day, only when there are projects and none exists for today. A failure is logged and never blocks the request.
- **Retention (owner's choice):** only daily backups are pruned: the newest per day for the 7 most recent days that have one, and the newest per ISO week for the 4 most recent weeks. Manual, pre-import, pre-migration and pre-restore backups are never deleted automatically. *Rationale:* never silently delete a backup the user or a risky operation made.
- **Restore (owner-approved design):** only from a file in the backups folder. It is copied to staging and checked (integrity, foreign keys, version; older versions are migrated in staging, newer ones refused) before anything live changes. The commit needs the preview id and the typed word `RESTORE`. A verified pre-restore backup comes first. Then the staged copy is written into the live database with the SQLite backup API in one write transaction, instead of a file swap. *Rationale:* a file rename cannot replace an open database on Windows, and the backup-API write is atomic: a crash or error leaves the previous data, which a crash test confirms.
- **Database gate:** request connections share the database and a restore waits for them, blocking new ones, with a 30 s limit. Shared use is re-entrant per thread to avoid deadlocks.

*Consequences:* non-daily backups accumulate and need manual cleanup. The backup location is fixed at `DATA/backups` for now.

## 2026-12-08 — GA-8 import choices

**D-019 Imported status (owner-decided).** Phase I has no evidence, review notes or completion notes.
- Every imported gate starts **pending**, whatever its source status, recognised or not.
- An imported **done** task starts **not started**. Other task statuses are kept; an unknown task status is still a blocking error.
- The preview warns for each one, the original `project.json` (with the source status) is kept in the import record, and each changed record gets an audit event (`milestone.imported`, `task.imported`).

*Rationale:* spec "gate cannot be silently passed" and "no inferred completion". Rejecting the archive would force hand-editing the source; keeping the status would create passed gates and done tasks without evidence.

**D-020 Duplicate detection and backups.**
- The import digest is SHA-256 over a canonical form: `project.json` parsed and re-serialised with sorted keys, plus the guides by name, under a format tag. Files that are not imported do not count. The raw ZIP digest is still matched, for projects imported before GA-8.
- On a duplicate the user can skip (open the existing project) or **clone** (import a separate copy). Merge by external-ID mapping is left for later.
- The pre-import backup is taken inside the import transaction, after every check, while it holds the write lock. *Rationale:* a rejected commit must leave no backup (F10), and holding the lock makes the copy exactly the pre-import state. The cost is that writes wait during the backup, which is short for a single-user database.
- Source validation uses a Pydantic model with `extra="allow"`, so unknown fields are reported, not refused.

*Consequence:* re-importing the same project (even repacked) no longer creates a copy unless asked. The import record now stores the original `project.json` text instead of a re-serialised copy.

## 2026-12-08 — GA-7 gate review choices

**D-018 Gate reviews.**
- **One path for gate state.** Status, evidence and review note change only through `POST …/milestones/{id}/review`. PATCH edits planning fields only, accepts the review fields when they are resent unchanged (for full-body clients), and refuses a change to them. Create starts every gate as pending. *Rationale:* spec "gate cannot be silently passed" and "gate status is human decision". A second path through PATCH would need its own audit and rules.
- **Every decision needs a review note**, not only a pass, because the spec asks for "defer/waiver with rationale". Pass also needs non-blank evidence. A null or omitted evidence keeps the stored evidence, so a blank form field never erases it.
- **History lives in `audit_events`** (`milestone.reviewed`), which is append-only and needs no schema change. The milestone row holds only the latest state. `GET …/reviews` reads the history back.
- **`actual_date`** is set to the local date of the first pass, kept on a re-review of a passed gate, and cleared by any other decision. The previous value stays in the history.
- **Next milestone** is the first pending or ready-for-review gate by target month (unscheduled last), then creation order. Deferred and failed gates are shown separately.

*Consequence:* existing API clients that set gate status by PATCH must switch to the review endpoint. In this repository that is only the UI, which is updated.

## 2026-12-08 — GA-6 completion choices

**D-017 Waivers, reopen and audit.** This implements D-004 and D-005.
- **Waivers** are per edge, in `task_dependencies.waiver_note`, set through `waivers` on a task PATCH or `POST …/tasks/{id}/complete`; there is no separate waiver endpoint. A waiver satisfies any unfinished predecessor, canceled or not. *Rationale:* spec "canceled predecessor does not satisfy unless waived" and "completing blocked task requires explicit rationale". The waiver note is that rationale, per predecessor. An explicit `blocker` needs only the normal completion note.
- **Reopen** means leaving `done` for any status, canceled included. A rationale is required only when a done, unarchived dependent relies on the task through an **unwaived** edge, because a waived edge stays satisfied whatever the predecessor's status. The rationale goes in the PATCH body (`rationale`), so the UI can resend the same edit. It is stored only in the audit log. Every reopen is audited, with or without dependents.
- **Parent completion** counts subtasks that are not done, not canceled and not archived. Reopening a subtask under a done parent is not restricted: this is not decided, and it is raised with the owner.
- **Audit events** are written in the same transaction as the change, with JSON detail that includes the note text. The audit log is local project data, like the notes themselves; it is never written to the application log.
- **Complete endpoint** returns 200, like PATCH, not 201, because it creates nothing.

*Consequences:* completion state can no longer contradict dependencies except through an explicit, audited reopen. Dependents of a reopened task stay done and are listed. The UI shows them as blocked.

## 2026-12-08 — GA-5 partial update choices

**D-016 Partial updates and dependency endpoints.**
- **PATCH** writes only the keys supplied. An explicit `null` clears a nullable field; `null` for a required field is a 422. The `dependencies` key, when present, sets the exact predecessor set by difference, so unchanged edges keep their waiver notes.
- **Rules are checked on the merged record**, but only when a value they depend on changes: completion when a task becomes done or its evidence or predecessors change; the gate pass rule when a gate becomes passed or its evidence or review note changes. *Rationale:* partial edits such as a board re-rank must not be blocked by an inconsistency they did not cause (for example a reopened predecessor before GA-6, or an imported passed gate without evidence). Stored invariants are still enforced whenever they are touched.
- **Dependency endpoints:** `POST …/tasks/{id}/dependencies` (201) and `DELETE …/tasks/{id}/dependencies/{pred}?revision=N`. Both bump the task's revision, because the edges are part of the task's state that other tabs see. The revision is a query parameter on DELETE rather than `If-Match`, to keep one revision mechanism. Duplicate and unknown-reference errors are 422 `invalid_reference`, following D-012.
- **201 only for the new endpoint.** The existing create endpoints keep 200, so the UI and tests do not change in this ticket; aligning them with spec §8 is left for a later ticket.
- **Write transactions** for record edits begin with `BEGIN IMMEDIATE`, so checks read the state that will be written. This serialises writers, which SQLite does anyway.

*Consequences:* clients can send only the fields they change. Existing full-body clients (the UI) behave as before.

## 2026-12-08 — GA-4 session choices (owner-approved security change)

**D-015 Session bootstrap and CSRF storage.**
- The per-run startup token is single use and expires after 10 minutes.
- The session cookie (HttpOnly, SameSite=Strict) and an `X-CSRF` header are both required on every `/api/v1` request, reads included.
- The CSRF value is returned only by the token exchange. There is no endpoint that derives it from the cookie.
- The owner chose **localStorage** over sessionStorage for the CSRF value. localStorage is scoped to the exact origin, including the random per-run port, so new tabs and reloads keep working, which the spec's multi-tab revision checks assume.

*Consequences:* a different browser, or the same browser after closing it, needs a restart. A value left in localStorage is worthless once the run ends. The review's original sessionStorage proposal was declined.

## 2026-12-08 — GA-3 validation and error choices

**D-012 Error envelope and status codes.** Every error uses `{code, message, field_errors, request_id}`.
- 400 for unparseable bodies.
- 404 for missing or scoped-mismatch records.
- 409 only for stale revisions.
- 422 for validation and business rules. FK and uniqueness errors are 422 `invalid_reference`.
- 411 and 413 come from `Content-Length` before the body is read.

Request ids are server-generated and never taken from the client, so they are safe to log.

**D-013 Request models.** Pydantic models with `extra="forbid"` and strict types. A missing PATCH `revision` is a 422 validation error, not a 409. The models deliberately reproduce pre-GA-3 defaults for omitted fields, so GA-5 can change PATCH to partial updates in one reviewable step.

**D-014 Local log.** The log is `DATA/logs/launch-control.log`, rotating at 1 MB with 5 old files kept.
- It records request metadata only: never bodies or query strings.
- A formatter redacts the startup token, session and CSRF values, and the data, app and home paths.

*Rationale:* this follows the spec's "logs local, rotate, redact text/tokens/paths". The request id ties an on-screen error to its log line.

## 2026-12-08 — GA-2 migration choices

**D-011 Migration runner.** This implements the runner from D-002.
- **Files:** forward-only numbered SQL files in `migrations/`, keyed on `PRAGMA user_version`. A released file is never edited: its hash is pinned in `tests/test_migrations.py`, and any fix ships as a new file.
- **Transaction:** all pending steps run in one transaction. The runner manages transactions, so migration files may not contain transaction-control statements.
- **Backup:** an existing database is backed up and the copy verified before any change. Fresh, empty databases are not backed up, because there is nothing to protect.
- **Refusals:** newer and unversioned non-empty databases are refused without any change.
- **Limitation:** a migration that needs `PRAGMA foreign_keys=OFF` (an SQLite table rebuild) cannot run inside the transaction. When one is needed, extend the runner: switch FKs off outside the transaction, rebuild, then run `foreign_key_check` before commit. Alternatively, revisit Alembic, as D-002 allows.

*Rationale:* the spec's intent (forward-only, preflight backup, refuse newer) without a new dependency. `docs/spec/schema.sql` is reference documentation again, so editing it can no longer change what new installs get.

## 2026-12-08 — GA-1 startup choices

**D-009 Install sentinel and Python selection.** start.bat delegates to `scripts/bootstrap.py`, which uses only the standard library.
- A new venv is created only with Python 3.12 or 3.11, preferred in that order.
- An existing venv on another version is kept and used, with a warning. It is never deleted automatically.
- The install is complete only when `.venv/launch-control-install.json` matches the SHA-256 of `requirements.lock` and the venv's Python major.minor version.
- Dependencies come from `requirements.lock` with `--require-hashes`, which completes D-008.

*Rationale:* a failed or offline first run must recover on the next start without manual deletion, and later starts must not need the network.

**D-010 Port, instance and shutdown.**
- The default is a random free loopback port. The bound socket is passed to uvicorn, so there is no gap in which another program could take the port. `LC_PORT` is an explicit override.
- An OS file lock on `DATA/instance.lock` refuses a second instance on the same data folder. We do not try to reach the running instance or reuse its tab, because that would need an unauthenticated control channel or a token on disk. The user is told to use the existing tab or stop it.
- The browser opens only after `/api/health` answers.
- `POST /api/v1/shutdown` stops the server gracefully and needs the normal session and CSRF.
- The launcher never kills another process.

*Consequence:* bookmarks with a fixed port no longer work by default. Each start opens a fresh tokenised URL.

## 2026-12-08 — Gate A review decisions (owner-approved)

**D-005 Parent completion.** A parent task cannot be marked done while any subtask is open (not done and not canceled). Encoded as an expected-failure test; implemented in GA-6.

**D-004 Reopening completed predecessors.** Reopening a task that has completed dependents requires an explicit rationale, which is recorded in the audit log. The affected dependents are listed to the user. Dependents are not silently changed. Encoded as an expected-failure test; implemented in GA-6.

**D-003 Browser E2E tooling.** Playwright (Python) is approved as a development-only dependency for browser tests. It will be added and locked in GA-11, not before.

**D-002 Architecture.** Keep FastAPI, Python `sqlite3` and dependency-free browser JavaScript for Gate A.
- Add Pydantic request/response models.
- Split the code into api/services/repositories modules.
- Use a forward-only numbered-SQL migration runner keyed on `PRAGMA user_version`, with a pre-migration backup.

Do not adopt SQLAlchemy/Alembic now; revisit if migrations need complex table rebuilds. Decide React + TypeScript + Vite in a timeboxed spike as the first Gate B ticket, before LC-08.

*Rationale:* a rewrite before Gate A is correct adds risk without fixing defects, and the ORM adds little for single-user SQLite. Gate B is where frontend component libraries pay off. *Consequence:* this deviates from spec §2 and is documented in README "Scope and deviations".

**D-001 Version control.** A Git repository was initialised on `main`. Commit 5a86c69 is the as-received baseline plus the review. Ticket work happens on branches and is committed only with owner approval.

## 2026-12-08 — GA-0 implementation choices

**D-006 Formatting without behaviour change.**
- `app.py` and `tests/test_app.py` were reformatted with ruff, and the AST was verified identical before and after.
- `static/ui.js` got a whitespace-only reformat via a checked script, because Node is unavailable. Non-whitespace characters were verified identical, no newline was placed where JavaScript automatic semicolon insertion applies, and the UI was smoke-tested in a browser.

**D-007 Line endings.** `.gitattributes` stores text as LF and checks out `*.bat` as CRLF. `cmd.exe` can mis-parse labels in LF batch files.

**D-008 Lock files.** Hashed, cross-platform locks (`requirements.lock`, `requirements-dev.lock`) are generated with `uv`. `start.bat` still installs from `requirements.txt` until GA-1 switches it to the lock with `--require-hashes`.
