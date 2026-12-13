"""GA-2 migrations (F5): numbered SQL files, pre-migration backup, atomic upgrade, refuse newer."""

import base64
import hashlib
import pathlib
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from unittest import mock

from support import AppTestCase
from fixtures import synthetic_phase1 as fx
from launch_control import state
from launch_control import repository
from launch_control import migrations
from launch_control.services import backups as backup_svc

ROOT = pathlib.Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"

# Applied migrations are immutable. SHA-256 of the file with CRLF normalised to LF.
# 0001 is byte-identical to docs/spec/schema.sql as shipped up to GA-1, so databases
# created before GA-2 (user_version 1) need no change.
PINNED = {
    1: "74bab7e4964abeb21caa16c76d6d6e4e4233a21d15b3d9fa925a1684687584b5",
    2: "5a51d1fcecf9867ad63558e4f5f0096f7e1916cc289a092802309ecc45df1f55",
    3: "f05da3835658745240c4f887f2eb9d0166553ce74277a25c8e08fd7294514523",
    4: "7545e3f18f8771da78e1a90958449f7bfd2c9fbb25769d98003973677d194dc5",
    5: "38f890c908d483e43040ff74ba5f5d462705d7c0a5e3e2fb5e007f8135f542a9",
    6: "8e812abd9f2804cb1a134772617c8ea703dbd718a4c9d2daa8f750066015aab7",
    7: "800453d7fdafa0638e334becb96223303a5f7ec2b7ccc9448dd1a02ca515f915",
}

ADD_COLUMN = "ALTER TABLE tasks ADD COLUMN test_flag INTEGER NOT NULL DEFAULT 0;\n"


