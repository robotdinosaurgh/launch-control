"""GA-1 startup reliability: install sentinel (F12), port, instance lock, browser timing, shutdown (F13)."""

import importlib.util
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

from support import AppTestCase
from launch_control import state
from launch_control import launcher
from launch_control.services import backups

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("lc_bootstrap", ROOT / "scripts" / "bootstrap.py")
bootstrap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bootstrap)

ODD_NAME = "Launch Contrôl 空白 data"  # spaces and non-ASCII characters


# --------------------------------------------------------------------------- bootstrap (start.bat)
class FakeRun:
    """Stands in for subprocess.run; records commands and fails the steps it is told to."""

    def __init__(self, root, version="3.12.7", pip_ok=True, import_ok=True, venv_ok=True):
        self.root, self.version = root, version
        self.pip_ok, self.import_ok, self.venv_ok = pip_ok, import_ok, venv_ok
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if cmd[1:3] == ["-m", "venv"]:
            if self.venv_ok:
                py = bootstrap.venv_python(pathlib.Path(cmd[3]))
                py.parent.mkdir(parents=True)
                py.write_bytes(b"")
            return types.SimpleNamespace(returncode=0 if self.venv_ok else 1, stdout="")
        if cmd[1:3] == ["-m", "pip"]:
            return types.SimpleNamespace(returncode=0 if self.pip_ok else 1, stdout="")
        if cmd[1] == "-c" and "version_info" in cmd[2]:
            return types.SimpleNamespace(returncode=0, stdout=self.version + "\n")
        if cmd[1:3] == ["-c", bootstrap.IMPORT_CHECK]:
            return types.SimpleNamespace(returncode=0 if self.import_ok else 1, stdout="")
        raise AssertionError(f"unexpected command {cmd}")

    def pip_calls(self):
        return [c for c in self.calls if c[1:3] == ["-m", "pip"]]


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name) / ODD_NAME
        self.root.mkdir()
        (self.root / "requirements.lock").write_text("fastapi==0.128.2 --hash=sha256:aa\n")
        self.venv = self.root / ".venv"
        self.sentinel = self.venv / bootstrap.SENTINEL_NAME

    def ensure(self, run, base=(3, 12)):
        return bootstrap.ensure(self.root, run=run, base_version=base, executable="base-python")

    def test_fresh_install_creates_venv_installs_from_hashed_lock_and_writes_sentinel(self):
        run = FakeRun(self.root)
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(run.calls[0][:3], ["base-python", "-m", "venv"])
        pip = run.pip_calls()
        self.assertEqual(len(pip), 1)
        self.assertIn("--require-hashes", pip[0])
        self.assertEqual(pip[0][-1], str(self.root / "requirements.lock"))
        data = json.loads(self.sentinel.read_text(encoding="utf-8"))
        self.assertEqual(data["lock_sha256"], bootstrap.lock_digest(self.root / "requirements.lock"))
        self.assertEqual(data["python"], "3.12.7")

    def test_second_run_with_matching_sentinel_does_not_touch_the_network(self):
        self.assertEqual(self.ensure(FakeRun(self.root)), 0)
        run = FakeRun(self.root, pip_ok=False)  # any pip call would fail, as offline
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(run.pip_calls(), [])

    def test_failed_install_leaves_no_sentinel_and_next_run_retries(self):
        run = FakeRun(self.root, pip_ok=False)
        self.assertEqual(self.ensure(run), 1)
        self.assertTrue(bootstrap.venv_python(self.venv).exists(), "partial venv is kept, not deleted")
        self.assertFalse(self.sentinel.exists())
        run = FakeRun(self.root)
        self.assertEqual(self.ensure(run), 0, "recovers without deleting .venv")
        self.assertEqual(len(run.pip_calls()), 1)
        self.assertNotIn(["base-python", "-m", "venv"], [c[:3] for c in run.calls])
        self.assertTrue(self.sentinel.exists())

    def test_install_that_does_not_import_is_not_marked_complete(self):
        self.assertEqual(self.ensure(FakeRun(self.root, import_ok=False)), 1)
        self.assertFalse(self.sentinel.exists())

    def test_lock_change_removes_stale_sentinel_before_reinstalling(self):
        self.assertEqual(self.ensure(FakeRun(self.root)), 0)
        (self.root / "requirements.lock").write_text("fastapi==0.200.0 --hash=sha256:bb\n")
        run = FakeRun(self.root, pip_ok=False)
        self.assertEqual(self.ensure(run), 1)
        self.assertEqual(len(run.pip_calls()), 1)
        self.assertFalse(self.sentinel.exists(), "stale sentinel must not survive a failed reinstall")

    def test_python_minor_change_triggers_reinstall(self):
        self.assertEqual(self.ensure(FakeRun(self.root, version="3.12.7")), 0)
        run = FakeRun(self.root, version="3.11.9")
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(len(run.pip_calls()), 1)
        run = FakeRun(self.root, version="3.11.10")  # patch release: no reinstall
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(run.pip_calls(), [])

    def test_corrupt_sentinel_means_reinstall(self):
        self.assertEqual(self.ensure(FakeRun(self.root)), 0)
        self.sentinel.write_text("{not json", encoding="utf-8")
        run = FakeRun(self.root)
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(len(run.pip_calls()), 1)

    def test_unsupported_python_does_not_create_venv(self):
        for base in [(3, 10), (3, 13), (3, 15)]:
            run = FakeRun(self.root)
            self.assertEqual(self.ensure(run, base=base), 2)
            self.assertEqual(run.calls, [])
            self.assertFalse(self.venv.exists())

    def test_venv_creation_failure(self):
        run = FakeRun(self.root, venv_ok=False)
        self.assertEqual(self.ensure(run), 1)
        self.assertEqual(run.pip_calls(), [])

    def test_existing_venv_on_unsupported_python_warns_but_is_used(self):
        run = FakeRun(self.root, version="3.15.2")
        self.assertEqual(self.ensure(run), 0)
        self.assertEqual(len(run.pip_calls()), 1)

    def test_needs_install(self):
        d = "abc"
        self.assertTrue(bootstrap.needs_install(None, d, "3.12.1"))
        self.assertTrue(bootstrap.needs_install([], d, "3.12.1"))
        self.assertTrue(bootstrap.needs_install({"lock_sha256": "x", "python": "3.12.1"}, d, "3.12.1"))
        self.assertTrue(bootstrap.needs_install({"lock_sha256": d}, d, "3.12.1"))
        self.assertFalse(bootstrap.needs_install({"lock_sha256": d, "python": "3.12.0"}, d, "3.12.1"))


