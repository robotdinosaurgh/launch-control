"""GA-8 import hardening (F10, LC-07): canonical digest and clone, source validation with field
paths, unknown-field warnings, imported status rules (D-019), single-folder archives, namespaces,
and backups only for imports that are committed. Synthetic fixture only."""

import base64
import hashlib
import io
import json
import zipfile
from unittest import mock

from support import AppTestCase
from launch_control import state
from launch_control import repository
from launch_control.services import backups as backup_svc
from launch_control.services import importer as import_svc
from fixtures import synthetic_phase1 as fx

URL = "/api/v1/imports/preview"
COMMIT_URL = "/api/v1/imports/commit"


def b64(data):
    return base64.b64encode(data).decode()


class ImportCase(AppTestCase):
    def preview(self, archive, **extra):
        return self.c.post(URL, json={"archive": b64(archive), **extra})

    def commit(self, archive, **extra):
        pv = self.preview(archive, **extra)
        self.assertEqual(pv.status_code, 200, pv.text)
        r = self.c.post(COMMIT_URL, json={"archive": b64(archive), "digest": pv.json()["digest"], **extra})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def backups(self):
        folder = state.DATA / "backups"
        return sorted(folder.iterdir()) if folder.exists() else []

    def rows(self, sql, args=()):
        with repository.db() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def assert_rejected(self, archive, field=None, status=422):
        r = self.preview(archive)
        self.assertEqual(r.status_code, status, r.text)
        body = r.json()
        self.assertEqual(set(body), {"code", "message", "field_errors", "request_id"})
        if field is not None:
            self.assertIn(field, [e["field"] for e in body["field_errors"]], body)
        self.assertEqual(self.db_count("projects"), 0)
        return body