def normalised_sha256(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class ShippedMigrationTests(unittest.TestCase):
    def test_shipped_migrations_are_pinned_and_contiguous(self):
        found = migrations.load_migrations(MIGRATIONS)
        self.assertEqual([m.version for m in found], list(range(1, len(found) + 1)))
        for m in found:
            self.assertIn(m.version, PINNED, f"pin the hash of new migration {m.path.name} in this test")
            self.assertEqual(normalised_sha256(m.path), PINNED[m.version], f"{m.path.name} was edited after release")

    def test_runner_builds_the_same_schema_as_the_pre_ga2_init(self):
        """Pre-GA-2 init() ran the whole DDL with executescript; the runner splits it into statements."""

        def schema(path):
            with closing(sqlite3.connect(path)) as c:
                objects = c.execute(
                    "SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name"
                ).fetchall()
                return objects, c.execute("PRAGMA user_version").fetchone()[0]

        with tempfile.TemporaryDirectory() as tmp:
            old = pathlib.Path(tmp) / "old.sqlite"
            with closing(sqlite3.connect(old)) as c:
                ddl = (MIGRATIONS / "0001_initial.sql").read_text(encoding="utf-8")
                c.executescript("BEGIN;" + ddl + "\nPRAGMA user_version=1; COMMIT;")
            saved = state.DATA
            self.addCleanup(setattr, state, "DATA", saved)
            state.DATA = pathlib.Path(tmp) / "new"
            first = pathlib.Path(tmp) / "first"
            first.mkdir()
            shutil.copy(MIGRATIONS / "0001_initial.sql", first)
            migrations.migrate(migrations_dir=first)
            new_objects, new_version = schema(state.DATA / "workspace.sqlite")
            old_objects, old_version = schema(old)
            self.assertEqual(new_version, old_version)
            self.assertEqual(new_objects, old_objects)
            self.assertGreater(len(new_objects), 20)

    def test_runtime_no_longer_reads_the_spec_document(self):
        sources = [ROOT / "app.py", *sorted((ROOT / "launch_control").rglob("*.py"))]
        self.assertGreater(len(sources), 10)
        for path in sources:
            self.assertNotIn("schema.sql", path.read_text(encoding="utf-8"), path.name)


class MigrationRunnerTests(AppTestCase):
    """Runs on a v1 database with data, and a migrations folder that starts with only 0001."""

    data_subdir = "données 空白 data"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.mig = pathlib.Path(tmp.name) / "migrations"
        self.mig.mkdir()
        shutil.copy(MIGRATIONS / "0001_initial.sql", self.mig)
        with mock.patch.object(migrations, "MIGRATIONS", self.mig):
            super().setUp()  # creates the database
        p = self.project("Upgrade me")
        self.t = self.task(p, title="Keep this title")
        self.task(p, title="Second", dependencies=[self.t])
        self.before = self.counts(state.DATA / "workspace.sqlite")

    # Helpers -------------------------------------------------------------
    def add(self, name, sql):
        (self.mig / name).write_text(sql, encoding="utf-8")

    def counts(self, path):
        with closing(sqlite3.connect(path)) as c:
            tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            return {t: c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}

    def version(self, path=None):
        with closing(sqlite3.connect(path or state.DATA / "workspace.sqlite")) as c:
            return c.execute("PRAGMA user_version").fetchone()[0]

    def columns(self, table="tasks"):
        with closing(sqlite3.connect(state.DATA / "workspace.sqlite")) as c:
            return [r[1] for r in c.execute(f"PRAGMA table_info({table})")]

    def backups(self):
        folder = state.DATA / "backups"
        return sorted(folder.glob("pre-migration-*.sqlite")) if folder.is_dir() else []

    def assert_unchanged(self):
        self.assertEqual(self.version(), 1)
        self.assertNotIn("test_flag", self.columns())
        self.assertEqual(self.counts(state.DATA / "workspace.sqlite"), self.before)

    # Current version ------------------------------------------------------
    def test_current_database_is_left_alone_without_backup(self):
        result = migrations.migrate(migrations_dir=self.mig)
        self.assertEqual((result["from"], result["to"], result["backup"]), (1, 1, None))
        self.assertEqual(self.backups(), [])

    def test_fresh_database_gets_latest_version_without_backup(self):
        (state.DATA / "workspace.sqlite").unlink()
        for extra in ("-wal", "-shm"):
            (state.DATA / ("workspace.sqlite" + extra)).unlink(missing_ok=True)
        self.add("0002_flag.sql", ADD_COLUMN)
        result = migrations.migrate(migrations_dir=self.mig)
        self.assertEqual((result["from"], result["to"], result["backup"]), (0, 2, None))
        self.assertIn("test_flag", self.columns())
        self.assertEqual(self.backups(), [], "an empty database has nothing to back up")

    # Upgrade --------------------------------------------------------------
    def test_upgrade_backs_up_first_and_preserves_data(self):
        self.add("0002_flag.sql", ADD_COLUMN)
        self.add("0003_index.sql", "CREATE INDEX idx_tasks_flag ON tasks(project_id, test_flag);\n")
        result = migrations.migrate(migrations_dir=self.mig)
        self.assertEqual((result["from"], result["to"]), (1, 3))
        self.assertEqual(self.version(), 3)
        self.assertIn("test_flag", self.columns())
        self.assertEqual(self.counts(state.DATA / "workspace.sqlite"), self.before)
        with repository.db() as c:
            self.assertEqual(
                c.execute("SELECT title FROM tasks WHERE id=?", (self.t,)).fetchone()[0], "Keep this title"
            )
        [backup] = self.backups()
        self.assertEqual(backup.name, result["backup"])
        self.assertIn("v1-to-v3", backup.name)
        self.assertEqual(self.version(backup), 1, "backup is the pre-migration state")
        self.assertEqual(self.counts(backup), self.before)
        with closing(sqlite3.connect(backup)) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_init_runs_pending_migrations(self):
        self.add("0002_flag.sql", ADD_COLUMN)
        saved = migrations.MIGRATIONS
        self.addCleanup(setattr, migrations, "MIGRATIONS", saved)
        migrations.MIGRATIONS = self.mig
        backup_svc.init()
        self.assertEqual(self.version(), 2)
        self.assertEqual(len(self.backups()), 1)
        backup_svc.init()
        self.assertEqual(len(self.backups()), 1, "no backup when nothing is pending")

    def test_failing_step_rolls_back_the_whole_upgrade(self):
        self.add("0002_flag.sql", ADD_COLUMN)
        self.add("0003_broken.sql", "CREATE TABLE ok_table (id TEXT);\nSELECT * FROM no_such_table;\n")
        with self.assertRaises(migrations.MigrationError) as e:
            migrations.migrate(migrations_dir=self.mig)
        self.assertIn("0003_broken.sql", str(e.exception))
        self.assert_unchanged()
        self.assertNotIn("ok_table", self.counts(state.DATA / "workspace.sqlite"))
        self.assertEqual(len(self.backups()), 1, "the backup taken before the attempt is kept")
        self.assertIn("backup", str(e.exception).lower())

    def test_foreign_key_violation_rolls_back(self):
        self.add(
            "0002_orphan.sql",
            "PRAGMA defer_foreign_keys=ON;\n"
            "INSERT INTO milestones(id, project_id, title, acceptance_criteria) VALUES ('m', 'missing', 't', 'a');\n",
        )
        with self.assertRaises(migrations.MigrationError) as e:
            migrations.migrate(migrations_dir=self.mig)
        self.assertIn("foreign key", str(e.exception).lower())
        self.assert_unchanged()

    def test_backup_failure_prevents_migration(self):
        self.add("0002_flag.sql", ADD_COLUMN)
        (state.DATA / "backups").write_text("not a folder")  # backup cannot be written
        with self.assertRaises(migrations.MigrationError) as e:
            migrations.migrate(migrations_dir=self.mig)
        self.assertIn("backup", str(e.exception).lower())
        self.assert_unchanged()

    # Refusals ---------------------------------------------------------------
    def test_newer_database_is_refused_without_backup(self):
        with repository.db() as c:
            c.execute("PRAGMA user_version=7")
        with self.assertRaises(RuntimeError) as e:
            migrations.migrate(migrations_dir=self.mig)
        self.assertIn("Unsupported database version", str(e.exception))
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.version(), 7)

    def test_non_launch_control_database_is_refused(self):
        path = state.DATA / "workspace.sqlite"
        for p in [path, path.with_name("workspace.sqlite-wal"), path.with_name("workspace.sqlite-shm")]:
            p.unlink(missing_ok=True)
        with closing(sqlite3.connect(path)) as c:
            c.execute("CREATE TABLE something_else (x)")
            c.commit()
        with self.assertRaises(migrations.MigrationError):
            migrations.migrate(migrations_dir=self.mig)
        self.assertEqual(self.counts(path), {"something_else": 0})
        self.assertEqual(self.version(path), 0)

    def test_invalid_migration_sets_are_rejected_before_any_change(self):
        cases = {
            "gap": [("0003_gap.sql", ADD_COLUMN)],
            "duplicate": [("0002_a.sql", ADD_COLUMN), ("0002_b.sql", ADD_COLUMN)],
            "bad name": [("2_flag.sql", ADD_COLUMN)],
            "transaction control": [("0002_tx.sql", "BEGIN;\n" + ADD_COLUMN + "COMMIT;\n")],
            "empty": [("0002_empty.sql", "-- nothing\n")],
        }
        for label, files in cases.items():
            with self.subTest(label):
                for f in self.mig.glob("*.sql"):
                    if f.name != "0001_initial.sql":
                        f.unlink()
                for name, sql in files:
                    self.add(name, sql)
                with self.assertRaises(migrations.MigrationError):
                    migrations.migrate(migrations_dir=self.mig)
                self.assert_unchanged()
                self.assertEqual(self.backups(), [])

    def test_missing_migrations_folder(self):
        with self.assertRaises(migrations.MigrationError):
            migrations.migrate(migrations_dir=self.mig / "absent")
        self.assert_unchanged()


