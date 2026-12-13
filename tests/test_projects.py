"""GA-10 projects (F15, LC-04): archive and unarchive, minimal per-project JSON export, and a defined
order for the project list and project detail lists. Synthetic data only."""

import base64
import json

from fixtures import synthetic_phase1 as fx
from support import AppTestCase
from launch_control import state
from launch_control import repository
from launch_control import migrations
from launch_control.services import projects as project_svc


def b64(data):
    return base64.b64encode(data).decode()


class ProjectCase(AppTestCase):
    def revision(self, p):
        with repository.db() as c:
            return c.execute("SELECT revision FROM projects WHERE id=?", (p,)).fetchone()[0]

    def archive(self, p, rev=None):
        return self.c.post(f"/api/v1/projects/{p}/archive", json={"revision": rev or self.revision(p)})

    def unarchive(self, p, rev=None):
        return self.c.post(f"/api/v1/projects/{p}/unarchive", json={"revision": rev or self.revision(p)})

    def names(self, include_archived=False):
        url = "/api/v1/projects" + ("?include_archived=true" if include_archived else "")
        r = self.c.get(url)
        self.assertEqual(r.status_code, 200, r.text)
        return [p["name"] for p in r.json()["items"]]

    def export(self, p):
        r = self.c.get(f"/api/v1/exports/{p}")
        self.assertEqual(r.status_code, 200, r.text)
        return r

    def audit_actions(self, p):
        with repository.db() as c:
            return [r[0] for r in c.execute("SELECT action FROM audit_events WHERE project_id=? ORDER BY rowid", (p,))]

    def import_fixture(self):
        archive = b64(fx.build_archive())
        pv = self.c.post("/api/v1/imports/preview", json={"archive": archive})
        self.assertEqual(pv.status_code, 200, pv.text)
        r = self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": pv.json()["digest"]})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]


class ArchiveTests(ProjectCase):
    def test_archive_hides_project_keeps_rows_and_unarchive_restores(self):
        a, b = self.project("Alpha"), self.project("Beta")
        t = self.task(a, title="kept")
        rev = self.revision(a)
        r = self.archive(a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["revision"], rev + 1)
        self.assertRegex(r.json()["archived_at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertEqual(self.names(), ["Beta"])
        self.assertEqual(self.names(include_archived=True), ["Beta", "Alpha"])
        listed = {p["name"]: p for p in self.c.get("/api/v1/projects?include_archived=true").json()["items"]}
        self.assertIsNotNone(listed["Alpha"]["archived_at"])
        self.assertIsNone(listed["Beta"]["archived_at"])
        self.assertEqual(self.db_count("tasks"), 1, "archiving deletes nothing")

        r = self.unarchive(a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["archived_at"])
        self.assertEqual(self.names(), ["Alpha", "Beta"])
        self.assertEqual([x["id"] for x in self.detail(a)["tasks"]], [t])
        self.assertEqual(self.audit_actions(a), ["project.archived", "project.unarchived"])
        self.assertEqual(self.audit_actions(b), [])

    def test_archived_project_refuses_reads_of_detail_and_all_edits(self):
        p = self.project("A")
        t = self.task(p)
        task_rev = self.get_task(p, t)["revision"]
        self.assertEqual(self.archive(p).status_code, 200)
        rev = self.revision(p)
        attempts = [
            self.c.get(f"/api/v1/projects/{p}"),
            self.c.patch(f"/api/v1/projects/{p}", json={"name": "B", "revision": rev}),
            self.c.post(f"/api/v1/projects/{p}/tasks", json={"title": "new"}),
            self.c.patch(f"/api/v1/projects/{p}/tasks/{t}", json={"title": "x", "revision": task_rev}),
            self.c.post(f"/api/v1/projects/{p}/tasks/{t}/complete", json={"revision": task_rev}),
            self.c.post(f"/api/v1/projects/{p}/milestones", json={"title": "G"}),
        ]
        self.assertEqual([r.status_code for r in attempts], [404] * len(attempts))
        self.assertEqual(self.revision(p), rev)
        self.assertEqual(self.db_count("tasks"), 1)

    def test_double_archive_and_unarchive_of_active_are_conflicts(self):
        p = self.project()
        r = self.unarchive(p)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["message"], "Project is not archived")
        self.assertEqual(self.archive(p).status_code, 200)
        r = self.archive(p)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["message"], "Project is already archived")
        self.assertEqual(self.audit_actions(p), ["project.archived"])

    def test_stale_revision_is_rejected_and_changes_nothing(self):
        p = self.project()
        rev = self.revision(p)
        self.c.patch(f"/api/v1/projects/{p}", json={"studio": "S", "revision": rev})
        r = self.archive(p, rev)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(self.names(), ["P"])
        self.assertEqual(self.audit_actions(p), [])

    def test_unknown_project_and_bad_bodies(self):
        self.assertEqual(self.archive("nope", 1).status_code, 404)
        self.assertEqual(self.unarchive("nope", 1).status_code, 404)
        p = self.project()
        for body in [{}, {"revision": 0}, {"revision": "1"}, {"revision": 1, "extra": True}]:
            r = self.c.post(f"/api/v1/projects/{p}/archive", json=body)
            self.assertEqual(r.status_code, 422, body)
        self.assertEqual(self.c.get("/api/v1/projects?include_archived=maybe").status_code, 422)
        self.assertEqual(self.names(), ["P"])

    def test_session_csrf_and_origin_are_required(self):
        p = self.project()
        url = f"/api/v1/projects/{p}/archive"
        body = {"revision": self.revision(p)}
        no_session = self.client()
        no_session.headers["origin"] = state.ORIGIN
        self.assertEqual(no_session.post(url, json=body).status_code, 401)
        self.assertEqual(self.c.post(url, json=body, headers={"x-csrf": "wrong"}).status_code, 403)
        self.assertEqual(self.c.post(url, json=body, headers={"origin": "http://evil.example"}).status_code, 403)
        self.assertEqual(self.c.get(f"/api/v1/exports/{p}", headers={"x-csrf": "wrong"}).status_code, 403)
        self.assertEqual(self.names(), ["P"])

    def test_reimport_of_archived_project_reports_it(self):
        p = self.import_fixture()
        self.assertEqual(self.archive(p).status_code, 200)
        r = self.c.post("/api/v1/imports/preview", json={"archive": b64(fx.build_archive())})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["duplicate"], r.json()["id"], r.json()["archived"]), (True, p, True))
        self.assertEqual(self.unarchive(p).status_code, 200)
        r = self.c.post("/api/v1/imports/preview", json={"archive": b64(fx.build_archive())})
        self.assertFalse(r.json()["archived"])


