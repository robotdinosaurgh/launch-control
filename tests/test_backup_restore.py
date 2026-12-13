"""GA-9 backups and restore (F11, LC-02): verified backups, kinds, daily backup on first use, retention
of daily backups only (D-021), restore preview and commit with staging, checks, rollback copy, and
atomicity when a restore is interrupted. Synthetic data only."""

import pathlib
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from unittest import mock

from support import AppTestCase
from launch_control import state
from launch_control import errors
from launch_control import logs
from launch_control import repository
from launch_control import migrations
from launch_control.services import backups as backup_svc


def sql(path, query, args=()):
    with closing(sqlite3.connect(path)) as c:
        return c.execute(query, args).fetchall()


class BackupCase(AppTestCase):
    def setUp(self):
        super().setUp()
        backup_svc._daily_checked = None
        self.addCleanup(setattr, backup_svc, "_daily_checked", None)
        self.addCleanup(setattr, state, "DAILY_BACKUPS", False)

    def folder(self):
        return state.DATA / "backups"

    def names(self):
        return sorted(p.name for p in self.folder().iterdir()) if self.folder().exists() else []

    def make_backup(self):
        r = self.c.post("/api/v1/backups", json={})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["filename"]

    def project_names(self):
        return sorted(p["name"] for p in self.c.get("/api/v1/projects").json()["items"])

    def preview(self, filename):
        return self.c.post("/api/v1/restore/preview", json={"filename": filename})

    def restore(self, restore_id, confirm="RESTORE"):
        return self.c.post("/api/v1/restore/commit", json={"restore_id": restore_id, "confirm": confirm})

    def touch(self, name):
        self.folder().mkdir(parents=True, exist_ok=True)
        (self.folder() / name).write_bytes(b"")


class BackupTests(BackupCase):
    def test_manual_backup_is_verified_single_file_and_listed(self):
        self.project("A")
        name = self.make_backup()
        self.assertRegex(name, r"^manual-\d{8}-\d{6}-[0-9a-f]{8}\.sqlite$")
        self.assertEqual(self.names(), [name], "no .partial, -wal or -shm files are left")
        path = self.folder() / name
        self.assertEqual(sql(path, "PRAGMA journal_mode")[0][0], "delete")
        self.assertEqual(sql(path, "PRAGMA integrity_check")[0][0], "ok")
        self.assertEqual(sql(path, "SELECT name FROM projects"), [("A",)])
        items = self.c.get("/api/v1/backups").json()["items"]
        self.assertEqual([(b["filename"], b["kind"]) for b in items], [(name, "manual")])
        self.assertEqual(items[0]["size"], path.stat().st_size)

    def test_failed_write_leaves_no_file(self):
        self.project("A")
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            r = self.c.post("/api/v1/backups", json={})
        self.assertEqual(r.status_code, 500)
        self.assertEqual(self.names(), [])

    def test_failed_verification_leaves_no_file(self):
        real = sqlite3.connect

        class Liar(sqlite3.Connection):
            def execute(self, q, *a):
                return super().execute("SELECT 'corrupt'" if q == "PRAGMA quick_check" else q, *a)

        def connect(path, *a, **k):
            return real(path, *a, factory=Liar, **k) if str(path).endswith(".partial") else real(path, *a, **k)

        with mock.patch.object(backup_svc.sqlite3, "connect", side_effect=connect):
            with self.assertRaises(sqlite3.DatabaseError):
                backup_svc.backup("manual")
        self.assertEqual(self.names(), [])

    def test_listing_parses_kinds_and_ignores_other_files(self):
        for n in [
            "20261101-090000-0f1e2d3c-4b5a-6978-8796-a5b4c3d2e1f0.sqlite",  # before GA-9
            "pre-migration-v1-to-v2-20261102-090000-abcdef12.sqlite",
            "pre-import-20261103-090000-abcdef12.sqlite",
            "daily-20261104-090000-abcdef12.sqlite",
            "pre-restore-20261105-090000-abcdef12.sqlite",
            "daily-20261106-090000-abcdef12.sqlite.partial",
            "notes.txt",
            "../escape.sqlite".replace("../", "x"),
        ]:
            self.touch(n)
        items = backup_svc.list_backups()
        self.assertEqual([b["kind"] for b in items], ["pre-restore", "daily", "pre-import", "pre-migration", "manual"])
        self.assertEqual(items[0]["created_local"], "2026-11-05T09:00:00")

    def test_import_backup_is_labelled(self):
        from fixtures import synthetic_phase1 as fx
        import base64

        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.c.post("/api/v1/imports/preview", json={"archive": archive}).json()["digest"]
        r = self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": digest})
        self.assertTrue(r.json()["backup"].startswith("pre-import-"))
        self.assertEqual([b["kind"] for b in backup_svc.list_backups()], ["pre-import"])