# --------------------------------------------------------------------------- launcher units
class PortTests(unittest.TestCase):
    def test_requested_port(self):
        self.assertEqual(launcher.requested_port({}), 0)
        self.assertEqual(launcher.requested_port({"LC_PORT": " "}), 0)
        self.assertEqual(launcher.requested_port({"LC_PORT": "8800"}), 8800)
        for bad in ["abc", "0", "70000", "-1", "80.5"]:
            with self.assertRaises(launcher.StartupError) as e:
                launcher.requested_port({"LC_PORT": bad})
            self.assertEqual(e.exception.code, 2)

    def test_random_port_binds_loopback_only(self):
        s = launcher.bind_socket(0)
        self.addCleanup(s.close)
        host, port = s.getsockname()
        self.assertEqual(host, "127.0.0.1")
        self.assertGreater(port, 0)

    def test_port_in_use_is_reported_and_the_other_listener_is_left_alone(self):
        other = socket.socket()
        self.addCleanup(other.close)
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        with self.assertRaises(launcher.StartupError) as e:
            launcher.bind_socket(port)
        self.assertEqual(e.exception.code, 4)
        self.assertIn(str(port), str(e.exception))
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass  # the existing listener still accepts connections


class InstanceLockTests(unittest.TestCase):
    def test_second_instance_is_refused_until_the_first_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp) / ODD_NAME
            first = launcher.InstanceLock(folder).acquire()
            with self.assertRaises(launcher.StartupError) as e:
                launcher.InstanceLock(folder).acquire()
            self.assertEqual(e.exception.code, 3)
            first.release()
            launcher.InstanceLock(folder).acquire().release()