class SettingsTests(ProjectCase):
    """GB-4 (D-033 point 4, F15): the project fields of spec §4 and the pages a project hides."""

    FULL = {
        "name": "Full",
        "studio": "Example Studio",
        "engine": "Godot",
        "platforms": ["Windows", "Steam Deck é"],
        "team_size": 3,
        "stage": "Prototype",
        "currency": "EUR",
        "release_start_month": "2031-04",
        "release_end_month": "2031-06",
        "preferred_release_month": "2031-05",
        "north_star": "One sentence.",
        "hidden_modules": ["resources"],
    }

    def get(self, p):
        r = self.c.get(f"/api/v1/projects/{p}")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def patch(self, p, status=200, **body):
        r = self.c.patch(f"/api/v1/projects/{p}", json={"revision": self.revision(p), **body})
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def sql(self, statement, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(statement, args)]

    def test_defaults_then_every_setting_roundtrips_in_one_project_only(self):
        a, b = self.project("A"), self.project("B")
        new = self.get(a)
        self.assertEqual((new["currency"], new["platforms"], new["hidden_modules"]), ("USD", [], []))
        other = self.get(b)
        self.patch(a, **self.FULL)
        self.assertEqual({k: self.get(a)[k] for k in self.FULL}, self.FULL)
        self.assertEqual(self.get(b), other)
        listed = {x["id"]: x for x in self.all_items("/api/v1/projects")}
        self.assertEqual((listed[a], listed[b]), (self.get(a), other))
        r = self.c.post("/api/v1/projects", json=self.FULL)  # the same fields are accepted on create
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual({k: self.get(r.json()["id"])[k] for k in self.FULL}, self.FULL)

    def test_a_partial_edit_leaves_the_rest_and_null_clears(self):
        p = self.project()
        self.patch(p, **self.FULL)
        self.patch(p, stage="Alpha")
        self.assertEqual({k: self.get(p)[k] for k in self.FULL}, {**self.FULL, "stage": "Alpha"})
        self.patch(p, stage=None, team_size=None, release_start_month="", platforms=[])
        got = self.get(p)
        self.assertEqual((got["stage"], got["team_size"], got["release_start_month"]), (None, None, None))
        self.assertEqual((got["platforms"], got["release_end_month"]), ([], "2031-06"))

    def test_invalid_settings_are_refused_with_the_field_and_change_nothing(self):
        p = self.project()
        self.patch(p, **self.FULL)
        before = self.get(p)
        for field, value in [
            ("currency", "eur"),
            ("currency", None),
            ("currency", "XAU"),
            ("platforms", None),
            ("platforms", [" "]),
            ("platforms", ["PC", "pc"]),
            ("team_size", 0),
            ("team_size", 2.5),
            ("release_start_month", "2031-13"),
            ("hidden_modules", ["overview"]),
            ("hidden_modules", ["tasks", "tasks"]),
        ]:
            with self.subTest(field=field, value=value):
                e = self.patch(p, 422, **{field: value})
                self.assertTrue(e["field_errors"][0]["field"].startswith(field), e)
        self.patch(p, 422, budget_min_minor=5)  # unknown to this endpoint
        self.assertEqual(self.get(p), before)

    def test_release_window_must_not_end_before_it_starts(self):
        p = self.project()
        self.patch(p, release_start_month="2031-05")  # half a window is allowed
        e = self.patch(p, 422, release_end_month="2031-04")  # checked against the stored start
        self.assertEqual(e["field_errors"][0]["field"], "release_end_month")
        self.patch(p, release_end_month="2031-05")
        self.patch(p, 422, release_start_month="2031-06")

    def test_changing_release_months_moves_no_task_or_gate(self):
        pv = self.c.post("/api/v1/imports/preview", json={"archive": b64(fx.build_archive())}).json()
        body = {"archive": b64(fx.build_archive()), "digest": pv["digest"]}
        p = self.c.post("/api/v1/imports/commit", json=body).json()["id"]
        self.assertTrue(self.get(p)["platforms"], "the imported platforms are shown")
        tasks, gates = [self.sql(f"SELECT * FROM {t} WHERE project_id=?", p) for t in ("tasks", "milestones")]
        self.patch(p, release_start_month="2040-01", release_end_month="2040-02", preferred_release_month="2040-01")
        self.assertEqual(self.sql("SELECT * FROM tasks WHERE project_id=?", p), tasks)
        self.assertEqual(self.sql("SELECT * FROM milestones WHERE project_id=?", p), gates)

    def test_currency_is_fixed_once_there_are_amounts(self):
        p, other = self.project(), self.project("Other")
        for change in (
            "UPDATE projects SET budget_max_minor=500 WHERE id=?",
            "INSERT INTO allocations(id,project_id,category,amount_minor) VALUES('x',?,'Art',1)",
            "INSERT INTO expenses(id,project_id,date,category,amount_minor) VALUES('x',?,'2031-01-01','Art',-1)",
        ):
            with self.subTest(change=change):
                q = self.project()
                self.sql(change, q)
                self.assertEqual(self.patch(q, 409, currency="JPY")["field_errors"][0]["field"], "currency")
                self.patch(q, currency="USD", stage="Alpha")  # sending the same currency is not a change
                self.assertEqual((self.get(q)["currency"], self.get(q)["stage"]), ("USD", "Alpha"))
        self.sql("UPDATE projects SET budget_min_minor=0,budget_max_minor=0 WHERE id=?", p)
        self.patch(p, currency="JPY")  # another project's amounts, and zero, do not matter
        self.assertEqual((self.get(p)["currency"], self.get(other)["currency"]), ("JPY", "USD"))
        events = self.sql("SELECT action,detail_json FROM audit_events WHERE project_id=?", p)
        self.assertEqual(
            [(a, json.loads(d)) for a, d in events], [("project.currency_changed", {"before": "USD", "after": "JPY"})]
        )

    def test_stale_and_archived_projects_refuse_settings(self):
        p = self.project()
        r = self.c.patch(f"/api/v1/projects/{p}", json={"revision": 9, "stage": "x"})
        self.assertEqual(r.status_code, 409)
        self.archive(p)
        self.patch(p, 404, stage="x")

    def test_unknown_stored_settings_are_kept_and_damaged_ones_do_not_break_the_list(self):
        p = self.project()
        text = json.dumps({"later": 1, "hidden_modules": ["future page", "tasks"]})
        self.sql("UPDATE projects SET settings_json=? WHERE id=?", text, p)
        self.assertEqual(self.get(p)["hidden_modules"], ["tasks"])
        self.patch(p, hidden_modules=["roadmap"])
        stored = json.loads(self.sql("SELECT settings_json FROM projects WHERE id=?", p)[0][0])
        self.assertEqual(stored, {"later": 1, "hidden_modules": ["roadmap"]})
        for damaged in ("{", "[]", '{"hidden_modules": 3}', '"x"'):
            with self.subTest(damaged=damaged):
                self.sql("UPDATE projects SET settings_json=?,platforms_json=? WHERE id=?", damaged, damaged, p)
                self.assertEqual((self.get(p)["hidden_modules"], self.get(p)["platforms"]), ([], []))


