"""Prepare the local virtual environment for start.bat (standard library only).

Run with the virtual environment's interpreter when .venv exists, otherwise with a
supported base interpreter (start.bat prefers Python 3.12, then 3.11).

The install is recorded by a sentinel file written only after `pip install
--require-hashes -r requirements.lock` succeeds and the packages import. A missing
or stale sentinel (different lock hash or Python version) triggers a reinstall
into the existing environment, so an interrupted or offline first run recovers on
the next start without deleting anything. A matching sentinel means no network.

Exit codes: 0 ready, 1 install failed, 2 unsupported Python.
"""

import datetime
import hashlib
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
LOCK = ROOT / "requirements.lock"
SENTINEL_NAME = "launch-control-install.json"
SUPPORTED = ((3, 11), (3, 12))
IMPORT_CHECK = "import fastapi, uvicorn"


def say(msg):
    print(f"[Launch Control setup] {msg}", flush=True)


def venv_python(venv):
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def lock_digest(lock):
    return hashlib.sha256(lock.read_bytes()).hexdigest()


def read_sentinel(venv):
    try:
        return json.loads((venv / SENTINEL_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def python_version(py, run):
    r = run([str(py), "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def needs_install(sentinel, digest, version):
    """True unless the sentinel records this exact lock and the same major.minor Python."""
    if not isinstance(sentinel, dict):
        return True
    recorded = str(sentinel.get("python", ""))
    return sentinel.get("lock_sha256") != digest or recorded.split(".")[:2] != version.split(".")[:2]


def write_sentinel(venv, digest, version):
    tmp = venv / (SENTINEL_NAME + ".tmp")
    data = {
        "lock_sha256": digest,
        "python": version,
        "installed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    }
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, venv / SENTINEL_NAME)


def ensure(root=ROOT, run=subprocess.run, base_version=None, executable=None):
    """Create or repair the environment. Returns an exit code."""
    venv = root / ".venv"
    lock = root / "requirements.lock"
    py = venv_python(venv)
    base_version = base_version or sys.version_info[:2]
    executable = executable or sys.executable

    if not py.exists():
        if tuple(base_version) not in SUPPORTED:
            found = ".".join(map(str, base_version))
            say(f"Python {found} is not supported for a new install. Install Python 3.12 or 3.11 from python.org.")
            return 2
        say("Creating the virtual environment (.venv) ...")
        if run([executable, "-m", "venv", str(venv)]).returncode != 0 or not py.exists():
            say("Could not create .venv. See README.md, 'If startup fails'.")
            return 1

    version = python_version(py, run)
    if version is None:
        say("The .venv interpreter does not run. Rename or delete the .venv folder, then start again.")
        return 1
    if tuple(int(x) for x in version.split(".")[:2]) not in SUPPORTED:
        say(f"Warning: .venv uses Python {version}; supported versions are 3.11 and 3.12.")

    digest = lock_digest(lock)
    if not needs_install(read_sentinel(venv), digest, version):
        return 0

    # Remove any stale sentinel first, so a failed install can never look complete.
    (venv / SENTINEL_NAME).unlink(missing_ok=True)
    say("Installing locked dependencies (internet required the first time) ...")
    cmd = [
        str(py),
        "-m",
        "pip",
        "install",
        "--require-hashes",
        "--disable-pip-version-check",
        "--no-input",
        "-r",
        str(lock),
    ]
    if run(cmd).returncode != 0:
        say("Dependency install failed. Check your internet connection and run start.bat again.")
        say("Nothing needs deleting: the next start retries the install.")
        return 1
    if run([str(py), "-c", IMPORT_CHECK]).returncode != 0:
        say("Dependencies installed but do not import. Run start.bat again; see README.md if it persists.")
        return 1
    write_sentinel(venv, digest, version)
    say("Dependencies ready.")
    return 0


if __name__ == "__main__":
    sys.exit(ensure())