class BrowserTimingTests(unittest.TestCase):
    def setUp(self):
        self.server = types.SimpleNamespace(should_exit=False)
        self.opened = []

    def opener(self, url):
        self.opened.append(url)
        return True

    def test_browser_not_opened_when_health_check_fails(self):
        outcome = launcher.after_start(self.server, True, False, wait=lambda o, s: False, opener=self.opener)
        self.assertEqual(outcome, "failed")
        self.assertEqual(self.opened, [])
        self.assertTrue(self.server.should_exit, "a server that never became healthy is stopped")

    def test_browser_opened_with_token_after_health_check(self):
        outcome = launcher.after_start(self.server, True, False, wait=lambda o, s: True, opener=self.opener)
        self.assertEqual(outcome, "ready")
        self.assertEqual(self.opened, [state.ORIGIN + "/#" + state.TOKEN])
        self.assertFalse(self.server.should_exit)

    def test_stop_requested_before_ready_is_not_a_failure(self):
        self.server.should_exit = True
        outcome = launcher.after_start(self.server, True, False, wait=lambda o, s: False, opener=self.opener)
        self.assertEqual(outcome, "stopped")
        self.assertEqual(self.opened, [])

    def test_no_browser_and_smoke(self):
        launcher.after_start(self.server, False, False, wait=lambda o, s: True, opener=self.opener)
        self.assertEqual(self.opened, [])
        launcher.after_start(self.server, True, True, wait=lambda o, s: True, opener=self.opener)
        self.assertEqual(self.opened, [])
        self.assertTrue(self.server.should_exit)

    def test_wait_healthy(self):
        calls = []

        def check(origin):
            calls.append(origin)
            return len(calls) >= 3

        self.assertTrue(launcher.wait_healthy("o", self.server, deadline=5, check=check, sleep=lambda s: None))
        self.assertEqual(len(calls), 3)
        self.assertFalse(launcher.wait_healthy("o", self.server, deadline=0.05, check=lambda o: False))
        self.server.should_exit = True
        self.assertFalse(launcher.wait_healthy("o", self.server, deadline=5, check=lambda o: True))


class ShutdownEndpointTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(setattr, state, "SERVER", None)

    def test_requires_session_and_csrf(self):
        state.SERVER = types.SimpleNamespace(should_exit=False)
        anon = self.client()
        self.assertEqual(anon.post("/api/v1/shutdown", json={}, headers={"origin": state.ORIGIN}).status_code, 401)
        no_csrf = self.c.post("/api/v1/shutdown", json={}, headers={"x-csrf": "wrong"})
        self.assertEqual(no_csrf.status_code, 403)
        hostile = self.c.post("/api/v1/shutdown", json={}, headers={"origin": "http://evil.example"})
        self.assertEqual(hostile.status_code, 403)
        self.assertFalse(state.SERVER.should_exit)

    def test_stops_the_server(self):
        state.SERVER = types.SimpleNamespace(should_exit=False)
        r = self.c.post("/api/v1/shutdown", json={})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertTrue(state.SERVER.should_exit)

    def test_without_launcher(self):
        self.assertEqual(self.c.post("/api/v1/shutdown", json={}).status_code, 409)