class ExportTests(ProjectCase):
    def test_export_of_archived_project_has_all_its_rows_and_nothing_else(self):
        p = self.import_fixture()
        other = self.project("Other")
        self.task(other, title="other project's task")
        # An archived task is exported too.
        t = self.task(p, title="archived task")
        with repository.db() as c:
            c.execute("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id=?", (t,))
        self.assertEqual(self.archive(p).status_code, 200)

        r = self.export(p)
        self.assertEqual(r.headers["content-type"], "application/json")
        self.assertRegex(
            r.headers["content-disposition"], r'^attachment; filename="launch-control-[a-z0-9-]+-\d{8}\.json"$'
        )
        e = r.json()
        self.assertEqual((e["format"], e["version"]), ("launch-control-project-export", 1))
        self.assertEqual(e["schema_version"], migrations.load_migrations()[-1].version)
        self.assertEqual(e["project"]["id"], p)
        self.assertIsNotNone(e["project"]["archived_at"])
        tables = e["tables"]
        self.assertEqual(len(tables["tasks"]), 68, "67 imported plus the archived one")
        self.assertIn(t, [x["id"] for x in tables["tasks"]])
        self.assertEqual(len(tables["milestones"]), 9)
        self.assertEqual(len(tables["months"]), 19)
        self.assertEqual(len(tables["recurrences"]), 5)
        self.assertEqual(len(tables["resources"]), 8)
        self.assertEqual(len(tables["task_dependencies"]), 76)
        self.assertEqual(len(tables["imports"]), 1)
        self.assertEqual([a["action"] for a in tables["audit_events"]], ["project.imported", "project.archived"])
        for name, found in tables.items():
            self.assertTrue(all(x["project_id"] == p for x in found), name)
        self.assertNotIn("projects", tables)
        self.assertIn("feedback_themes", tables, "tables are found by their project_id column")

    def test_export_has_no_session_secrets(self):
        p = self.project("A")
        self.task(p)
        text = self.export(p).text
        for secret in [state.SESSION, state.CSRF]:
            self.assertNotIn(secret, text)

    def test_export_rows_are_in_creation_order_and_unicode_is_kept(self):
        p = self.project("Ünïcode 項目")
        ids = [self.task(p, title=f"t{i}") for i in range(5)]
        r = self.export(p)
        self.assertEqual([x["id"] for x in r.json()["tables"]["tasks"]], ids)
        self.assertEqual(r.json()["project"]["name"], "Ünïcode 項目")
        self.assertIn('filename="launch-control-unicode-', r.headers["content-disposition"])
        self.assertEqual(json.loads(r.content.decode("utf-8"))["project"]["name"], "Ünïcode 項目")

    def test_export_filename_is_safe(self):
        self.assertRegex(project_svc.export_filename('../"evil"\r\nX: y'), r"^launch-control-evil-x-y-\d{8}\.json$")
        self.assertRegex(project_svc.export_filename("項目"), r"^launch-control-project-\d{8}\.json$")
        self.assertRegex(project_svc.export_filename("a" * 300), r"^launch-control-a{60}-\d{8}\.json$")

    def test_export_unknown_project_is_404(self):
        self.assertEqual(self.c.get("/api/v1/exports/nope").status_code, 404)

    def test_export_does_not_change_anything(self):
        p = self.project()
        rev = self.revision(p)
        self.export(p)
        self.assertEqual(self.revision(p), rev)
        self.assertEqual(self.audit_actions(p), [])