class UpgradeToV2Tests(AppTestCase):
    """LC-08d: the first upgrade of a released schema, on a populated synthetic v1 database."""

    data_subdir = "données 空白 data"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        v1 = pathlib.Path(tmp.name) / "v1"
        v1.mkdir()
        shutil.copy(MIGRATIONS / "0001_initial.sql", v1)
        with mock.patch.object(migrations, "MIGRATIONS", v1):
            super().setUp()
        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.c.post("/api/v1/imports/preview", json={"archive": archive}).json()["digest"]
        r = self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": digest})
        self.assertEqual(r.status_code, 201, r.text)
        self.p = r.json()["id"]
        with repository.db() as c:  # nothing wrote these before v3 to v6, but the tables were there
            c.execute("INSERT INTO weekly_reviews (id,project_id,week_start) VALUES ('w',?,'2027-03-08')", (self.p,))
            c.execute("INSERT INTO risks (id,project_id,title,status) VALUES ('old',?,'Old risk','open')", (self.p,))
            c.execute("INSERT INTO content_items (id,project_id,title) VALUES ('c',?,'Old idea')", (self.p,))
            c.execute("INSERT INTO posts (id,project_id,content_id,platform) VALUES ('p',?,'c','Old')", (self.p,))
            c.execute("INSERT INTO release_checks (id,project_id,title) VALUES ('r',?,'Old check')", (self.p,))
            c.execute("UPDATE projects SET actual_release_date='2027-06-10' WHERE id=?", (self.p,))
        self.live = state.DATA / "workspace.sqlite"
        self.before = self.dump(self.live)
        self.assertEqual((self.before["version"], len(self.before["milestones"])), (1, 9))

    def dump(self, path):
        """Every row of every table, without the new columns."""
        with closing(sqlite3.connect(path)) as c:
            c.row_factory = sqlite3.Row
            tables = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            out = {t: [dict(r) for r in c.execute(f'SELECT * FROM "{t}" ORDER BY rowid')] for t in tables}
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            version = c.execute("PRAGMA user_version").fetchone()[0]
        for m in out["milestones"]:
            self.assertIsNone(m.pop("relative_days", None))
        for r in out["risks"]:
            self.assertIsNone(r.pop("rationale", None))
        for r in out["weekly_reviews"]:
            self.assertIsNone(r.pop("minutes_worked", None))
        for r in out["posts"]:
            self.assertIsNone(r.pop("timezone", None))
        for r in out["projects"]:
            planned = r.pop("planned_release_date", None)
            if version >= 7:  # LC-15b: what was stored as the release day is the planned one
                self.assertIsNone(r["actual_release_date"])
                r["actual_release_date"] = planned
        for r in out["release_checks"]:
            self.assertEqual((r.pop("kind", "gate"), r.pop("relative_days", None)), ("gate", None))
        return {**out, "version": version}

    def saved(self):
        return list((state.DATA / "backups").glob("pre-migration-v1-to-v7-*.sqlite"))

    def test_every_row_survives_and_the_backup_is_the_old_database(self):
        result = backup_svc.init()
        self.assertEqual((result["from"], result["to"]), (1, 7))
        self.assertEqual(self.dump(self.live), {**self.before, "version": 7})
        [copy] = self.saved()
        self.assertEqual(self.dump(copy), self.before)
        gates = self.c.get(f"/api/v1/projects/{self.p}/milestones").json()["items"]
        self.assertEqual({(g["relative_days"], g["tentative"]) for g in gates}, {(None, None)})
        patch = {"revision": gates[0]["revision"], "relative_days": 30, "target_month": None}
        r = self.c.patch(f"/api/v1/projects/{self.p}/milestones/{gates[0]['id']}", json=patch)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(backup_svc.init()["backup"], "nothing is pending the second time")

    def test_an_interrupted_upgrade_leaves_v1_and_the_next_start_finishes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = pathlib.Path(tmp) / "migrations"
            shutil.copytree(MIGRATIONS, broken)
            path = broken / "0002_milestone_relative_days.sql"
            path.write_text(path.read_text(encoding="utf-8") + "SELECT * FROM no_such_table;\n", encoding="utf-8")
            with self.assertRaises(migrations.MigrationError):
                migrations.migrate(migrations_dir=broken)
        self.assertEqual(self.dump(self.live), self.before)
        self.assertEqual(len(self.saved()), 1)
        backup_svc.init()
        self.assertEqual(self.dump(self.live), {**self.before, "version": 7})

    def test_a_v1_backup_can_be_restored(self):
        name = self.c.post("/api/v1/backups", json={}).json()["filename"]
        backup_svc.init()
        v = self.c.post("/api/v1/restore/preview", json={"filename": name}).json()
        self.assertEqual((v["version"], v["upgraded_to"], v["counts"]["milestones"]), (1, 7, 9))
        r = self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.dump(self.live), {**self.before, "version": 7})

    def test_stored_release_days_become_planned_days(self):
        """D-062: also for past days and archived projects. No date that is counted from the release moves."""
        days = {"past": "2020-02-29", "future": "2190-01-01", "archived": "2020-01-01", "none": None}
        with closing(sqlite3.connect(self.live)) as c, c:
            for i, when in days.items():
                c.execute(
                    "INSERT INTO projects (id,name,currency,actual_release_date,archived_at) VALUES (?,?,'USD',?,?)",
                    (i, i, when, "2026-01-01 00:00:00" if i == "archived" else None),
                )
            c.execute(
                "INSERT INTO tasks (id,project_id,title,status,relative_days,due_date)"
                " VALUES ('t','past','T','not_started',1,'2020-03-01')"
            )
        backup_svc.init()
        with closing(sqlite3.connect(self.live)) as c:
            found = c.execute("SELECT id,planned_release_date,actual_release_date,revision FROM projects").fetchall()
            self.assertEqual({r[0]: r[1:] for r in found if r[0] in days}, {i: (d, None, 1) for i, d in days.items()})
        task = self.get_task("past", "t")
        self.assertEqual((task["due_date"], task["tentative"]), ("2020-03-01", None))
        r = self.c.post("/api/v1/projects/past/rebaseline/preview", json={"actual_release_date": "2020-02-29"})
        self.assertEqual((r.status_code, r.json()["total"]), (200, 0))


if __name__ == "__main__":
    unittest.main()
