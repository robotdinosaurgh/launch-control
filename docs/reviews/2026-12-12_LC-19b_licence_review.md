# LC-19b licence review (2026-12-12)

**Scope:** everything Launch Control ships, from source (`start.bat`) or in the Windows package, and everything used to build and test it: the three Python locks, `frontend/package-lock.json`, the Python runtime of the package (Python 3.12.16 from python-build-standalone, build 20261201, installed by uv) and PyInstaller 6.22.3. The list that came of it is [DEPENDENCIES.md](../DEPENDENCIES.md).

**Not legal advice.** This review checks that every part's licence allows shipping it in an MIT-licensed program and that its notice goes with it. It was done by the builder (Claude) and decided by the owner where a choice was needed.

## Method

1. The licence of every installed Python package, from its metadata (`License-Expression`, classifiers or `License`) in `.venv` and `.venv-build`; licence files from each `.dist-info`.
2. The licence of every npm package, from `package-lock.json`; what is compiled into the UI, from `static/licenses.md`, which the UI build writes.
3. The built package of 2026-12-11/12 (`build\dist\LaunchControl`): its DLLs and extension modules, version strings in them, and PyInstaller's analysis (`build\work\LaunchControl\Analysis-00.toc` and its cross-reference) for which installed packages ended up in the program.
4. The versions of the runtime's C libraries from Python itself (`ssl.OPENSSL_VERSION`, `sqlite3.sqlite_version`, `zlib.ZLIB_RUNTIME_VERSION`, `pyexpat.EXPAT_VERSION`, `decimal.__libmpdec_version__`), the build path inside `libffi-8.dll`, and python-build-standalone's `pythonbuild/downloads.json` (its pins and licences).
5. The upstream licence texts of those versions (owner-approved downloads from raw.githubusercontent.com), read before they were committed to `packaging/licenses`.

## Findings

1. **Seven C libraries in the package had no notice.** The package's `licenses\README.txt` said that Python's `LICENSE.txt` "also covers the libraries Python is built with". That holds for python.org's Windows installer, but python-build-standalone's `LICENSE.txt` covers only Python, bzip2, Tcl/Tk and the Microsoft runtime. Missing: OpenSSL 3.5.10 (Apache-2.0), libffi 3.8.2 (MIT), SQLite 3.54.1 (public domain), zlib 1.4 (Zlib), Expat 2.9.0 (MIT), liblzma (0BSD) and libmpdec 2.5.1 (BSD-2-Clause). MIT, Zlib, BSD-2-Clause and Apache-2.0 all require the notice with a binary. **Fixed:** the upstream texts are in `packaging/licenses`, the build copies them to `licenses\runtime`, and the README names each library with its version, licence and notice.
2. **setuptools and packaging were in the program without their licences.** PyInstaller's analysis took 127 modules of setuptools (with its vendored packages), 16 of packaging and `_distutils_hack` from `.venv-build`, and added a run-time hook for setuptools. Nothing in Launch Control imports them; the app runs from `.venv`, where neither is installed. Their licences (MIT; Apache-2.0 OR BSD-2-Clause) were not in `licenses\`, because the build copied only the packages of `requirements.lock`. **Fixed:** the spec excludes them, and the build now stops when the program contains a package that `requirements.lock` does not name (`check_bundled`), or a DLL whose licence it does not know (`runtime_libraries`).
3. **No licence for Launch Control itself.** **Fixed** (owner): MIT, `LICENSE` and `NOTICE`, both shipped in the package as `LICENSE.txt` and `NOTICE.txt`.

## Compatibility with MIT

- **Shipped:** MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, PSF-2.0, Zlib, 0BSD, bzip2-1.0.6, public domain. All permissive: each needs its notice kept, nothing more.
- **Apache-2.0** (opentelemetry-api, tzdata, OpenSSL, PyInstaller's run-time hooks, temporal-spec): needs the licence text and any NOTICE file. None of these packages has a NOTICE file (checked in each `.dist-info`); OpenSSL 3 has none either. Launch Control does not change their files.
- **PyInstaller bootloader** (GPL-2.0-or-later WITH Bootloader-exception): the exception allows the combined program under any licence. Its notice (`COPYING.txt`) is shipped.
- **Microsoft C runtime** (`vcruntime140*.dll`, `ucrtbase.dll`, `api-ms-win-*.dll`): Microsoft Distributable Code that comes with Python. Python's `LICENSE.txt` ("Additional Conditions for this Windows binary build") says that redistribution complies if the Microsoft notices are not altered, Microsoft's trademarks are not used in the program's name, it runs on Windows only, and it is not malicious. All four hold.
- **Not shipped:** certifi and lightningcss (MPL-2.0), PyInstaller and pyinstaller-hooks-contrib (GPL-2.0-or-later). Used to test or build; their files are not in the program or the UI.

## Owner decisions (2026-12-12)

- Launch Control's licence: **MIT** (as the spec proposed).
- Copyright holder: **Robot Dinosaur Digital LLC**, for now. To be revisited once development is complete.
- Security reports: **GitHub private vulnerability reporting** (no address published). It has to be turned on in the repository's settings.
- Contributions: **issues only** for now; pull requests are not accepted.

## Residual

- The liblzma version is not readable from `_lzma.pyd`. python-build-standalone pins XZ Utils 5.8.5 (0BSD since 5.6.0); the notice shipped is `COPYING.0BSD` of 5.8.1, the same text. If a future runtime brings XZ Utils older than 5.6, its licence is the public domain, still permissive.
- `python-incorporated-software.txt` is CPython 3.12.16's own list of incorporated software (Mersenne Twister, SipHash, dtoa, libmpdec and others). CPython calls it "incomplete, but growing".
- The UI's notices are written by the UI build, from the packages that are compiled in; the two type-only packages are not in it, as nothing of them is shipped.
- The names "Launch Control" and "Robot Dinosaur" are not cleared (spec §1). The NOTICE says the name is a working name and grants no trademark right.
- A package rebuilt after this review was checked with `--without-private-words` only; the owner's private words are run at LC-19c.