class CanonicalDigestTests(ImportCase):
    def test_repacked_archive_is_a_duplicate(self):
        first = self.commit(fx.build_archive())
        backups = len(self.backups())
        variants = {
            "extra README": fx.build_archive(extra_files={"README.md": "read me"}),
            "stored, not deflated": fx.build_archive(compression=zipfile.ZIP_STORED),
            "key order and whitespace": fx.build_archive(
                project_json_text=json.dumps(fx.build_source(), sort_keys=True, separators=(",", ":"))
            ),
            "wrapped in a folder": fx.build_archive(folder="Example"),
        }
        for name, archive in variants.items():
            with self.subTest(name):
                r = self.preview(archive)
                self.assertEqual(r.status_code, 200, r.text)
                self.assertTrue(r.json()["duplicate"])
                self.assertEqual(r.json()["id"], first["id"])
                self.assertEqual(r.json()["digest"], first["digest"])
        # Committing a duplicate without clone changes nothing and takes no backup.
        archive = variants["extra README"]
        r = self.c.post(COMMIT_URL, json={"archive": b64(archive), "digest": first["digest"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["duplicate"], r.json()["id"]), (True, first["id"]))
        self.assertEqual(self.db_count("projects"), 1)
        self.assertEqual(len(self.backups()), backups)

    def test_changed_content_is_not_a_duplicate(self):
        base = self.commit(fx.build_archive())["digest"]
        changed_task = fx.mutated_source(lambda s: s["tasks"][0].update(title="Renamed"))
        changed_guide = fx.build_archive(guides=False, extra_files={"01_Example_Guide_1.md": "changed"})
        for archive in [fx.build_archive(changed_task), changed_guide]:
            r = self.preview(archive)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertFalse(r.json()["duplicate"])
            self.assertNotEqual(r.json()["digest"], base)

    def test_project_imported_before_ga8_is_found_by_archive_digest(self):
        archive = fx.build_archive()
        p = self.project("Legacy")
        with repository.db() as c:  # pre-GA-8 rows store the SHA-256 of the whole ZIP
            c.execute(
                "INSERT INTO imports (id,project_id,digest,source_json) VALUES ('legacy',?,?,'{}')",
                (p, hashlib.sha256(archive).hexdigest()),
            )
        r = self.preview(archive)
        self.assertEqual((r.json()["duplicate"], r.json()["id"]), (True, p))

    def test_clone_imports_a_separate_copy(self):
        first = self.commit(fx.build_archive())
        pv = self.preview(fx.build_archive(), clone=True).json()
        self.assertFalse(pv["duplicate"])
        self.assertNotIn("id", pv)
        self.assertEqual(self.db_count("projects"), 1, "a clone preview writes nothing")
        second = self.commit(fx.build_archive(), clone=True)
        self.assertNotEqual(second["id"], first["id"])
        self.assertEqual(self.db_count("tasks"), 134)
        event = self.rows(
            "SELECT detail_json FROM audit_events WHERE project_id=? AND action='project.imported'", (second["id"],)
        )
        self.assertEqual(json.loads(event[0]["detail_json"])["clone_of"], first["id"])
        # A later preview still finds the first project.
        self.assertEqual(self.preview(fx.build_archive()).json()["id"], first["id"])

    def test_clone_must_be_boolean(self):
        r = self.preview(fx.build_archive(), clone="yes")
        self.assertEqual(r.status_code, 422)


class SourceValidationTests(ImportCase):
    def test_preview_shape_for_a_clean_archive(self):
        v = self.preview(fx.build_archive()).json()
        self.assertEqual(set(v), {"duplicate", "counts", "resources", "digest", "warnings"})
        self.assertEqual((v["duplicate"], v["warnings"]), (False, []))
        self.assertEqual(len(v["digest"]), 64)

    def test_invalid_types_are_422_with_field_paths(self):
        cases = {
            "project.studio": lambda s: s["project"].update(studio={"x": 1}),
            "project.budget_min": lambda s: s["project"].update(budget_min="250"),
            "project.budget_max": lambda s: s["project"].update(budget_max=-1),
            "project.currency": lambda s: s["project"].update(currency=True),
            "project.release_window": lambda s: s["project"].update(release_window=["2031-06"]),
            "project.release_window.1": lambda s: s["project"].update(release_window=["2031-06", "2031-13"]),
            "project.platforms": lambda s: s["project"].update(platforms="Windows"),
            "project.name": lambda s: s["project"].update(name="   "),
            "milestones.2.status": lambda s: s["milestones"][2].update(status=1),
            "milestones.0.title": lambda s: s["milestones"][0].pop("title"),
            "months.0.month": lambda s: s["months"][0].update(month=202601),
            "tasks.3.priority": lambda s: s["tasks"][3].update(priority="P9"),
            "tasks.3.status": lambda s: s["tasks"][3].update(status="todo"),
            "tasks.4.estimated_hours": lambda s: s["tasks"][4].update(estimated_hours=True),
            "tasks.5.dependencies.0": lambda s: s["tasks"][5].update(dependencies=[{"id": "T001"}]),
            "tasks.6.gate": lambda s: s["tasks"][6].update(gate=7),
            "tasks.7.month": lambda s: s["tasks"][7].update(month="２０３０-01"),
            "tasks.8.workstream": lambda s: s["tasks"][8].update(workstream="w" * 101),
            "recurring_tasks.0.cadence": lambda s: s["recurring_tasks"][0].update(cadence=""),
            "notes": lambda s: s.update(notes="one note"),
            "project": lambda s: s.update(project=[]),
            "tasks": lambda s: s.pop("tasks"),
        }
        for field, mutate in cases.items():
            with self.subTest(field):
                self.assert_rejected(fx.build_archive(fx.mutated_source(mutate)), field)

    def test_reference_errors_name_the_record(self):
        cases = {
            "tasks.0.gate": lambda s: s["tasks"][0].update(gate="G99"),
            "tasks.5.dependencies": lambda s: s["tasks"][5]["dependencies"].append("NOPE"),
            "tasks.9.dependencies": lambda s: s["tasks"][9]["dependencies"].append(s["tasks"][9]["id"]),
            "tasks.10.dependencies": lambda s: s["tasks"][10]["dependencies"].append("T010"),
            "tasks.1.id": lambda s: s["tasks"][1].update(id="T001"),
            "tasks.1.project_id": lambda s: s["tasks"][1].update(project_id="OTHER"),
            "milestones.1.id": lambda s: s["milestones"][1].update(id="G1"),
            "months.1.month": lambda s: s["months"][1].update(month=s["months"][0]["month"]),
            "recurring_tasks.1.id": lambda s: s["recurring_tasks"][1].update(id="R1"),
        }
        for field, mutate in cases.items():
            with self.subTest(field):
                self.assert_rejected(fx.build_archive(fx.mutated_source(mutate)), field)

    def test_month_rules_are_blocking_errors(self):
        """D-031 (independent review L2; spec 02): months are consecutive and cover the plan."""

        def swap(s):
            s["months"][2], s["months"][3] = s["months"][3], s["months"][2]

        cases = {
            "project.release_window": lambda s: s["project"].update(release_window=["2031-07", "2031-06"]),
            "months.5.month": lambda s: s["months"].pop(5),
            "months.2.month": swap,
            "tasks.3.month": lambda s: s["tasks"][3].update(month="2029-12"),
        }
        for field, mutate in cases.items():
            with self.subTest(field):
                self.assert_rejected(fx.build_archive(fx.mutated_source(mutate)), field)

    def test_month_rules_allow_a_one_month_window_and_unscheduled_tasks(self):
        def mutate(s):
            s["project"].update(release_window=["2031-06", "2031-06"])
            s["tasks"][3].update(month="")

        self.assertEqual(self.preview(fx.build_archive(fx.mutated_source(mutate))).status_code, 200)

    def test_non_json_constants_and_duplicate_keys_are_refused(self):
        text = json.dumps(fx.build_source()).replace('"estimated_hours": 1,', '"estimated_hours": NaN,', 1)
        self.assertIn("NaN", text)
        self.assertIn("NaN", self.assert_rejected(fx.build_archive(project_json_text=text))["message"])
        body = self.assert_rejected(fx.build_archive(project_json_text='{"a":1,"a":2}'))
        self.assertIn("Duplicate JSON key", body["message"])

    def test_top_level_must_be_an_object_with_version_1_0(self):
        for text in ["[]", '"x"', '{"schema_version": 1.0}']:
            with self.subTest(text):
                self.assert_rejected(fx.build_archive(project_json_text=text), "schema_version")

    def test_utf8_bom_is_accepted(self):
        text = "\ufeff" + json.dumps(fx.build_source())
        r = self.preview(fx.build_archive(project_json_text=text))
        self.assertEqual(r.status_code, 200, r.text)

    def test_nullable_source_fields(self):
        def mutate(s):
            s["project"].update(studio=None, engine=None, north_star=None, preferred_release="")
            s["tasks"][0].update(estimated_hours=None, gate=None, month="", workstream=None)

        p = self.commit(fx.build_archive(fx.mutated_source(mutate)))["id"]
        t = next(t for t in self.detail(p)["tasks"] if t["external_id"] == "T001")
        self.assertEqual((t["estimate_minutes"], t["milestone_id"], t["planning_month"]), (None, None, None))
        self.assertIsNone(self.detail(p)["project"]["preferred_release_month"])


class CurrencyTests(ImportCase):
    """D-029 (independent review M2): budgets convert with the currency exponent, exactly; a 3-letter
    uppercase code is required; extra decimals and budget_min > budget_max refuse the import."""

    def imported_budget(self, **project):
        p = self.commit(fx.build_archive(fx.mutated_source(lambda s: s["project"].update(**project))))["id"]
        [row] = self.rows("SELECT currency,budget_min_minor,budget_max_minor FROM projects WHERE id=?", (p,))
        return row["currency"], row["budget_min_minor"], row["budget_max_minor"]

    def rejected(self, field, **project):
        archive = fx.build_archive(fx.mutated_source(lambda s: s["project"].update(**project)))
        return self.assert_rejected(archive, field)

    def test_exponent_per_currency(self):
        cases = [
            (dict(currency="USD", budget_min=12.50, budget_max=750), ("USD", 1250, 75000)),
            (dict(currency="USD", budget_min=0.1, budget_max=0.29), ("USD", 10, 29)),
            (dict(currency="EUR", budget_min=0, budget_max=99999999.99), ("EUR", 0, 9999999999)),
            (dict(currency="JPY", budget_min=1000, budget_max=2500), ("JPY", 1000, 2500)),
            (dict(currency="KRW", budget_min=1e6, budget_max=1e6), ("KRW", 1000000, 1000000)),
            (dict(currency="BHD", budget_min=1.125, budget_max=2), ("BHD", 1125, 2000)),
            (dict(currency="CLF", budget_min=0.0001, budget_max=1), ("CLF", 1, 10000)),
        ]
        for project, expected in cases:
            with self.subTest(project):
                with repository.db() as c:
                    c.execute("DELETE FROM imports")  # each case is a fresh import, not a duplicate
                self.assertEqual(self.imported_budget(**project), expected)

    def test_more_decimals_than_the_currency_allows_is_refused(self):
        for field, project in [
            ("project.budget_max", dict(currency="USD", budget_min=0, budget_max=0.125)),
            ("project.budget_min", dict(currency="JPY", budget_min=1000.5, budget_max=2000)),
            ("project.budget_min", dict(currency="BHD", budget_min=1.0005, budget_max=2)),
        ]:
            with self.subTest(project):
                body = self.rejected(field, **project)
                self.assertIn(project["currency"], body["message"])

    def test_currency_code_must_be_three_uppercase_letters_with_minor_units(self):
        for code in ["usd", "US", "USDX", "dollars!!", "", "U$D", "XAU", "XXX"]:
            with self.subTest(code):
                self.rejected("project.currency", currency=code)

    def test_budget_min_above_max_is_refused(self):
        body = self.rejected("project.budget_min", budget_min=500, budget_max=100)
        self.assertIn("budget_max", body["message"])
        self.assertEqual(self.imported_budget(budget_min=100, budget_max=100)[1:], (10000, 10000))

    def test_numbers_that_lose_precision_in_parsing_are_refused(self):
        text = json.dumps(fx.build_source()).replace('"budget_min": 250', '"budget_min": 250.000000000000000001', 1)
        self.assertIn("250.000000000000000001", text)
        body = self.assert_rejected(fx.build_archive(project_json_text=text))
        self.assertIn("250.000000000000000001", body["message"])


class WarningTests(ImportCase):
    def test_unknown_fields_are_reported_and_kept(self):
        def mutate(s):
            s["exported_by"] = "tool"
            s["project"]["genre"] = "puzzle"
            for t in s["tasks"][:3]:
                t["color"] = "red"
            s["milestones"][0]["owner"] = "me"

        src = fx.mutated_source(mutate)
        text = json.dumps(src, indent=1)
        v = self.preview(fx.build_archive(project_json_text=text)).json()
        unknown = {w["field"]: w["count"] for w in v["warnings"] if w["code"] == "unknown_field"}
        self.assertEqual(unknown, {"exported_by": 1, "project.genre": 1, "tasks[].color": 3, "milestones[].owner": 1})
        self.assertTrue(all(w["message"] for w in v["warnings"]))
        p = self.commit(fx.build_archive(project_json_text=text))["id"]
        stored = self.rows("SELECT source_json, source_namespace FROM imports WHERE project_id=?", (p,))[0]
        self.assertEqual(stored["source_json"], text, "the original project.json text is kept")
        self.assertEqual(stored["source_namespace"], "phase1")

    def test_files_that_are_not_imported_are_listed(self):
        v = self.preview(fx.build_archive(extra_files={"README.md": "r", "Handbook.html": "h", "09_Extra.md": "x"}))
        ignored = [w for w in v.json()["warnings"] if w["code"] == "ignored_files"]
        self.assertEqual(ignored[0]["files"], ["09_Extra.md", "Handbook.html", "README.md"])
        self.assertEqual(v.json()["resources"], 8)


class ImportedStatusTests(ImportCase):
    """D-019: Phase I has no evidence, so gates start pending and done tasks start not started."""

    def test_gate_statuses_are_imported_as_pending_with_warnings_and_audit(self):
        def mutate(s):
            s["milestones"][0]["status"] = "passed"
            s["milestones"][1]["status"] = "banana"
            s["milestones"][2]["status"] = "deferred"

        archive = fx.build_archive(fx.mutated_source(mutate))
        v = self.preview(archive).json()
        resets = {w["field"]: w["message"] for w in v["warnings"] if w["code"] == "gate_status_reset"}
        self.assertEqual(set(resets), {"milestones.0.status", "milestones.1.status", "milestones.2.status"})
        self.assertIn("\u201cpassed\u201d", resets["milestones.0.status"])
        self.assertIn("unrecognised", resets["milestones.1.status"])
        p = self.commit(archive)["id"]
        gates = {g["external_id"]: g for g in self.detail(p)["milestones"]}
        self.assertTrue(all(g["status"] == "pending" for g in gates.values()))
        self.assertTrue(all(g["actual_date"] is None and g["evidence"] is None for g in gates.values()))
        events = self.rows(
            "SELECT entity_id, detail_json FROM audit_events WHERE project_id=? AND action='milestone.imported'", (p,)
        )
        by_gate = {e["entity_id"]: json.loads(e["detail_json"]) for e in events}
        self.assertEqual(by_gate[gates["G1"]["id"]], {"source_status": "passed", "status": "pending"})
        self.assertEqual(by_gate[gates["G2"]["id"]]["source_status"], "banana")
        self.assertEqual(len(by_gate), 3, "pending gates get no event")
        # The gate can then be passed through Review with evidence.
        g = gates["G1"]
        r = self.c.post(
            f"/api/v1/projects/{p}/milestones/{g['id']}/review",
            json={"decision": "passed", "evidence": "build 12", "review_note": "ok", "revision": g["revision"]},
        )
        self.assertEqual(r.status_code, 200, r.text)

    def test_done_tasks_are_imported_as_not_started(self):
        def mutate(s):
            s["tasks"][0]["status"] = "done"
            s["tasks"][1]["status"] = "in_progress"
            s["tasks"][2]["status"] = "canceled"
            s["tasks"][3]["status"] = "blocked"

        archive = fx.build_archive(fx.mutated_source(mutate))
        v = self.preview(archive).json()
        resets = [w["field"] for w in v["warnings"] if w["code"] == "task_status_reset"]
        self.assertEqual(resets, ["tasks.0.status"])
        p = self.commit(archive)["id"]
        status = {t["external_id"]: t["status"] for t in self.detail(p)["tasks"]}
        self.assertEqual(
            [status[i] for i in ["T001", "T002", "T003", "T004"]], ["not_started", "in_progress", "canceled", "blocked"]
        )
        self.assertFalse([t for t in self.detail(p)["tasks"] if t["status"] == "done"])
        events = self.rows("SELECT detail_json FROM audit_events WHERE project_id=? AND action='task.imported'", (p,))
        self.assertEqual(
            [json.loads(e["detail_json"]) for e in events], [{"source_status": "done", "status": "not_started"}]
        )

    def test_a_clean_import_audits_only_the_import(self):
        p = self.commit(fx.build_archive())["id"]
        actions = [r["action"] for r in self.rows("SELECT action FROM audit_events WHERE project_id=?", (p,))]
        self.assertEqual(actions, ["project.imported"])


class ArchiveLayoutTests(ImportCase):
    def test_single_top_level_folder_is_accepted(self):
        for entry in (True, False):
            with self.subTest(folder_entry=entry):
                r = self.preview(fx.build_archive(folder="Phase I export", folder_entry=entry))
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(r.json()["counts"]["tasks"], 67)
                self.assertEqual(r.json()["resources"], 8)
                self.assertEqual(r.json()["warnings"], [])
        p = self.commit(fx.build_archive(folder="Phase I export"))["id"]
        self.assertEqual(len(self.detail(p)["resources"]), 8)

    def test_other_layouts_are_refused(self):
        def zipped(names):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for n in names:
                    z.writestr(n, json.dumps(fx.build_source()) if n.endswith("project.json") else "x")
            return buf.getvalue()

        cases = {
            "two folders deep": ["a/b/project.json"],
            "folder plus a root file": ["a/project.json", "README.md"],
            "two top-level folders": ["a/project.json", "b/01_Guide.md"],
            "dot-dot folder": ["../project.json"],
            "absolute path": ["/project.json"],
            "drive folder": ["C:/project.json"],
        }
        for name, names in cases.items():
            with self.subTest(name):
                self.assert_rejected(zipped(names))

    def test_safe_nested_entries_are_ignored_and_listed(self):
        """D-031 (independent review L3): files in subfolders are never read; safe ones are listed as not
        imported, like extra top-level files, instead of refusing the archive."""
        extra = {"guides/readme.txt": "x", "notes/sub/a.md": "y", "notes/01_Fake_guide.md": "z"}
        for folder in (None, "Phase I export"):
            with self.subTest(folder=folder):
                v = self.preview(fx.build_archive(extra_files=extra, folder=folder)).json()
                self.assertEqual((v["counts"]["tasks"], v["resources"]), (67, 8))
                [w] = [w for w in v["warnings"] if w["code"] == "ignored_files"]
                self.assertEqual(w["files"], sorted(extra))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("a/project.json", json.dumps(fx.build_source()))
            z.writestr("a/sub/", "")
        self.assertEqual(self.preview(buf.getvalue()).status_code, 200)
        p = self.commit(fx.build_archive(extra_files=extra))["id"]
        self.assertEqual(len(self.detail(p)["resources"]), 8)

    def test_unsafe_entries_are_named(self):
        for name in ["../evil.md", "C:evil.md", "sub/../evil.md"]:
            with self.subTest(name):
                body = self.assert_rejected(fx.build_archive(extra_files={name: "x"}))
                self.assertIn(name, body["message"])

    def test_missing_project_json_is_named(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("folder/01_Guide.md", "x")
        self.assertIn("project.json", self.assert_rejected(buf.getvalue())["message"])


class NamespaceTests(ImportCase):
    def test_every_imported_record_uses_the_phase1_namespace(self):
        p = self.commit(fx.build_archive())["id"]
        for table in ["milestones", "months", "recurrences", "tasks", "resources", "imports"]:
            with self.subTest(table):
                found = self.rows(f"SELECT DISTINCT source_namespace FROM {table} WHERE project_id=?", (p,))
                self.assertEqual(found, [{"source_namespace": "phase1"}])
        d = self.detail(p)
        self.assertEqual(sorted(m["external_id"] for m in d["months"]), fx.months())
        self.assertEqual(sorted(r["external_id"] for r in d["recurrences"]), ["R1", "R2", "R3", "R4", "R5"])
        self.assertEqual(sorted(r["external_id"] for r in d["resources"]), sorted(fx.guide_files()))


class BackupTests(ImportCase):
    def test_rejected_commits_take_no_backup(self):
        good = fx.build_archive()
        cyclic = fx.build_archive(fx.mutated_source(lambda s: s["tasks"][0]["dependencies"].append("T067")))
        cyclic_digest = import_svc.canonical_digest(*self._parsed(cyclic))
        attempts = [
            {"archive": b64(good), "digest": "0" * 64},
            {"archive": b64(good)},
            {"archive": b64(cyclic), "digest": cyclic_digest},
            {
                "archive": b64(fx.build_archive(fx.mutated_source(lambda s: s["tasks"][0].update(priority="P9")))),
                "digest": "0" * 64,
            },
            {"archive": b64(b"not a zip"), "digest": "0" * 64},
        ]
        for body in attempts:
            with self.subTest(body=sorted(body)):
                r = self.c.post(COMMIT_URL, json=body)
                self.assertIn(r.status_code, (409, 422), r.text)
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.db_count("projects"), 0)

    def _parsed(self, archive):
        _, src, guides, _, _ = import_svc.load_import(b64(archive))
        return src, guides

    def test_committed_import_backs_up_the_state_before_it(self):
        self.project("Existing")
        result = self.commit(fx.build_archive())
        files = self.backups()
        self.assertEqual([f.name for f in files], [result["backup"]])
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(files[0])) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM projects").fetchone()[0], 1)
            self.assertEqual(c.execute("SELECT count(*) FROM tasks").fetchone()[0], 0)

    def test_failed_backup_imports_nothing(self):
        archive = fx.build_archive()
        digest = self.preview(archive).json()["digest"]
        with mock.patch.object(backup_svc, "backup", side_effect=OSError("disk full")):
            r = self.c.post(COMMIT_URL, json={"archive": b64(archive), "digest": digest})
        self.assertEqual(r.status_code, 500)
        self.assertIn("nothing was imported", r.json()["message"])
        for table in ["projects", "tasks", "imports", "audit_events"]:
            self.assertEqual(self.db_count(table), 0, table)


if __name__ == "__main__":
    import unittest

    unittest.main()
