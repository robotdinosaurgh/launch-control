"""Scripted Windows startup smoke checklist for start.bat (GA-1). Standard library only.

Usage (from the repository root, any Python 3.11+):
    python scripts\\smoke_windows.py [--keep]

Copies the working tree (tracked plus untracked, non-ignored files) into a fresh
temporary folder whose path contains spaces and non-ASCII characters, then runs
start.bat there through these scenarios:

  1. First run with the package index unreachable: fails, keeps the partial .venv,
     writes no install sentinel.
  2. Recovery run with the network: installs from requirements.lock, passes the
     health check (--smoke) and stops.
  3. Offline second run (index unreachable): starts without any install step.
  4. LC_PORT pinned to a port another program holds: clear error; that program's
     listener still works.
  5. Second instance on the same data folder: clear "already running" error.

Scenario 2 needs internet access to the Python package index. Everything runs in
the temporary folder; the repository and your real data folder are not touched.
"""

import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
DEAD_INDEX = {
    "PIP_INDEX_URL": "http://127.0.0.1:9/simple",
    "PIP_RETRIES": "0",
    "PIP_TIMEOUT": "3",
    "PIP_NO_CACHE_DIR": "1",
}
SENTINEL = pathlib.Path(".venv") / "launch-control-install.json"


def copy_tree(dest):
    files = (
        subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=REPO, check=True, capture_output=True
        )
        .stdout.decode("utf-8")
        .split("\0")
    )
    for rel in filter(None, files):
        src = REPO / rel
        if src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)


def start_bat(app_dir, data_dir, *args, env=None, timeout=600):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("PIP_", "LC_", "VIRTUAL_ENV"))}
    e["LC_DATA"] = str(data_dir)
    e.update(env or {})
    # ".\start.bat" from the folder: avoids cmd /c quote stripping, and works even when
    # NoDefaultCurrentDirectoryInExePath is set (it stops cmd finding a bare "start.bat").
    r = subprocess.run(
        ["cmd", "/c", r".\start.bat", *args],
        cwd=app_dir,
        env=e,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    return r.returncode, r.stdout + r.stderr


def main():
    if os.name != "nt":
        print("This checklist is for Windows.")
        return 2
    keep = "--keep" in sys.argv
    base = pathlib.Path(tempfile.mkdtemp(prefix="lc smoke "))
    app_dir = base / "Launch Contrôl 空白 app"
    data_dir = base / "données 空白 data"
    app_dir.mkdir()
    copy_tree(app_dir)
    print(f"App copy: {app_dir}\nData:     {data_dir}\n", flush=True)
    results = []

    def check(name, ok, output):
        results.append((name, ok))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}", flush=True)
        if not ok:
            print("    " + output.strip().replace("\n", "\n    "), flush=True)

    try:
        code, out = start_bat(app_dir, data_dir, "--smoke", env=DEAD_INDEX)
        check(
            "1 first run offline fails, keeps .venv, no sentinel",
            code != 0
            and (app_dir / ".venv").is_dir()
            and not (app_dir / SENTINEL).exists()
            and "Dependency install failed" in out,
            out,
        )

        code, out = start_bat(app_dir, data_dir, "--smoke")
        check(
            "2 recovery run installs from lock and passes health check",
            code == 0
            and (app_dir / SENTINEL).exists()
            and "Smoke check passed" in out
            and (data_dir / "workspace.sqlite").exists(),
            out,
        )
        if (app_dir / SENTINEL).exists():
            print("    sentinel: " + " ".join((app_dir / SENTINEL).read_text(encoding="utf-8").split()), flush=True)

        code, out = start_bat(app_dir, data_dir, "--smoke", env=DEAD_INDEX)
        check(
            "3 offline second run starts without installing",
            code == 0 and "Smoke check passed" in out and "Installing" not in out,
            out,
        )

        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            port = other.getsockname()[1]
            code, out = start_bat(app_dir, data_dir, "--smoke", env={"LC_PORT": str(port)})
            alive = True
            try:
                socket.create_connection(("127.0.0.1", port), timeout=2).close()
            except OSError:
                alive = False
            check(
                "4 pinned port in use: clear error, owner untouched",
                code != 0 and "already in use" in out and alive,
                out,
            )

        py = app_dir / ".venv" / "Scripts" / "python.exe"
        env = {k: v for k, v in os.environ.items() if not k.startswith("LC_")}
        env.update(LC_DATA=str(data_dir), PYTHONIOENCODING="utf-8")
        first = subprocess.Popen(
            [str(py), "app.py", "--no-browser"],
            cwd=app_dir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        )
        try:
            line, end = "", time.monotonic() + 30
            while "ready at" not in line and time.monotonic() < end and first.poll() is None:
                line = first.stdout.readline()
            code, out = start_bat(app_dir, data_dir, "--smoke")
            check(
                "5 second instance on same data: clear error",
                "ready at" in line and code != 0 and "already running" in out,
                line + out,
            )
        finally:
            first.terminate()
            first.wait(timeout=10)
    finally:
        if keep:
            print(f"\nKept {base}")
        else:
            shutil.rmtree(base, ignore_errors=True)

    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
