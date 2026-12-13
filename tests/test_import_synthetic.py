"""LC-07 Phase I importer, exercised with the synthetic fixture (no private data)."""

import base64
import io
import zipfile

from support import AppTestCase
from launch_control import state
from fixtures import synthetic_phase1 as fx

URL = "/api/v1/imports/preview"
COMMIT_URL = "/api/v1/imports/commit"


def b64(data):
    return base64.b64encode(data).decode()


class SyntheticImportTests(AppTestCase):
    def preview(self, archive_bytes):
        return self.c.post(URL, json={"archive": b64(archive_bytes)})

    def commit(self, archive_bytes):
        pv = self.preview(archive_bytes)
        self.assertEqual(pv.status_code, 200, pv.text)
        r = self.c.post(COMMIT_URL, json={"archive": b64(archive_bytes), "digest": pv.json()["digest"]})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def assert_rejected(self, archive_bytes, status=422):
        before = self.db_count("projects")
        r = self.preview(archive_bytes)
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual(self.db_count("projects"), before, "rejected import must leave no rows")
        return r

    # Fixture self-check --------------------------------------------------
    def test_fixture_has_documented_shape(self):
        src = fx.build_source()
        self.assertEqual(len(src["tasks"]), 67)
        self.assertEqual(len(src["milestones"]), 9)
        self.assertEqual(len(src["months"]), 19)
        self.assertEqual(len(src["recurring_tasks"]), 5)
        self.assertEqual(sum(len(t["dependencies"]) for t in src["tasks"]), 76)
        self.assertEqual(len(fx.guide_files()), 8)
        self.assertEqual(fx.build_archive(), fx.build_archive(), "fixture must be deterministic")

    # Preview / commit ----------------------------------------------------
    def test_preview_reports_counts_and_changes_nothing(self):
        r = self.preview(fx.build_archive())
        self.assertEqual(r.status_code, 200, r.text)
        v = r.json()
        self.assertEqual(v["counts"], {"tasks": 67, "milestones": 9, "months": 19, "recurring_tasks": 5})
        self.assertEqual(v["resources"], 8)
        self.assertNotIn("id", v)
        self.assertEqual(self.c.get("/api/v1/projects").json()["items"], [])
        for table in ["tasks", "milestones", "months", "recurrences", "resources", "imports", "task_dependencies"]:
            self.assertEqual(self.db_count(table), 0, table)

    def test_commit_imports_everything_with_mappings(self):
        p = self.commit(fx.build_archive())
        d = self.detail(p)
        self.assertEqual(len(d["tasks"]), 67)
        self.assertEqual(len(d["milestones"]), 9)
        self.assertEqual(len(d["months"]), 19)
        self.assertEqual(len(d["recurrences"]), 5)
        self.assertEqual(len(d["resources"]), 8)
        self.assertEqual(len(d["task_dependencies"]), 76)
        proj = d["project"]
        self.assertEqual(proj["external_id"], "EXAMPLE")
        self.assertEqual((proj["budget_min_minor"], proj["budget_max_minor"]), (25000, 75000))
        self.assertIsNone(proj["budget_minor"], "selected budget stays unset")
        self.assertEqual((proj["release_start_month"], proj["release_end_month"]), ("2031-06", "2031-07"))
        by_ext = {t["external_id"]: t for t in d["tasks"]}
        self.assertEqual(by_ext["T002"]["estimate_minutes"], 150)  # 2.5 h
        gates = {g["id"]: g["external_id"] for g in d["milestones"]}
        self.assertEqual(gates[by_ext["T001"]["milestone_id"]], "G1")
        self.assertIsNone(by_ext["T003"]["milestone_id"], "empty gate string means none")
        self.assertTrue(all(t["status"] == "not_started" for t in d["tasks"]))
        self.assertTrue(all(t["source_namespace"] == "phase1" for t in d["tasks"]))
        res = {r["filename"]: r for r in d["resources"]}
        self.assertEqual(res["01_Example_Guide_1.md"]["title"], "Example Guide 1")
        self.assertEqual(self.db_count("imports"), 1)

    def test_commit_takes_backup_first(self):
        self.commit(fx.build_archive())
        self.assertEqual(len(list((state.DATA / "backups").iterdir())), 1)

    def test_identical_archive_reimport_selects_existing_project(self):
        p = self.commit(fx.build_archive())
        r = self.preview(fx.build_archive())
        self.assertTrue(r.json()["duplicate"])
        self.assertEqual(r.json()["id"], p)
        self.assertEqual(self.db_count("tasks"), 67)

    def test_commit_requires_matching_preview_digest(self):
        r = self.c.post(COMMIT_URL, json={"archive": b64(fx.build_archive()), "digest": "0" * 64})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.db_count("projects"), 0)

    def test_two_imports_with_identical_external_ids_stay_isolated(self):
        a = self.commit(fx.build_archive())
        archive = fx.build_archive()
        pv = self.preview(archive).json()
        r = self.c.post(COMMIT_URL, json={"archive": b64(archive), "digest": pv["digest"], "clone": True})
        self.assertEqual(r.status_code, 201, r.text)
        b = r.json()["id"]
        self.assertNotEqual(a, b)
        ids_a = {t["id"] for t in self.detail(a)["tasks"]}
        ids_b = {t["id"] for t in self.detail(b)["tasks"]}
        self.assertFalse(ids_a & ids_b)
        for d in self.detail(b)["task_dependencies"]:
            self.assertIn(d["predecessor_id"], ids_b)

    # Rejections roll back ------------------------------------------------
    def test_rejects_duplicate_json_keys(self):
        self.assert_rejected(fx.build_archive(project_json_text='{"schema_version":"1.0","schema_version":"1.0"}'))

    def test_rejects_malformed_json(self):
        self.assert_rejected(fx.build_archive(project_json_text="{not json"))

    def test_rejects_unsupported_version(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s.update(schema_version="2.0"))))

    def test_rejects_missing_dependency_reference(self):
        self.assert_rejected(
            fx.build_archive(fx.mutated_source(lambda s: s["tasks"][5]["dependencies"].append("NOPE")))
        )

    def test_rejects_missing_gate_reference(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s["tasks"][0].update(gate="G99"))))

    def test_rejects_dependency_cycle(self):
        self.assert_rejected(
            fx.build_archive(fx.mutated_source(lambda s: s["tasks"][0]["dependencies"].append("T067")))
        )

    def test_rejects_duplicate_task_ids(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s["tasks"][1].update(id="T001"))))

    def test_rejects_foreign_project_task(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s["tasks"][1].update(project_id="OTHER"))))

    def test_rejects_negative_estimate(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s["tasks"][1].update(estimated_hours=-1))))

    def test_rejects_invalid_month(self):
        self.assert_rejected(fx.build_archive(fx.mutated_source(lambda s: s["months"][0].update(month="2026-13"))))

    def test_rejects_missing_project_json(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("01_Guide.md", "x")
        self.assert_rejected(buf.getvalue())

    def test_rejects_non_zip_and_bad_base64(self):
        self.assert_rejected(b"definitely not a zip")
        r = self.c.post(URL, json={"archive": "***"})
        self.assertEqual(r.status_code, 422)

    def test_rejects_unsafe_entry_names(self):
        # A safe nested file such as "sub/evil.md" is ignored and listed instead (D-031, review L3).
        # Python's zipfile reads a backslash in an entry name as "/" on Windows, so "sub\evil.md" is such
        # a nested file there: never read, listed as not imported.
        for name in ["../evil.md", "C:evil.md", "..", "sub/../evil.md", "sub//evil.md"]:
            with self.subTest(name=name):
                self.assert_rejected(fx.build_archive(extra_files={name: "x"}))

    def test_rejects_symlink_entry(self):
        buf = io.BytesIO(fx.build_archive())
        with zipfile.ZipFile(buf, "a") as z:
            info = zipfile.ZipInfo("link.md")
            info.external_attr = 0o120777 << 16
            z.writestr(info, "project.json")
        self.assert_rejected(buf.getvalue())

    def test_rejects_too_many_entries(self):
        self.assert_rejected(fx.build_archive(extra_files={f"f{i}.txt": "x" for i in range(100)}))

    def test_rejects_oversized_entry(self):
        self.assert_rejected(fx.build_archive(extra_files={"big.txt": "x" * 5_000_001}))
