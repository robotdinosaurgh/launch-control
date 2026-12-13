"""Smoke checks of the built Windows package (LC-18d, D-071). Standard library only.

Usage, from the repository root, after scripts\\build_windows.py:
    python scripts\\smoke_package.py [dist\\LaunchControl-<version>-windows-x64.zip] [--keep]

Everything happens in a new temporary folder whose path has spaces and non-ASCII characters. The program runs
with no Python on PATH, no PYTHON* variables, and LOCALAPPDATA pointed into that folder, so the default data
folder is used and the real one is not touched.

  1. The ZIP is extracted; BUILD.txt names the version and the commit it was built from (whether the tree was
     modified is release.py's check, not this one); LaunchControl.exe passes its health check (--smoke) and creates
     LaunchControl\\workspace.sqlite under LOCALAPPDATA.
  2. A normal start: the "browser" (BROWSER, a recorder) gets the startup link; the link opens a session; the page,
     a project and an event in a time zone are saved; the program holds no connection outside this computer.
  3. A second copy on the same data folder is refused (exit 3) while the first runs.
  4. Quit in the app (the shutdown request) stops it with exit 0.
  5. Reinstall: the program folder is deleted and the ZIP extracted again; the project and the event are still
     there. A wrong argument ends with exit 2 and does not wait for Enter when there is no console.
"""

import argparse
import http.cookies
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

REPO = pathlib.Path(__file__).resolve().parents[1]
NAME = "LaunchControl"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # loopback, never via a proxy
POWERSHELL = (
    pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / r"System32\WindowsPowerShell\v1.0\powershell.exe"
)
LOCAL = {"127.0.0.1", "::1", "0.0.0.0", "::"}


class SmokeError(Exception):
    pass


def clean_env(local_app_data, browser):
    """Only what Windows itself needs: no Python, no virtual environment, no LC_* settings."""
    root = os.environ.get("SystemRoot", r"C:\Windows")
    keep = ("SystemRoot", "SystemDrive", "windir", "ComSpec", "PATHEXT", "TEMP", "TMP", "USERPROFILE", "USERNAME")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    # Not %SystemRoot% itself: the Python launcher (py.exe) is installed there on a computer that has Python.
    env.update(PATH=rf"{root}\System32;{root}\System32\Wbem", LOCALAPPDATA=str(local_app_data), BROWSER=str(browser))
    return env


def no_python_on(path_value):
    for folder in path_value.split(";"):
        for exe in ("python.exe", "python3.exe", "py.exe"):
            if (pathlib.Path(folder) / exe).exists():
                raise SmokeError(f"{exe} is on the PATH given to the program ({folder}).")


def extract(zip_path, parent):
    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(parent)
    exe = parent / NAME / f"{NAME}.exe"
    if not exe.exists():
        raise SmokeError(f"{exe.name} is not in {zip_path.name}.")
    return exe


def recorder(folder):
    """A stand-in browser: a batch file that writes the address it is given."""
    target = folder / "opened.txt"
    bat = folder / "browser.bat"
    # Its own folder by %~dp0, so the file has no non-ASCII path in it for cmd to read in the wrong code page.
    bat.write_text('@echo off\r\n> "%~dp0opened.txt" echo %~1\r\n', encoding="ascii")
    return bat, target


def request(origin, method, path, body=None, session=None):
    headers = {"origin": origin, "content-type": "application/json"}
    if session:
        headers.update({"x-csrf": session["csrf"], "cookie": session["cookie"]})
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(origin + path, data=data, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=10) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def open_session(link):
    origin, _, token = link.partition("/#")
    status, headers, raw = request(origin, "POST", "/api/session", {"token": token})
    if status != 200:
        raise SmokeError(f"The startup link did not open a session: {status} {raw[:200]!r}")
    cookie = http.cookies.SimpleCookie(headers["set-cookie"])["lc_session"]
    return origin, {"csrf": json.loads(raw)["csrf"], "cookie": f"lc_session={cookie.value}"}


def outside_connections(pid):
    script = (
        f"Get-NetTCPConnection -OwningProcess {pid} -ErrorAction SilentlyContinue | "
        "ForEach-Object { $_.RemoteAddress }"
    )
    out = subprocess.run([POWERSHELL, "-NoProfile", "-Command", script], capture_output=True, text=True, timeout=60)
    return sorted({a for a in out.stdout.split() if a not in LOCAL})