class RetentionTests(BackupCase):
    def test_keeps_7_days_and_4_weeks_of_daily_backups_only(self):
        # Two daily backups on each of 40 consecutive days ending Sunday 2026-12-06, plus other kinds.
        import datetime

        end = datetime.date(2026, 12, 6)
        for i in range(40):
            d = end - datetime.timedelta(days=i)
            for hhmmss in ("080000", "200000"):
                self.touch(f"daily-{d:%Y%m%d}-{hhmmss}-abcdef12.sqlite")
        others = ["manual-20260101-000000-abcdef12.sqlite", "pre-import-20260101-000000-abcdef12.sqlite"]
        for n in others:
            self.touch(n)
        backup_svc.prune_daily()
        kept = [b for b in backup_svc.list_backups() if b["kind"] == "daily"]
        self.assertTrue(all(b["created_local"].endswith("20:00:00") for b in kept), "the newest of each day")
        days = [b["created_local"][:10] for b in kept]
        self.assertEqual(days[:7], [f"2026-12-{d:02d}" for d in range(6, 0, -1)] + ["2026-11-30"])
        # Weeks: W49 (30 Nov to 6 Dec) is covered by the daily set; W48, W47 and W46 add their Sundays.
        self.assertEqual(days[7:], ["2026-11-29", "2026-11-22", "2026-11-15"])
        for n in others:
            self.assertTrue((self.folder() / n).exists(), n)
        backup_svc.prune_daily()
        self.assertEqual(len([b for b in backup_svc.list_backups() if b["kind"] == "daily"]), 10, "pruning is stable")


class DailyBackupTests(BackupCase):
    def test_off_unless_the_launcher_turns_it_on(self):
        self.project("A")
        self.assertIsNone(backup_svc.daily_backup())
        self.assertEqual(self.names(), [])

    def test_first_request_of_the_day_backs_up_once(self):
        self.project("A")
        state.DAILY_BACKUPS = True
        self.c.get("/api/v1/projects")
        self.c.get("/api/v1/projects")
        backup_svc.wait_for_daily_backup()
        daily = [b for b in backup_svc.list_backups() if b["kind"] == "daily"]
        self.assertEqual(len(daily), 1)
        backup_svc._daily_checked = None  # for example after a restart on the same day
        self.assertIsNone(backup_svc.daily_backup(), "an existing backup for today is enough")

    def test_empty_workspace_is_not_backed_up(self):
        state.DAILY_BACKUPS = True
        self.assertIsNone(backup_svc.daily_backup())
        self.assertEqual(self.names(), [])

    def test_failure_is_logged_and_does_not_break_requests(self):
        self.project("A")
        state.DAILY_BACKUPS = True
        with (
            mock.patch.object(backup_svc, "backup", side_effect=OSError("disk full")),
            self.assertLogs(logs.log, "ERROR"),
        ):
            r = self.c.get("/api/v1/projects")
            backup_svc.wait_for_daily_backup()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.post("/api/v1/projects", json={"name": "B"}).status_code, 201)

    def test_reading_goes_on_during_the_backup_and_a_change_waits_for_it(self):
        self.project("Before")
        state.DAILY_BACKUPS = True
        started, go_on, real = threading.Event(), threading.Event(), backup_svc.backup

        def slow(kind):
            started.set()
            self.assertTrue(go_on.wait(30))
            return real(kind)

        answers = []
        change = threading.Thread(
            target=lambda: answers.append(self.c.post("/api/v1/projects", json={"name": "After"}).status_code)
        )
        with mock.patch.object(backup_svc, "backup", side_effect=slow) as backup:
            try:
                self.assertEqual(self.project_names(), ["Before"])  # answered, although the backup is not made yet
                self.assertTrue(started.wait(30))
                change.start()
                change.join(0.5)
                self.assertEqual(answers, [], "the change did not wait")
                self.assertEqual(self.project_names(), ["Before"])
            finally:
                go_on.set()
                backup_svc.wait_for_daily_backup()
            change.join(30)
        self.assertEqual((answers, backup.call_count), ([201], 1))
        self.assertEqual(self.project_names(), ["After", "Before"])
        # The backup has the data as it was before the first change of the day.
        (daily,) = self.names()
        self.assertEqual(sql(self.folder() / daily, "SELECT name FROM projects"), [("Before",)])

    def test_the_next_start_removes_a_backup_that_was_not_finished(self):
        self.project("A")
        kept = self.make_backup()
        for name in ("daily-20261106-090000-abcdef12.sqlite.partial", "manual-20261106-090000-abcdef12.zip.partial"):
            self.touch(name)
        self.touch("my notes.partial")  # not ours
        backup_svc.init()
        self.assertEqual(self.names(), sorted([kept, "my notes.partial"]))

    def test_daily_backup_prunes(self):
        self.project("A")
        for d in range(1, 21):
            self.touch(f"daily-202601{d:02d}-000000-abcdef12.sqlite")
        state.DAILY_BACKUPS = True
        backup_svc.daily_backup()
        self.assertLessEqual(len([b for b in backup_svc.list_backups() if b["kind"] == "daily"]), 11)