# --------------------------------------------------------------------------- real server
class LiveServerTests(unittest.TestCase):
    """Runs the real launcher (socket, uvicorn, health check) against an odd data path."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = pathlib.Path(tmp.name) / ODD_NAME

    def run_app(self, *args, env=None, timeout=60):
        e = dict(os.environ, LC_DATA=str(self.data))
        e.pop("LC_PORT", None)
        e.update(env or {})
        return subprocess.run(
            [sys.executable, str(ROOT / "app.py"), *args],
            env=e,
            capture_output=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
        )

    def test_smoke_run_starts_answers_health_and_stops(self):
        r = self.run_app("--smoke")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"ready at http://127\.0\.0\.1:\d+")
        self.assertIn("Smoke check passed", r.stdout)
        self.assertNotIn(state.TOKEN, r.stdout)
        self.assertTrue((self.data / "workspace.sqlite").exists())
        launcher.InstanceLock(self.data).acquire().release()  # lock released on exit
        log = (self.data / "logs" / "launch-control.log").read_text(encoding="utf-8")
        self.assertIn("listening on 127.0.0.1:", log)
        self.assertIn("GET /api/health 200", log)
        self.assertIn("stopped (ready)", log)
        self.assertNotIn(str(self.data), log, "data path is redacted")

    def test_default_port_is_os_assigned_each_run(self):
        ports = set()
        for _ in range(2):
            r = self.run_app("--smoke")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            ports.add(r.stdout.split("ready at http://127.0.0.1:")[1].split()[0])
        self.assertTrue(all(p.isdigit() for p in ports))

    def test_second_instance_on_same_data_exits_3(self):
        lock = launcher.InstanceLock(self.data).acquire()
        self.addCleanup(lock.release)
        r = self.run_app("--smoke")
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertIn("already running", r.stdout)

    def test_pinned_port_in_use_exits_4_without_disturbing_the_owner(self):
        other = socket.socket()
        self.addCleanup(other.close)
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = other.getsockname()[1]
        r = self.run_app("--smoke", env={"LC_PORT": str(port)})
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            pass

    def test_bad_lc_port_exits_2(self):
        r = self.run_app("--smoke", env={"LC_PORT": "nope"})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)

    def test_newer_database_version_refused_cleanly(self):
        import sqlite3
        from contextlib import closing

        self.data.mkdir(parents=True)
        with closing(sqlite3.connect(self.data / "workspace.sqlite")) as c:
            c.execute("PRAGMA user_version=99")
        r = self.run_app("--smoke")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Unsupported database version", r.stdout)
        self.assertNotIn("Traceback", r.stdout + r.stderr)


class InProcessShutdownTests(unittest.TestCase):
    """Full loop in one process: bootstrap token, then POST /api/v1/shutdown stops main()."""

    def setUp(self):
        # A server that does not stop keeps its log open; that must not hide the failure.
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        saved = (state.DATA, state.PORT)
        self.addCleanup(lambda: (setattr(state, "DATA", saved[0]), launcher.configure_origin(saved[1])))
        state.DATA = pathlib.Path(tmp.name) / ODD_NAME
        state.SERVER = None
        self.result = {}

    def patch(self, target, name, value):
        patch = mock.patch.object(target, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def start(self):
        self.thread = threading.Thread(
            target=lambda: self.result.update(code=launcher.main(["--no-browser"])), daemon=True
        )
        self.thread.start()
        end = time.monotonic() + 20
        while not (state.SERVER is not None and state.SERVER.started) and time.monotonic() < end:
            time.sleep(0.05)
        self.assertTrue(state.SERVER is not None and state.SERVER.started, "server did not start")

    def client(self):
        """A client with a session, as the page has it."""
        import httpx

        c = httpx.Client(base_url=state.ORIGIN, headers={"origin": state.ORIGIN}, trust_env=False, timeout=20)
        self.addCleanup(c.close)
        c.headers["x-csrf"] = c.post("/api/session", json={"token": state.TOKEN}).json()["csrf"]
        return c

    def quit(self, c):
        r = c.post("/api/v1/shutdown", json={})
        self.assertEqual(r.status_code, 202, r.text)

    def assert_locked(self):
        with self.assertRaises(launcher.StartupError):
            launcher.InstanceLock(state.DATA).acquire()

    def assert_stopped(self):
        self.thread.join(timeout=15)
        self.assertFalse(self.thread.is_alive(), "server did not stop after shutdown request")
        self.assertEqual(self.result.get("code"), 0)
        self.assertIsNone(state.SERVER)
        launcher.InstanceLock(state.DATA).acquire().release()

    def test_shutdown_endpoint_stops_the_real_server(self):
        def backup_still_running():
            self.assert_locked()  # no other start may use the folder before it is written
            self.result["waited"] = True

        self.patch(launcher, "wait_for_daily_backup", backup_still_running)
        self.start()
        self.quit(self.client())
        self.assert_stopped()
        self.assertTrue(self.result.get("waited"))

    def test_quit_after_a_client_dropped_an_answer(self):
        """A browser closes connections with answers it no longer wants, such as when another page is chosen.

        On Windows, asyncio's default event loop then loses count of its connections, and the server never stops."""
        half_closed, dropped = threading.Event(), threading.Event()
        real_app = launcher.app

        async def app(scope, receive, send):
            if scope.get("path") != "/dropped":
                return await real_app(scope, receive, send)
            # These waits hold the event loop on purpose: it must learn of the close only after the answer is written.
            half_closed.wait(5)
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})
            dropped.wait(5)

        self.patch(launcher, "app", app)
        self.start()
        with socket.create_connection(("127.0.0.1", state.PORT), timeout=5) as s:
            s.sendall(b"GET /dropped HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            s.shutdown(socket.SHUT_WR)
            half_closed.set()
            self.assertEqual(s.recv(1, socket.MSG_PEEK), b"H")  # the answer is here, and stays unread
        dropped.set()
        self.quit(self.client())
        self.assert_stopped()

    def test_quit_waits_for_a_request_that_is_still_running(self):
        """A backup, import or restore can take longer than any limit for stopping. It is not cut off."""
        running, answer = threading.Event(), {}
        write_backup = backups.write_backup

        def slow(kind, *args):
            if kind == "manual":
                running.set()
                time.sleep(4)
                self.assert_locked()
            return write_backup(kind, *args)

        self.patch(backups, "write_backup", slow)
        self.start()
        c = self.client()
        request = threading.Thread(target=lambda: answer.update(r=c.post("/api/v1/backups", json={})), daemon=True)
        request.start()
        self.assertTrue(running.wait(10), "the backup did not start")
        self.quit(c)
        self.assert_stopped()
        request.join(timeout=5)
        self.assertEqual(answer["r"].status_code, 201, answer["r"].text)
        self.assertTrue((state.DATA / "backups" / answer["r"].json()["filename"]).is_file())


if __name__ == "__main__":
    unittest.main()