class Running:
    """LaunchControl.exe started normally, with the recorder as its browser."""

    def __init__(self, exe, env, opened):
        opened.unlink(missing_ok=True)
        self.proc = subprocess.Popen(
            [exe], env=env, cwd=exe.parent, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        end = time.monotonic() + 60
        while not (opened.exists() and opened.read_text(encoding="mbcs").strip()):
            if self.proc.poll() is not None or time.monotonic() > end:
                self.stop()
                raise SmokeError(f"The program did not open the browser. Output:\n{self.output}")
            time.sleep(0.2)
        self.link = opened.read_text(encoding="mbcs").strip()
        self.origin, self.session = open_session(self.link)

    def call(self, method, path, body=None):
        status, _, raw = request(self.origin, method, path, body, self.session)
        return status, (json.loads(raw) if raw[:1] in (b"{", b"[") else raw)

    def quit(self):
        status, _ = self.call("POST", "/api/v1/shutdown")
        if status != 202:
            raise SmokeError(f"Quit was answered with {status}.")
        code = self.proc.wait(timeout=60)
        self.output = self.proc.stdout.read().decode("utf-8", "backslashreplace")
        return code

    def stop(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(timeout=30)
        self.output = self.proc.stdout.read().decode("utf-8", "backslashreplace") if self.proc.stdout else ""


def version():
    return _build_windows().version()


def build_info(path):
    """BUILD.txt read as the build wrote it, or None."""
    try:
        return _build_windows().read_build_text(path.read_text(encoding="ascii"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def _build_windows():
    spec = importlib.util.spec_from_file_location("build_windows", REPO / "scripts" / "build_windows.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(condition, message):
    if not condition:
        raise SmokeError(message)
    print(f"  ok: {message}", flush=True)


def smoke(zip_path, base):
    program = base / "Prögram Fïles 試"
    local = base / "Lócal Data ü"
    tools = base / "tools"
    for folder in (program, local, tools):
        folder.mkdir()
    browser, opened = recorder(tools)
    env = clean_env(local, browser)
    no_python_on(env["PATH"])
    data = local / NAME

    print("1. Extract and --smoke", flush=True)
    exe = extract(zip_path, program)
    build = build_info(exe.parent / "BUILD.txt") or {}
    commit = (build.get("commit") or "none")[:12]
    check(bool(build.get("commit")) and build.get("version") == version(), f"BUILD.txt: {version()}, commit {commit}")
    first = subprocess.run([exe, "--smoke"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    check(first.returncode == 0, f"--smoke ends with 0 (got {first.returncode})")
    check((data / "workspace.sqlite").exists(), "the database is in LOCALAPPDATA\\LaunchControl")
    check(not (exe.parent / "workspace.sqlite").exists(), "nothing is written to the program folder")

    print("2. Start, open the link, save work", flush=True)
    app = Running(exe, env, opened)
    try:
        status, page = app.call("GET", "/")
        check(status == 200 and b"<html" in page.lower(), "the page is served")
        check(app.call("GET", "/app.js")[0] == 200, "the compiled UI is served")
        status, health = app.call("GET", "/api/health")
        check(status == 200 and health["status"] == "ok", f"health answers, version {health.get('version')}")
        status, created = app.call("POST", "/api/v1/projects", {"name": "Smoke ü 試"})
        check(status == 201, f"a project is created ({status})")
        project = created["id"]
        event = {"title": "Stream", "start_local": "2031-03-30T01:30", "timezone": "Europe/Berlin"}
        status, created = app.call("POST", f"/api/v1/projects/{project}/events", event)
        check(status == 201, f"an event in a time zone is saved, so time zone data is in the package ({status})")
        status, listed = app.call("GET", "/api/v1/templates")
        found = [t["id"] for t in listed.get("items", [])] if isinstance(listed, dict) else []
        check(status == 200 and found, f"the templates are in the package ({', '.join(found) or 'none'})")
        status, created = app.call("POST", f"/api/v1/templates/{found[0]}/projects", {"name": "From a template"})
        check(status == 201, f"a project is created from a template ({status})")
        remote = outside_connections(app.proc.pid)
        check(not remote, f"no connection outside this computer ({', '.join(remote) or 'none'})")

        print("3. A second copy", flush=True)
        second = subprocess.run([exe, "--smoke"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        check(second.returncode == 3 and b"already running" in second.stdout, "a second copy is refused with exit 3")

        print("4. Quit", flush=True)
        check(app.quit() == 0, "Quit stops the program with exit 0")
    finally:
        app.stop()

    print("5. Reinstall", flush=True)
    shutil.rmtree(exe.parent)
    exe = extract(zip_path, program)
    app = Running(exe, env, opened)
    try:
        status, listed = app.call("GET", "/api/v1/projects")
        names = [p["name"] for p in listed.get("items", listed) if isinstance(p, dict)]
        check("Smoke ü 試" in names, "the project is still there after the program folder was replaced")
        status, events = app.call("GET", f"/api/v1/projects/{project}/events")
        items = events.get("items", []) if isinstance(events, dict) else events
        check([e.get("timezone") for e in items] == ["Europe/Berlin"], "so is the event, in its time zone")
        check(app.quit() == 0, "Quit again")
    finally:
        app.stop()
    started = time.monotonic()
    wrong = subprocess.run([exe, "--bogus"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    check(wrong.returncode == 2, "a wrong argument ends with exit 2")
    check(b"Press Enter" not in wrong.stdout + wrong.stderr, "and does not wait for Enter without a console")
    check(time.monotonic() - started < 30, "promptly")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Smoke checks of the built Windows package.")
    parser.add_argument("zip", nargs="?", help="the package; default: the newest in dist")
    parser.add_argument("--keep", action="store_true", help="keep the temporary folder")
    args = parser.parse_args(argv)
    if args.zip:
        zip_path = pathlib.Path(args.zip).resolve()
    else:
        built = sorted((REPO / "dist").glob(f"{NAME}-*-windows-x64.zip"), key=lambda p: p.stat().st_mtime)
        if not built:
            print("No package in dist. Run scripts\\build_windows.py first.", file=sys.stderr)
            return 2
        zip_path = built[-1]
    base = pathlib.Path(tempfile.mkdtemp(prefix="lc package smoke ü "))
    print(f"Package: {zip_path.name}\nFolder: {base}", flush=True)
    try:
        smoke(zip_path, base)
    except (SmokeError, OSError, subprocess.SubprocessError, KeyError, ValueError) as e:
        print(f"FAILED: {e}", file=sys.stderr)
        return 1
    finally:
        if not args.keep:
            shutil.rmtree(base, ignore_errors=True)
    print("All package smoke checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
