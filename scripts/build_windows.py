"""Build the Windows package (LC-18d, D-071). Standard library only.

Usage, from the repository root, with the Python 3.12 (or 3.11) that the package is to contain:
    python scripts\\build_windows.py --private-words FILE
    python scripts\\build_windows.py --without-private-words

1. .venv-build gets the hashed locks requirements.lock and requirements-build.lock (PyInstaller); it is made again
   only when a lock changes. This step needs the package index; the rest works offline.
2. PyInstaller builds build\\dist\\LaunchControl from packaging\\LaunchControl.spec.
3. README.txt, LICENSE.txt, NOTICE.txt, BUILD.txt (the version and the Git commit it was built from) and the licences
   of everything bundled (licenses\\) are added to the folder.
   The build stops if the program has a package that requirements.lock does not name, or a DLL whose licence is not
   known (RUNTIME_DLLS): either would ship without its notice.
4. scripts\\check_package.py reads the folder: no data files, tokens, user paths or private words.
5. dist\\LaunchControl-<version>-windows-x64.zip (one top folder, LaunchControl) and its .sha256 are written.

The private words come from a file outside the repository (D-070); one of the two options is required, so a
forgotten list is never a silent pass.
"""

import argparse
import ast
import decimal
import email.parser
import hashlib
import json
import pathlib
import pyexpat
import re
import shutil
import sqlite3
import ssl
import subprocess
import sys
import zipfile
import zlib

REPO = pathlib.Path(__file__).resolve().parents[1]
BUILD = REPO / "build"
DIST = REPO / "dist"
VENV = REPO / ".venv-build"
LOCKS = ("requirements.lock", "requirements-build.lock")
NAME = "LaunchControl"
LICENSE_FILE = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", re.IGNORECASE)
RUNTIME_NOTICES = REPO / "packaging" / "licenses"  # copied to licenses\\runtime
# Each DLL of the Python runtime: its library, licence and notice (in licenses\\). A DLL that matches none stops the
# build. The Microsoft runtime is covered by the "Additional Conditions" in Python's LICENSE.txt.
RUNTIME_DLLS = (
    (r"python3\d*\.dll", "Python", "PSF-2.0", "python\\LICENSE.txt"),
    (r"lib(crypto|ssl)-3(-x64)?\.dll", "OpenSSL", "Apache-2.0", "runtime\\openssl-LICENSE.txt"),
    (r"libffi-\d+\.dll", "libffi", "MIT", "runtime\\libffi-LICENSE.txt"),
    (r"sqlite3\.dll", "SQLite", "public domain", "runtime\\sqlite-public-domain.txt"),
    (
        r"(vcruntime140(_1)?|ucrtbase|api-ms-win-[a-z0-9-]+)\.dll",
        "Microsoft C runtime",
        "Microsoft Distributable Code",
        "python\\LICENSE.txt, Additional Conditions",
    ),
)
# Libraries built into Python's own files rather than into a DLL of their own.
BUILT_IN = (
    ("zlib", "python3*.dll", "Zlib", "runtime\\zlib-LICENSE.txt"),
    ("liblzma (XZ Utils)", "_lzma.pyd", "0BSD", "runtime\\liblzma-COPYING.0BSD.txt"),
    ("Expat", "pyexpat.pyd", "MIT", "runtime\\expat-COPYING.txt"),
    ("libmpdec", "_decimal.pyd", "BSD-2-Clause", "runtime\\python-incorporated-software.txt"),
    ("bzip2", "_bz2.pyd", "bzip2-1.0.6", "python\\LICENSE.txt"),
)
# Fixed time for every entry, so the same files make the same ZIP.
ZIP_TIME = (2026, 1, 1, 0, 0, 0)


class BuildError(Exception):
    pass