class RestoreTests(BackupCase):
    def test_preview_marks_archived_projects(self):
        """GB-4 (D-033 point 4): archived projects are counted apart and listed last."""
        a = self.project("A archived")
        self.project("B active")
        r = self.c.post(f"/api/v1/projects/{a}/archive", json={"revision": 1})
        self.assertEqual(r.status_code, 200, r.text)
        saved = self.make_backup()
        self.assertEqual(self.c.post(f"/api/v1/projects/{a}/unarchive", json={"revision": 2}).status_code, 200)
        v = self.preview(saved).json()
        self.assertEqual((v["counts"]["projects"], v["counts"]["archived_projects"]), (2, 1))
        self.assertEqual((v["current"]["projects"], v["current"]["archived_projects"]), (2, 0))
        self.assertEqual(
            v["projects"], [{"name": "B active", "archived": False}, {"name": "A archived", "archived": True}]
        )

    def test_roundtrip(self):
        a = self.project("A")
        t = self.task(a, title="original")
        saved = self.make_backup()
        self.project("B")
        r = self.patch_task(a, t, title="changed", revision=1)
        self.assertEqual(r.status_code, 200, r.text)

        pv = self.preview(saved)
        self.assertEqual(pv.status_code, 200, pv.text)
        v = pv.json()
        self.assertEqual(v["counts"], {"projects": 1, "archived_projects": 0, "tasks": 1, "milestones": 0})
        self.assertEqual(v["current"], {"projects": 2, "archived_projects": 0, "tasks": 1, "milestones": 0})
        self.assertEqual(
            (v["projects"], v["version"], v["upgraded_to"]),
            ([{"name": "A", "archived": False}], migrations.load_migrations()[-1].version, None),
        )
        self.assertEqual(self.project_names(), ["A", "B"], "a preview changes nothing")

        r = self.restore(v["restore_id"])
        self.assertEqual(r.status_code, 200, r.text)
        rollback = r.json()["rollback_backup"]
        self.assertTrue(rollback.startswith("pre-restore-"))
        self.assertEqual(self.project_names(), ["A"])
        self.assertEqual(self.get_task(a, t)["title"], "original")
        # The rollback copy holds the data that was replaced.
        self.assertEqual(sorted(sql(self.folder() / rollback, "SELECT name FROM projects")), [("A",), ("B",)])
        self.assertEqual(sql(state.DATA / "workspace.sqlite", "PRAGMA integrity_check")[0][0], "ok")
        self.assertEqual(sql(state.DATA / "workspace.sqlite", "PRAGMA journal_mode")[0][0], "wal")
        self.assertEqual(list((state.DATA / "restore-staging").iterdir()), [])
        # The app keeps working on the restored data.
        self.assertEqual(self.patch_task(a, t, title="after", revision=1).status_code, 200)
        self.assertEqual(self.restore(v["restore_id"]).status_code, 409, "a preview is used once")
        # Restoring the rollback copy undoes the restore.
        r = self.restore(self.preview(rollback).json()["restore_id"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.project_names(), ["A", "B"])

    def test_confirmation_and_preview_are_required(self):
        self.project("A")
        saved = self.make_backup()
        self.project("B")
        rid = self.preview(saved).json()["restore_id"]
        for confirm in ["", "restore", "yes"]:
            r = self.restore(rid, confirm)
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.json()["field_errors"][0]["field"], "confirm")
        self.assertEqual(self.restore("not-a-preview").status_code, 409)
        self.assertEqual(self.c.post("/api/v1/restore/commit", json={"restore_id": rid}).status_code, 422)
        other = self.preview(saved).json()["restore_id"]
        self.assertEqual(self.restore(rid).status_code, 409, "a newer preview replaces the older one")
        backup_svc.init()  # a restart drops the preview
        self.assertEqual(self.restore(other).status_code, 409)
        self.assertEqual(self.project_names(), ["A", "B"])
        self.assertEqual([b["kind"] for b in backup_svc.list_backups()], ["manual"], "no rollback copy was made")

    def test_only_named_backups_can_be_previewed(self):
        self.project("A")
        self.make_backup()
        for name in ["../workspace.sqlite", "workspace.sqlite", "manual-20260101-000000-abcdef12.sqlite", "x" * 300]:
            with self.subTest(name=name):
                r = self.preview(name)
                self.assertIn(r.status_code, (404, 422), r.text)

    def bad_backup(self, name, make):
        self.project("Live")
        path = self.folder() / name
        self.folder().mkdir(parents=True, exist_ok=True)
        make(path)
        r = self.preview(name)
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(self.project_names(), ["Live"])
        self.assertEqual(list((state.DATA / "restore-staging").iterdir()), [])
        return r.json()["message"]

    def test_rejects_a_file_that_is_not_sqlite(self):
        msg = self.bad_backup("manual-20260101-000000-abcdef12.sqlite", lambda p: p.write_bytes(b"x" * 5000))
        self.assertIn("not a readable SQLite", msg)

    def test_rejects_a_damaged_database(self):
        self.project("A")
        for i in range(200):
            self.task(self.c.get("/api/v1/projects").json()["items"][0]["id"], title=f"t{i}" * 20)
        good = self.folder() / self.make_backup()
        data = bytearray(good.read_bytes())
        for off in range(4096 * 2, len(data) - 100, 4096):
            data[off + 50 : off + 90] = b"\xff" * 40
        damaged = "manual-20260101-000000-deadbeef.sqlite"
        (self.folder() / damaged).write_bytes(bytes(data))
        r = self.preview(damaged)
        self.assertEqual(r.status_code, 422, r.text)
        self.assertRegex(r.json()["message"], "damaged|not a readable")

    def test_rejects_a_readable_database_that_fails_the_integrity_check(self):
        def make(p):
            with closing(sqlite3.connect(p)) as c:
                c.executescript(
                    "CREATE TABLE a(x); CREATE INDEX ia ON a(x); INSERT INTO a VALUES (1),(2),(3);"
                    "CREATE TABLE b(x); INSERT INTO b VALUES (7),(8),(9);"
                )
                root = c.execute("SELECT rootpage FROM sqlite_master WHERE name='b'").fetchone()[0]
                c.execute("PRAGMA writable_schema=ON")
                c.execute("UPDATE sqlite_master SET rootpage=? WHERE name='a'", (root,))  # a's index no longer matches
                c.commit()

        self.assertIn("integrity check failed", self.bad_backup("manual-20260101-000000-abcdef12.sqlite", make))

    def test_rejects_newer_foreign_and_inconsistent_databases(self):
        def newer(p):
            shutil.copyfile(state.DATA / "workspace.sqlite", p)
            sql(p, "PRAGMA user_version=99")

        def foreign(p):
            with closing(sqlite3.connect(p)) as c:
                c.execute("CREATE TABLE other (x)")

        def broken_refs(p):
            backup_svc.write_backup("manual")  # a real copy, then break a reference
            src = sorted(self.folder().glob("manual-*.sqlite"))[-1]
            shutil.copyfile(src, p)
            with closing(sqlite3.connect(p)) as c:
                pid = c.execute("SELECT id FROM projects").fetchone()[0]
                c.execute("INSERT INTO tasks (id,project_id,title,milestone_id) VALUES ('t',?,'x','missing')", (pid,))
                c.commit()

        cases = [("newer", newer), ("not a Launch Control", foreign), ("foreign key", broken_refs)]
        for i, (expected, make) in enumerate(cases):
            with self.subTest(expected):
                msg = self.bad_backup(f"manual-2026010{i + 1}-000000-abcdef12.sqlite", make)
                self.assertIn(expected, msg)
                with repository.db() as c:
                    c.execute("DELETE FROM projects")

    def test_older_backup_is_upgraded_in_staging(self):
        self.project("A")
        saved = self.make_backup()
        mig = pathlib.Path(self.tmp.name) / "migrations"
        shutil.copytree(migrations.MIGRATIONS, mig)
        latest = migrations.load_migrations()[-1].version
        (mig / f"{latest + 1:04d}_note.sql").write_text(
            "ALTER TABLE projects ADD COLUMN ga9_note TEXT;\n", encoding="utf-8"
        )
        with mock.patch.object(migrations, "MIGRATIONS", mig):
            v = self.preview(saved).json()
            self.assertEqual((v["version"], v["upgraded_to"]), (latest, latest + 1))
            r = self.restore(v["restore_id"])
            self.assertEqual(r.status_code, 200, r.text)
        live = state.DATA / "workspace.sqlite"
        self.assertEqual(sql(live, "PRAGMA user_version")[0][0], latest + 1)
        self.assertIn("ga9_note", [c[1] for c in sql(live, "PRAGMA table_info(projects)")])
        self.assertEqual(
            sql(self.folder() / saved, "PRAGMA user_version")[0][0], latest, "the backup file is untouched"
        )

    def test_failed_restore_leaves_the_live_database_unchanged(self):
        self.project("A")
        saved = self.make_backup()
        self.project("B")
        rid = self.preview(saved).json()["restore_id"]
        # A staged copy whose page size differs cannot be written into the live WAL database.
        staged = backup_svc.STAGING[rid]["path"]
        with closing(sqlite3.connect(staged)) as c:
            c.execute("PRAGMA page_size=8192")
            c.execute("VACUUM")
        r = self.restore(rid)
        self.assertEqual(r.status_code, 500, r.text)
        self.assertIn("was not changed", r.json()["message"])
        self.assertEqual(self.project_names(), ["A", "B"])
        self.assertEqual(sql(state.DATA / "workspace.sqlite", "PRAGMA integrity_check")[0][0], "ok")

    def test_failed_rollback_backup_restores_nothing(self):
        self.project("A")
        saved = self.make_backup()
        self.project("B")
        rid = self.preview(saved).json()["restore_id"]
        with mock.patch.object(backup_svc, "write_backup", side_effect=OSError("disk full")):
            r = self.restore(rid)
        self.assertEqual(r.status_code, 500)
        self.assertIn("nothing was restored", r.json()["message"])
        self.assertEqual(self.project_names(), ["A", "B"])

    def test_restore_needs_session_csrf_and_origin(self):
        self.project("A")
        rid = self.preview(self.make_backup()).json()["restore_id"]
        anon = self.client()
        r = anon.post("/api/v1/restore/commit", json={"restore_id": rid, "confirm": "RESTORE"})
        self.assertEqual(r.status_code, 401)
        r = self.c.post(
            "/api/v1/restore/commit", json={"restore_id": rid, "confirm": "RESTORE"}, headers={"origin": "http://evil"}
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.c.get("/api/v1/backups", headers={"x-csrf": "wrong"}).status_code, 403)

    def test_restore_waits_for_open_requests(self):
        self.project("A")
        saved = self.make_backup()
        self.project("B")
        rid = self.preview(saved).json()["restore_id"]
        entered, release = threading.Event(), threading.Event()

        def long_request():
            with repository.db() as c:
                c.execute("SELECT 1")
                entered.set()
                release.wait(5)

        t = threading.Thread(target=long_request)
        t.start()
        entered.wait(5)
        result = {}
        r_thread = threading.Thread(target=lambda: result.update(r=self.restore(rid)))
        r_thread.start()
        time.sleep(0.3)
        self.assertNotIn("r", result, "the restore waits while a request has the database open")
        release.set()
        t.join(5)
        r_thread.join(10)
        self.assertEqual(result["r"].status_code, 200, result["r"].text)
        self.assertEqual(self.project_names(), ["A"])