class OrderTests(ProjectCase):
    def test_project_list_ignores_case_and_breaks_ties_by_creation(self):
        for n in ["beta", "Alpha", "Ärger", "alpha", "Gamma"]:
            self.project(n)
        listed = self.names()
        self.assertEqual(listed[:2], ["Alpha", "alpha"], "case-insensitive, then exact name")
        self.assertEqual(listed[2:4], ["beta", "Gamma"])
        self.assertIn("Ärger", listed)
        self.assertEqual(listed, self.names(), "stable across requests")

    def test_same_name_projects_keep_creation_order(self):
        first, second = self.project("Same"), self.project("Same")
        with repository.db() as c:  # same timestamp to the second: the id is the final tie-break
            c.execute("UPDATE projects SET created_at='2026-01-01 00:00:00'")
        ids = [p["id"] for p in self.c.get("/api/v1/projects").json()["items"]]
        self.assertEqual(sorted(ids), sorted([first, second]))
        self.assertEqual(ids, sorted(ids))

    def test_detail_lists_have_a_defined_order(self):
        p = self.import_fixture()
        d = self.detail(p)
        months = [m["month"] for m in d["months"]]
        self.assertEqual(months, sorted(months))
        with repository.db() as c:
            expected = [r[0] for r in c.execute("SELECT id FROM tasks WHERE project_id=? ORDER BY rowid", (p,))]
        self.assertEqual([t["id"] for t in d["tasks"]], expected)
        self.assertEqual(d, self.detail(p), "stable across requests")
