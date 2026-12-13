# Dependencies and their licences

Every package Launch Control uses, where it ends up, and its licence. Reviewed for LC-19b on 2026-12-12; the review is [reviews/2026-12-12_LC-19b_licence_review.md](reviews/2026-12-12_LC-19b_licence_review.md). `tests/test_licences.py` fails when a lock file names a package or version that this list does not.

Launch Control itself is under the [MIT License](../LICENSE). Nothing below restricts that: every part that is shipped is under a permissive licence, and the only copyleft parts are PyInstaller's bootloader (with an exception for programs of any licence) and tools that are never shipped.

## Shipped in the Windows package

### Python runtime

The package contains the Python that builds it. These are the versions of the build of 2026-12-11/12, Python 3.12.16 from python-build-standalone (installed by uv); `scripts/build_windows.py` writes the versions of each build into the package's `licenses\README.txt`, and stops on a DLL that is not known.

| Part | Version | Licence | In the package |
|---|---|---|---|
| Python | 3.12.16 | PSF-2.0 | `python312.dll`, `_internal\*.pyd`, standard library; notice `licenses\python\LICENSE.txt`, and `licenses\runtime\python-incorporated-software.txt` for the code Python incorporates |
| OpenSSL | 3.5.10 | Apache-2.0 | `libcrypto-3-x64.dll`, `libssl-3-x64.dll` |
| SQLite | 3.54.1 | public domain | `sqlite3.dll` |
| libffi | 3.8.2 | MIT | `libffi-8.dll` |
| zlib | 1.4 | Zlib | built into `python312.dll` |
| liblzma (XZ Utils) | 5.8 | 0BSD | built into `_lzma.pyd` |
| Expat | 2.9.0 | MIT | built into `pyexpat.pyd` |
| libmpdec | 2.5.1 | BSD-2-Clause | built into `_decimal.pyd` |
| bzip2 | 1.0.8 | bzip2-1.0.6 | built into `_bz2.pyd`; notice in Python's `LICENSE.txt` |
| Microsoft C runtime | (with Python) | Microsoft Distributable Code | `vcruntime140*.dll`, `ucrtbase.dll`, `api-ms-win-*.dll`; terms in the "Additional Conditions" of Python's `LICENSE.txt` |

The notices of OpenSSL, SQLite, libffi, zlib, liblzma and Expat are the upstream texts of those versions, in [packaging/licenses](../packaging/licenses); the build copies them to `licenses\runtime`. Tcl/Tk is not in the package (`tkinter` is excluded).

### PyInstaller

| Part | Version | Licence | In the package |
|---|---|---|---|
| PyInstaller bootloader and loader | 6.22.3 | GPL-2.0-or-later WITH Bootloader-exception | `LaunchControl.exe`; notice `licenses\pyinstaller-6.22.3\COPYING.txt` |
| PyInstaller run-time hooks | 6.22.3 | Apache-2.0 | inside `LaunchControl.exe` (`pyi_rth_inspect`, `pyi_rth_pkgutil`, `pyi_rth_multiprocessing`) |

### Python packages

`requirements.lock`: installed by `start.bat` and bundled into the Windows package. Each one's licence files are in the package's `licenses\<name>-<version>` folder.

| Package | Version | Licence |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| fastapi | 0.166.0 | MIT |
| h11 | 0.16.0 | MIT |
| idna | 3.21 | BSD-3-Clause |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| pydantic | 2.14.4 | MIT |
| pydantic-core | 2.50.5 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-extensions | 4.16.0 | PSF-2.0 |
| typing-inspection | 0.4.5 | MIT |
| tzdata | 2026.6 | Apache-2.0 |
| uvicorn | 0.48.0 | BSD-3-Clause |

### User interface packages

`frontend/package-lock.json`, compiled into `static/app.js` and `static/calendar.js`. Their notices are in [static/licenses.md](../static/licenses.md), which the UI build writes.

| Package | Version | Licence |
|---|---|---|
| @full-ui/headless-calendar | 7.1.5 | MIT |
| @fullcalendar/react | 7.1.5 | MIT |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| scheduler | 0.28.0 | MIT |
| temporal-polyfill | 1.0.9 | MIT |
| temporal-utils | 1.0.5 | MIT |

