# Development

How Launch Control is built and tested. The licences of everything it uses are in [DEPENDENCIES.md](DEPENDENCIES.md).

## Windows package
`LaunchControl-<version>-windows-x64.zip` holds one folder with `LaunchControl.exe`, which runs without Python, Node or administrator rights. Users extract it and double-click the program; `packaging/README.txt`, shipped in the ZIP as `README.txt`, tells them how to install, update and uninstall, and what to do about antivirus warnings. The data folder is the same as with start.bat, so both can be used with the same data, though not at the same time.

**Build** (Windows, with the Python 3.12 the package is to contain; the tests run on 3.12.16):

```
py -3.12 scripts\build_windows.py --private-words C:\path\outside\the\repository\private-words.txt
```

If `py -0p` does not list 3.12, for example because uv installed it, give the path of that Python instead: `& (uv python find 3.12) scripts\build_windows.py --private-words ...`. The same goes for `smoke_package.py` below.

It makes `.venv-build` from `requirements.lock` and `requirements-build.lock` (PyInstaller 6.22.3, hashed; only this step needs the package index), builds `build\dist\LaunchControl` from `packaging\LaunchControl.spec`, adds `README.txt`, `LICENSE.txt`, `NOTICE.txt`, `BUILD.txt` (the version, the Git commit, and whether the working tree had changes) and the licences of Python, the libraries of its runtime (from `packaging\licenses`) and every bundled package (`licenses\`), runs `scripts\check_package.py` on the folder, and writes the ZIP and its `.sha256` to `dist\`. The ZIP lists its files in a fixed order with a fixed time, but PyInstaller's output is not byte-for-byte the same in every build, so a rebuild can have another checksum. `build`, `dist` and `.venv-build` are ignored by Git.

**Check it:** `py -3.12 scripts\smoke_package.py` extracts the newest ZIP in `dist` to a temporary folder with spaces and non-ASCII characters, and runs it with no Python on its PATH and its own `LOCALAPPDATA`: a health check, a session through the startup link, a project and an event in a time zone, no connection outside the computer, a second copy refused, Quit, and the data still there after the program folder is replaced. Then follow `packaging/CHECKLIST.md` as a standard (non-administrator) Windows user without Python.

The program is not signed. Its version is `__version__` in `launch_control/__init__.py`.

**Release:** [RELEASE.md](RELEASE.md) gives the steps, from the release commit to a draft GitHub release, and the evidence each one records. `scripts\release.py --private-words FILE` checks a release before it is published.

## Code layout
`app.py` is only the entry point that `start.bat` runs. The application is the `launch_control` package (D-030):
- `api/`: the FastAPI application (`api/app.py`: request guard and error handlers) and one router per area (projects, tasks, gates, budget, imports, backups, project files, system).
- `services/`: business rules (tasks, gates, projects, importer, backups, session), independent of HTTP.
- `pagination.py`: cursor pagination for every list; `schemas.py` (request models) and `responses.py` (response models) define the API contract. `docs/openapi.json` is generated from them: after changing a route or model, run `.venv\Scripts\python.exe scripts\export_openapi.py` (a test fails if you forget).
- `repository.py`: database connections, the restore gate and generic row helpers; `migrations.py`: the migration runner.
- `templates/`: the projects that **New project** can start from (LC-19a, D-072).
- `frontend/`: the React and TypeScript sources of the UI. `static/` holds the compiled files that the server sends; do not edit them by hand (see "Changing the UI").
- `state.py`: shared runtime state (data folder, port and origin, per-run secrets); other modules use it as `state.NAME`. Also `errors.py`, `logs.py` and `launcher.py`.

## Tests
Install the locked development dependencies into the same virtual environment, then run the suite:

```
.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.lock
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

**Accessibility.** `tests/test_accessibility.py` opens every page and the forms on it, and checks contrast, names, headings, zoom and the keyboard (about a minute). A new page needs no new test, but `tests/fixtures/full_project.py` should have data for it.

**Browser tests.** `tests/test_e2e.py` starts the real launcher with a temporary data folder and drives the Microsoft Edge already installed on Windows through Playwright (no browser download). They run with the rest of the suite and take about 30 seconds. They are skipped, with the reason, when Playwright is not installed or Edge cannot start; set `$env:LC_E2E='0'` to skip them, or `$env:LC_E2E_HEADED='1'` to watch them. To run only these: `.venv\Scripts\python.exe -m unittest discover -s tests -p test_e2e.py -v`.

The suite uses a synthetic Phase I fixture (`tests/fixtures/synthetic_phase1.py`) and needs no private data. Tests marked "expected failure" encode known defects from `docs/reviews/`; when a fix lands, the run reports an unexpected success until the marker is removed. Optionally, set `$env:LC_PHASE1_ZIP='C:\path\to\private\Phase_I.zip'` to also run the import against a real archive kept outside the repository.

**Performance.** `.venv\Scripts\python.exe scripts\measure_performance.py` makes synthetic projects in a temporary folder (10 with 10,000 tasks each, one of them with 50,000 feedback reports), starts the real launcher, and measures the Overview after a start, every page and every list. It takes about five minutes, on an otherwise idle computer; `--quick` uses a tenth of the data. The latest figures are in `docs/STATUS.md`. `tests/test_performance.py` checks without a clock that no list needs four times the work for twice the data.

**Security and offline.** `tests/test_security.py` checks that nothing is loaded from elsewhere, no other site is answered, and the app's code starts no program and opens no connection except in the launcher. The server of the browser tests runs without network (`tests/offline_guard.py`), and every browser test fails if a page asks for anything outside the app's own address.

**No private data in a package.** `.venv\Scripts\python.exe scripts\check_package.py --private-words C:\path\outside\the\repository\private-words.txt` reads the files a package is made from (or a built package, given as a folder) and refuses data files, tokens, paths into a user's folder, the name of your account, and every word in your list (one per line: a game, a company, people). Keep that list outside the repository. `--without-private-words` runs only the generic checks; the test suite does that on every run.

**Dependency check** (not part of the suite; it sends package names and versions to public advisory databases): `uvx pip-audit -r requirements.lock --require-hashes --disable-pip` (and the same for `requirements-dev.lock`), and `npm audit` in `frontend`.

Windows startup smoke checklist: `.venv\Scripts\python.exe scripts\smoke_windows.py` copies the working tree into a temporary folder whose path has spaces and non-ASCII characters, then runs start.bat through five cases: offline first run, recovery, offline second run, pinned port in use, and a second instance. It needs internet access for the recovery install and does not touch the repository's `.venv` or your data folder.

Dependencies: `requirements.txt` and `requirements-dev.txt` list direct pins; `requirements.lock` (installed by start.bat with `--require-hashes`) and `requirements-dev.lock` are hashed, cross-platform locks generated with `uv pip compile <file> --universal --python-version 3.11 --generate-hashes`. Python is formatted with `uvx ruff@0.14.10 format --line-length 120` (ruff is a tool, not a project dependency).

**Licences.** [DEPENDENCIES.md](DEPENDENCIES.md) lists every package of the locks with its version and licence, and `tests/test_licences.py` fails when a lock and that list differ. After changing a lock, update the list; a package that is not under a permissive licence needs a decision first. The notices of the Python runtime's own libraries are in `packaging/licenses`, which the package build copies.

CI: `.github/workflows/ci.yml` runs the format check, ruff's pyflakes rules (`--select F`), the type check, a rebuild of the UI and the full suite, including the browser tests, on a Windows runner for every push and pull request (D-026). To run the same checks locally: `uvx ruff@0.14.10 format --check --line-length 120 .` and `uvx ruff@0.14.10 check --select F .`, and for types (settings in `mypy.ini`; it needs the full path) `uvx mypy@2.4.1 --python-executable "$PWD\.venv\Scripts\python.exe"`.

## Changing the UI
Running Launch Control needs only Python. Changing the UI also needs Node 24. In the `frontend` folder:

```
npm ci --ignore-scripts
npm run build
```

`npm run build` checks the types and writes `static/`. Commit `static/` together with the sources: CI builds it again and fails if it differs. After an API change, run `scripts\export_openapi.py`, then `scripts\generate_api_types.py`, then build.

## Scope and deviations
Launch Control 0.1.0 is a pre-release: not yet published, and Windows only. The UI uses the proposed React and TypeScript (D-035); its compiled files are included, so running the app needs no frontend build chain. FastAPI plus Python sqlite3 replace the proposed SQLAlchemy/Alembic. The schema is managed by forward-only numbered SQL migrations in `migrations/` (keyed on SQLite `user_version`). `0001_initial.sql` is the Phase II reference schema as shipped; `docs/spec/schema.sql` remains reference documentation only. Licensed under the MIT License ([LICENSE](../LICENSE)); the licences of its dependencies are in [DEPENDENCIES.md](DEPENDENCIES.md). No cloud, AI, telemetry or remote assets. See [STATUS.md](STATUS.md) for exact gaps and next steps.
