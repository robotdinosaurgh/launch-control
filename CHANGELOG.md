# Changelog

All notable changes to Launch Control. The version is `__version__` in `launch_control/__init__.py`; the Windows package carries it in its name.

## 0.1.1 — not yet released

The first public version. The program works as 0.1.0 does; only its version number changed.

- The source is public, in a repository that starts with this version's files. 0.1.0 was released privately and its package is not published.
- The copyright notice in `LICENSE`, `NOTICE` and `README.md` names the author's GitHub account.
- Security problems can be reported privately through the repository's **Security** tab; see [SECURITY.md](SECURITY.md).

### Known limitations
- An automated test of archiving a resource failed once on CI, and its cause is not known. If archiving a resource shows no "Archived" notice, reload the page and check the list.

## 0.1.0 — 2026-12-12

The first version: a local, single-user workspace for planning, producing and launching an indie game. It runs on Windows, offline, with no account, and keeps every project in one SQLite database on your computer.

### Projects
- Several projects side by side, each with its own currency, release window, workstreams and pages. Archive, unarchive and export a project.
- **New project** starts blank or from a template: *Indie game, from prototype to release* (milestones, tasks with dependencies, risks, a release checklist and a guide, with no dates or estimates of anyone's own).
- Import a Phase I roadmap archive, or a project file from another Launch Control.

### Planning and production
- Overview: today's pinned priorities, actionable and blocked tasks, deadlines, the gate, the budget and alerts, without invented scores.
- Tasks with dependencies, subtasks, filters, a board and completion evidence; milestones with gate reviews and history; monthly planning; recurring tasks.
- Calendar by month, week or agenda, with time zones; dates counted from the release move only after a preview.
- Budget in exact minor units, with allocations, expenses, refunds, receipts and a scenario calculator.
- Assets with their origin and licence evidence; risks with scores; resources in Markdown with versions and search; decisions with supersession; weekly reviews whose figures are frozen when finished.

### Publishing, feedback and release
- Marketing campaigns, content and posts per platform; creators and outreach with opt-outs. Launch Control never posts or sends anything.
- Playtests that keep what was observed apart from what was reported, with a redacted report; issues with severity and verification; feedback kept word for word, with themes and an optional copy-and-paste AI suggestion that is never applied on its own.
- Analytics observations with honest denominators and a CSV import; a release page with the release gate, checklist, launch-day list and support reviews.
- Optional time tracking, and an optional GitHub issues import from a file you save yourself.

### Data and safety
- Daily, manual and pre-change backups, checked before they count; restore through a staging copy; numbered migrations with a backup first.
- Project files (export and import) with every record and attached file, checked completely before anything is written.
- Listens on 127.0.0.1 only, with Host, Origin, session and CSRF checks; loads nothing from the internet; a local log without your data.
- Keyboard-only use, 200% zoom, and contrast checked on every page.

### Distribution
- A Windows package (a ZIP of one folder) that runs without Python, Node or administrator rights, with a SHA-256 checksum. Not signed.
- Released under the MIT License. Every bundled part's licence is in the package's `licenses` folder; see [NOTICE](NOTICE) and [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).