Installed with them, but only type declarations, so nothing of them is in the compiled files:

| Package | Version | Licence |
|---|---|---|
| @fullcalendar/core | 7.1.5 | MIT |
| temporal-spec | 1.0.1 | Apache-2.0 |

## Used only to build or test (never shipped)

### Windows package build

`requirements-build.lock`, installed into `.venv-build` by `scripts/build_windows.py`. The spec excludes setuptools and packaging from the program.

| Package | Version | Licence |
|---|---|---|
| altgraph | 0.17.5 | MIT |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pefile | 2024.8.26 | MIT |
| pyinstaller | 6.22.3 | GPL-2.0-or-later WITH Bootloader-exception |
| pyinstaller-hooks-contrib | 2026.11 | GPL-2.0-or-later; run-time hooks Apache-2.0 (none of them is in the program) |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause |
| setuptools | 84.2.1 | MIT |

### Tests

`requirements-dev.lock`: the packages of `requirements.lock`, and these.

| Package | Version | Licence |
|---|---|---|
| certifi | 2026.11.20 | MPL-2.0 |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |
| httpcore | 1.0.9 | BSD-3-Clause |
| httpx | 0.29.0 | BSD-3-Clause |
| playwright | 1.65.3 | Apache-2.0 |

The browser tests drive the Microsoft Edge installed with Windows; Playwright downloads no browser.

### User interface build

The `devDependencies` of `frontend/package.json` and what they install. A name ending in `*` is one package per platform, of which npm installs only this computer's.

| Package | Version | Licence |
|---|---|---|
| @oxc-project/types | 0.161.0 | MIT |
| @rolldown/binding-* | 1.4.0 | MIT |
| @rolldown/pluginutils | 1.1.2 | MIT |
| @types/react | 19.3.3 | MIT |
| @types/react-dom | 19.3.0 | MIT |
| @typescript/typescript-* | 7.0.2 | Apache-2.0 |
| @vitejs/plugin-react | 6.3.1 | MIT |
| csstype | 3.2.4 | MIT |
| detect-libc | 2.1.2 | Apache-2.0 |
| fdir | 6.5.0 | MIT |
| fsevents | 2.3.3 | MIT |
| lightningcss | 1.33.0 | MPL-2.0 |
| lightningcss-* | 1.33.0 | MPL-2.0 |
| nanoid | 3.3.20 | MIT |
| napi-windows-process-start-time | 0.1.0 | MIT |
| picocolors | 1.1.1 | ISC |
| picomatch | 4.0.7 | MIT |
| postcss | 8.5.34 | MIT |
| rolldown | 1.4.0 | MIT |
| source-map-js | 1.3.0 | BSD-3-Clause |
| tinyglobby | 0.2.17 | MIT |
| typescript | 7.0.2 | Apache-2.0 |
| vite | 8.4.2 | MIT |

### Tools run with uvx

Not dependencies of the project, and not in any lock: ruff 0.14.10 (format and pyflakes rules), mypy 2.4.1 (types), pip-audit 2.10.1 (vulnerabilities). See [DEVELOPMENT.md](DEVELOPMENT.md).

## Copyleft, and why it does not reach Launch Control

- **PyInstaller** (GPL-2.0-or-later): its bootloader is in `LaunchControl.exe` under an exception that allows programs of any licence; its run-time hooks are Apache-2.0. The rest of PyInstaller only builds the package and is not in it.
- **certifi** and **lightningcss** (MPL-2.0, file-level copyleft): a test dependency and a build tool. Neither is shipped or changed.

## Updating this list

After changing a lock file, add, change or remove its rows here; `tests/test_licences.py` names what is missing or out of date. A new package's licence must be permissive, or a decision in [DECISIONS.md](DECISIONS.md) says why it is acceptable. If a new DLL appears in the package, `scripts/build_windows.py` stops until `RUNTIME_DLLS` names it and its notice is in `packaging/licenses`.