def version(repo=REPO):
    text = (repo / "launch_control" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "(\d+)\.(\d+)\.(\d+)"$', text, re.MULTILINE)
    if not match:
        raise BuildError("launch_control/__init__.py has no __version__ of the form X.Y.Z.")
    return ".".join(match.groups())


def version_info(ver):
    """The version resource of LaunchControl.exe, in PyInstaller's format (shown under Properties > Details)."""
    parts = tuple(int(p) for p in ver.split(".")) + (0,)
    strings = {
        "FileDescription": "Launch Control",
        "FileVersion": ver,
        "InternalName": NAME,
        "OriginalFilename": f"{NAME}.exe",
        "ProductName": "Launch Control",
        "ProductVersion": ver,
    }
    items = ",\n".join(f"          StringStruct({k!r}, {v!r})" for k, v in strings.items())
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
{items}
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_names(lock_text):
    """Package names pinned in a hashed lock ("name==version \\")."""
    return [normalize(m.group(1)) for m in re.finditer(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==", lock_text, re.MULTILINE)]


def licence_of(metadata):
    if metadata.get("License-Expression"):
        return metadata["License-Expression"]
    classifiers = [
        c.split("::")[-1].strip() for c in metadata.get_all("Classifier") or [] if c.startswith("License ::")
    ]
    if classifiers:
        return "; ".join(classifiers)
    first = (metadata.get("License") or "").strip().splitlines()
    return first[0][:80] if first else "not stated"


def collect_notices(site_packages, names, dest):
    """Copy the licence files of each named, installed package into dest/<name>-<version>/.

    Returns [(name, version, licence)]. A named package that is not installed, or has no licence file, stops the
    build: a package must not ship code without its notice."""
    found = {}
    for info in sorted(pathlib.Path(site_packages).glob("*.dist-info")):
        metadata = email.parser.Parser().parsestr((info / "METADATA").read_text(encoding="utf-8"))
        name = normalize(metadata["Name"])
        if name in names:
            found[name] = (info, metadata)
    missing = sorted(set(names) - set(found))
    if missing:
        raise BuildError(f"Not installed in {site_packages}: {', '.join(missing)}")
    inventory = []
    for name in sorted(found):
        info, metadata = found[name]
        files = [p for p in sorted(info.rglob("*")) if p.is_file() and LICENSE_FILE.match(p.name)]
        if not files:
            raise BuildError(f"{metadata['Name']} {metadata['Version']} has no licence file in {info.name}.")
        target = pathlib.Path(dest) / f"{name}-{metadata['Version']}"
        target.mkdir(parents=True, exist_ok=True)
        for path in files:
            shutil.copyfile(path, target / path.name)
        inventory.append((metadata["Name"], metadata["Version"], licence_of(metadata)))
    return inventory


def runtime_versions():
    """Versions of the libraries in this Python, the one the package contains."""
    openssl = ssl.OPENSSL_VERSION.split()[1]
    if not openssl.startswith("3."):
        raise BuildError(f"OpenSSL {openssl}: the notice in packaging\\licenses is Apache-2.0, OpenSSL 3's licence.")
    return {
        "Python": sys.version.split()[0],
        "OpenSSL": openssl,
        "SQLite": sqlite3.sqlite_version,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
        "Expat": pyexpat.EXPAT_VERSION.removeprefix("expat_"),
        "libmpdec": decimal.__libmpdec_version__,
    }


def runtime_libraries(dll_names):
    """[(library, licence, notice, [dll names])] for the DLLs in _internal; an unknown DLL stops the build."""
    found = {}
    for dll in sorted(dll_names, key=str.lower):
        entry = next((e for e in RUNTIME_DLLS if re.fullmatch(e[0], dll, re.IGNORECASE)), None)
        if entry is None:
            raise BuildError(f"{dll}: a DLL whose licence is not known. Add it to RUNTIME_DLLS with its notice.")
        found.setdefault(entry[1:], []).append(dll)
    return [(*key, dlls) for key, dlls in found.items()]


def toc_entries(value):
    """The (name, source path, kind) entries anywhere in a PyInstaller TOC."""
    if isinstance(value, (list, tuple)):
        if len(value) == 3 and all(isinstance(v, str) for v in value) and value[2].isupper():
            yield value
        else:
            for item in value:
                yield from toc_entries(item)


def bundled_distributions(toc_path, site_packages):
    """The installed distributions that PyInstaller's analysis put into the program, by their files' top folder."""
    site_packages = pathlib.Path(site_packages).resolve()
    owner = {}
    for info in site_packages.glob("*.dist-info"):
        name = normalize(email.parser.Parser().parsestr((info / "METADATA").read_text(encoding="utf-8"))["Name"])
        owner[info.name] = name  # its metadata, which some packages read at run time
        for line in (info / "RECORD").read_text(encoding="utf-8").splitlines():
            top = line.split(",")[0].replace("\\", "/").split("/")[0]
            if top and not top.endswith(".dist-info") and top != "..":
                owner.setdefault(top, name)
    bundled = set()
    for _name, source, _kind in toc_entries(ast.literal_eval(pathlib.Path(toc_path).read_text(encoding="utf-8"))):
        try:
            top = pathlib.Path(source).resolve().relative_to(site_packages).parts[0]
        except (ValueError, IndexError):
            continue  # the standard library, the app, or a file of the build
        if top not in owner:
            raise BuildError(f"{top} in the program belongs to no installed package; its licence is not known.")
        bundled.add(owner[top])
    return bundled


def check_bundled(bundled, licensed):
    """Every package in the program has its notice: requirements.lock names it, or it is PyInstaller's loader."""
    extra = sorted(set(bundled) - set(licensed) - {"pyinstaller"})
    if extra:
        raise BuildError(
            f"The program contains {', '.join(extra)}, which requirements.lock does not name, so its licence would"
            " be missing. Exclude it in packaging\\LaunchControl.spec, or add it to the lock."
        )


def source_state(repo=REPO):
    """(commit, modified) of the source the package is built from. `modified` is true when a tracked file differs
    from the commit or an untracked file is not ignored: such a file can reach the package. (None, True) without Git.
    """
    try:
        commit = git(repo, "rev-parse", "--verify", "HEAD")
        changes = git(repo, "status", "--porcelain", "--untracked-files=normal")
    except (OSError, subprocess.CalledProcessError):
        return None, True
    return commit, bool(changes)


def git(repo, *args):
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def build_text(ver, commit, modified):
    """BUILD.txt: what the package was built from (LC-19c, D-074). scripts\\release.py reads it back."""
    tree = "modified (not a release build)" if modified else "clean"
    return f"Launch Control {ver}\nSource commit: {commit or 'unknown'}\nSource tree: {tree}\n"


def read_build_text(text):
    """{'version', 'commit', 'clean'} from BUILD.txt; raises ValueError if it is not one."""
    lines = text.splitlines()
    match = [
        re.fullmatch(r"Launch Control (\d+\.\d+\.\d+)", lines[0]) if len(lines) > 0 else None,
        re.fullmatch(r"Source commit: ([0-9a-f]{40}|unknown)", lines[1]) if len(lines) > 1 else None,
        re.fullmatch(r"Source tree: (clean|modified \(not a release build\))", lines[2]) if len(lines) > 2 else None,
    ]
    if not all(match) or len(lines) != 3:
        raise ValueError("BUILD.txt is not of the form the build writes")
    commit = match[1].group(1)
    return {
        "version": match[0].group(1),
        "commit": None if commit == "unknown" else commit,
        "clean": match[2].group(1) == "clean",
    }


def inventory_text(ver, versions, packages, libraries):
    v = versions.get
    lines = [
        f"Launch Control {ver}: what this package contains, and the licence of each part",
        "",
        "Launch Control's own code (in LaunchControl.exe) and its compiled user interface (_internal\\static): MIT,",
        "see LICENSE.txt and NOTICE.txt beside LaunchControl.exe. The licences of the user interface's packages are",
        "in _internal\\static\\licenses.md.",
        "",
        f"Python {v('Python')}: PSF-2.0, python\\LICENSE.txt. The software Python incorporates, with its licences:",
        "runtime\\python-incorporated-software.txt.",
        "",
        "Libraries of the Python runtime in _internal:",
    ]
    for library, licence, notice, dlls in libraries:
        version = f" {v(library)}" if v(library) and library != "Python" else ""
        lines.append(f"  {library}{version}: {licence}, {notice}")
        lines += [f"      {dll}" for dll in dlls]
    lines += ["", "Built into Python's own files:"]
    for library, where, licence, notice in BUILT_IN:
        version = f" {v(library.split()[0])}" if v(library.split()[0]) else ""
        lines.append(f"  {library}{version} ({where}): {licence}, {notice}")
    lines += ["", "Python packages (licence files in the folder of each):"]
    lines += [f"  {name} {version}: {licence}" for name, version, licence in packages]
    lines += [
        "",
        "LaunchControl.exe starts the program with PyInstaller's bootloader (GPL-2.0-or-later with an exception that",
        "allows programs of any licence to use it); PyInstaller's run-time hooks in it are Apache-2.0 (pyinstaller",
        "folder; the text of Apache-2.0 is also in runtime\\openssl-LICENSE.txt).",
        "",
        "The full list, with the packages used only to build and test Launch Control, is docs/DEPENDENCIES.md in the",
        "source repository.",
    ]
    return "\n".join(lines) + "\n"


def write_zip(folder, zip_path, top=NAME):
    """Every file under folder, as top/<relative path>, in sorted order with a fixed time."""
    folder = pathlib.Path(folder)
    files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: p.relative_to(folder).as_posix())
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            entry = zipfile.ZipInfo(f"{top}/{path.relative_to(folder).as_posix()}", ZIP_TIME)
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o644 << 16
            archive.writestr(entry, path.read_bytes())
    return len(files)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def run(args, **kwargs):
    print("+", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True, cwd=REPO, **kwargs)


def build_venv():
    """.venv-build with both locks, made again when a lock or the interpreter changes."""
    stamp = VENV / "launch-control-build.json"
    wanted = {
        "python": sys.version,
        "locks": {name: sha256_file(REPO / name) for name in LOCKS},
    }
    if stamp.exists() and json.loads(stamp.read_text(encoding="utf-8")) == wanted:
        return VENV / "Scripts" / "python.exe"
    if VENV.exists():
        shutil.rmtree(VENV)
    run([sys.executable, "-m", "venv", VENV])
    python = VENV / "Scripts" / "python.exe"
    locks = [a for name in LOCKS for a in ("-r", REPO / name)]
    run([python, "-m", "pip", "install", "--disable-pip-version-check", "--require-hashes", "--no-deps", *locks])
    stamp.write_text(json.dumps(wanted), encoding="utf-8")
    return python


def build(words_args):
    ver = version()
    if sys.platform != "win32":
        raise BuildError("The Windows package is built on Windows.")
    if sys.version_info[:2] not in ((3, 11), (3, 12)):
        raise BuildError(
            f"Python 3.12 or 3.11 is needed (the versions the tests run on), not {sys.version.split()[0]}."
        )
    commit, modified = source_state()
    if modified:
        print(
            f"Note: the source is {'not in Git' if commit is None else 'modified'}; BUILD.txt says so, and this "
            "package cannot be released.",
            flush=True,
        )
    python = build_venv()
    BUILD.mkdir(exist_ok=True)
    (BUILD / "version_info.txt").write_text(version_info(ver), encoding="utf-8")
    run(
        [python, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN"]
        + ["--distpath", BUILD / "dist", "--workpath", BUILD / "work", REPO / "packaging" / f"{NAME}.spec"]
    )
    folder = BUILD / "dist" / NAME
    shutil.copyfile(REPO / "packaging" / "README.txt", folder / "README.txt")
    shutil.copyfile(REPO / "LICENSE", folder / "LICENSE.txt")
    shutil.copyfile(REPO / "NOTICE", folder / "NOTICE.txt")
    (folder / "BUILD.txt").write_text(build_text(ver, commit, modified), encoding="ascii")
    licenses = folder / "licenses"
    if licenses.exists():
        shutil.rmtree(licenses)
    site_packages = VENV / "Lib" / "site-packages"
    names = locked_names((REPO / "requirements.lock").read_text(encoding="utf-8"))
    check_bundled(bundled_distributions(BUILD / "work" / NAME / "Analysis-00.toc", site_packages), names)
    packages = collect_notices(site_packages, names, licenses)
    collect_notices(site_packages, ["pyinstaller"], licenses)  # the bootloader in LaunchControl.exe
    base = pathlib.Path(sys.base_prefix)
    (licenses / "python").mkdir(parents=True)
    shutil.copyfile(base / "LICENSE.txt", licenses / "python" / "LICENSE.txt")
    shutil.copytree(RUNTIME_NOTICES, licenses / "runtime")
    libraries = runtime_libraries(p.name for p in (folder / "_internal").glob("*.dll"))
    (licenses / "README.txt").write_text(inventory_text(ver, runtime_versions(), packages, libraries), encoding="utf-8")
    run([sys.executable, REPO / "scripts" / "check_package.py", folder, *words_args])
    zip_path = DIST / f"{NAME}-{ver}-windows-x64.zip"
    count = write_zip(folder, zip_path)
    digest = sha256_file(zip_path)
    pathlib.Path(f"{zip_path}.sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="ascii")
    print(f"{zip_path.relative_to(REPO)}: {count} files, {zip_path.stat().st_size:,} bytes, SHA-256 {digest}")
    return zip_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the Windows package of Launch Control.")
    words = parser.add_mutually_exclusive_group(required=True)
    words.add_argument("--private-words", metavar="FILE", help="words that must not be in the package")
    words.add_argument("--without-private-words", action="store_true", help="only the generic checks")
    args = parser.parse_args(argv)
    words_args = ["--private-words", args.private_words] if args.private_words else ["--without-private-words"]
    try:
        build(words_args)
    except (BuildError, subprocess.CalledProcessError, OSError) as e:
        print(f"Build failed: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