class GateTests(BackupCase):
    def test_exclusive_times_out_while_a_connection_is_open(self):
        gate = repository.DatabaseGate()
        with gate.shared():
            t = threading.Thread(
                target=lambda: self.assertRaises(errors.ApiError, gate.exclusive(timeout=0.2).__enter__)
            )
            t.start()
            t.join(5)
        with gate.exclusive(timeout=1):
            pass

    def test_nested_shared_does_not_deadlock_a_waiting_restore(self):
        gate = repository.DatabaseGate()
        done = threading.Event()
        order = []

        def request():
            with gate.shared():
                order.append("outer")
                time.sleep(0.3)  # the restore is now waiting
                with gate.shared():  # for example the pre-import backup
                    order.append("inner")
            done.set()

        def restore():
            time.sleep(0.1)
            with gate.exclusive(timeout=5):
                order.append("restore")

        threads = [threading.Thread(target=request), threading.Thread(target=restore)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertTrue(done.is_set())
        self.assertEqual(order, ["outer", "inner", "restore"])

    def test_new_requests_wait_during_a_restore(self):
        gate = repository.DatabaseGate()
        order = []
        with gate.exclusive(timeout=1):
            t = threading.Thread(target=lambda: gate.shared().__enter__() or order.append("request"))
            t.start()
            time.sleep(0.2)
            order.append("restore done")
        t.join(5)
        self.assertEqual(order, ["restore done", "request"])


CRASH_SCRIPT = r"""
import os, sqlite3, sys
staged, live = sys.argv[1], sys.argv[2]
src, dest = sqlite3.connect(staged), sqlite3.connect(live)
steps = []
def progress(status, remaining, total):
    steps.append(1)
    if len(steps) == 3:
        os._exit(9)  # the process dies part-way through writing the live database
src.backup(dest, pages=1, progress=progress)
"""


class CrashTests(BackupCase):
    def test_process_killed_mid_restore_leaves_the_original_intact(self):
        a = self.project("Original")
        for i in range(50):
            self.task(a, title=f"keep {i}" * 30)
        with tempfile.TemporaryDirectory() as tmp:
            staged = pathlib.Path(tmp) / "staged.sqlite"
            with closing(sqlite3.connect(staged)) as c:
                with closing(sqlite3.connect(state.DATA / "workspace.sqlite")) as live:
                    live.backup(c)
                c.execute("PRAGMA journal_mode=DELETE")
                c.execute("DELETE FROM tasks")
                c.execute("UPDATE projects SET name='Replacement'")
                c.execute("INSERT INTO projects (id,name) VALUES ('p2', '" + "x" * 3000 + "')")
                c.commit()
            script = pathlib.Path(tmp) / "crash.py"
            script.write_text(CRASH_SCRIPT, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(script), str(staged), str(state.DATA / "workspace.sqlite")], timeout=60
            )
        self.assertEqual(proc.returncode, 9)
        live = state.DATA / "workspace.sqlite"
        self.assertEqual(sql(live, "PRAGMA integrity_check")[0][0], "ok")
        self.assertEqual(self.project_names(), ["Original"])
        self.assertEqual(len(self.detail(a)["tasks"]), 50)


if __name__ == "__main__":
    import unittest

    unittest.main()
