"""LC-19a (D-072): a new project from a template. The shipped template goes through every check of a project file, each
use is a separate project with today's times, the details come from the form, nothing has a day, and a template that
this version cannot use is a fault of the program, found here and not by a user."""

import datetime
import io
import json
import pathlib
import tempfile
from unittest import mock

from support import AppTestCase
from launch_control import migrations, schemas
from launch_control.services import portable, templates

ROOT = pathlib.Path(__file__).resolve().parents[1]
SHIPPED = json.loads((ROOT / "templates" / "indie-game.json").read_text(encoding="utf-8"))
# The form of each page that makes these records. A template's record must be one that the form would store: the
# schema's defaults are not always the app's (a release check's status has none).
FORMS = {
    "milestones": schemas.MilestoneIn,
    "tasks": schemas.TaskIn,
    "risks": schemas.RiskIn,
    "release_checks": schemas.ReleaseCheckIn,
    "decisions": schemas.DecisionIn,
    "resources": schemas.ResourceIn,
}
DAYS = {
    "tasks": ("planning_month", "due_date"),
    "milestones": ("target_month", "target_date", "actual_date"),
    "risks": ("review_date",),
    "decisions": ("decision_date", "revisit_date"),
}


def minimal(**changes):
    """A small template of database version 1, as an older one would be."""
    found = {
        "format": "launch-control-template",
        "version": 1,
        "name": "Small",
        "description": "Two milestones and a task.",
        "database_version": 1,
        "release_gate": "gate-b",
        "tables": {
            "milestones": [
                {"id": "gate-a", "title": "A", "acceptance_criteria": "First."},
                {"id": "gate-b", "title": "B", "acceptance_criteria": "Second."},
            ],
            "tasks": [{"id": "task-1", "title": "One", "milestone_id": "gate-a"}],
        },
    }
    found.update(changes)
    return found


class TemplateCase(AppTestCase):
    def create(self, template="indie-game", **body):
        return self.c.post(f"/api/v1/templates/{template}/projects", json={"name": "From a template", **body})

    def created(self, template="indie-game", **body):
        r = self.create(template, **body)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def table(self, p, table):
        with self.db() as c:
            return [dict(r) for r in c.execute(f"SELECT * FROM {table} WHERE project_id=? ORDER BY rowid", (p,))]

    def db(self):
        from launch_control.repository import db

        return db()

    def projects(self):
        return self.all_items("/api/v1/projects", include_archived="true")

    def in_folder(self, *found):
        """templates.folder() with these templates in it, as name.json."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, template in found:
            pathlib.Path(tmp.name, f"{name}.json").write_text(json.dumps(template), encoding="utf-8")
        patcher = mock.patch.object(templates, "folder", return_value=pathlib.Path(tmp.name))
        patcher.start()
        self.addCleanup(patcher.stop)


class TheList(TemplateCase):
    def test_the_shipped_template_is_listed_with_what_it_adds(self):
        r = self.c.get("/api/v1/templates")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body["next_cursor"], body["total"]), (None, 1))
        (t,) = body["items"]
        self.assertEqual(
            (t["id"], t["name"], t["description"]), ("indie-game", SHIPPED["name"], SHIPPED["description"])
        )
        self.assertEqual(t["counts"], {k: len(v) for k, v in SHIPPED["tables"].items()})
        self.assertEqual(t["counts"]["milestones"], 6)

    def test_only_files_with_a_plain_name_are_templates(self):
        self.in_folder(("b-second", minimal(name="Second")), ("a-first", minimal()), ("Not Plain", minimal()))
        self.assertEqual([t["id"] for t in self.c.get("/api/v1/templates").json()["items"]], ["a-first", "b-second"])

    def test_the_list_needs_a_session(self):
        self.assertEqual(self.client().get("/api/v1/templates").status_code, 401)


class ANewProject(TemplateCase):
    def test_it_has_the_records_of_the_template_and_the_details_of_the_form(self):
        before = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0, tzinfo=None)
        body = {"studio": "Example Studio", "engine": "Any", "currency": "EUR", "preferred_release_month": "2031-05"}
        p = self.created(**body, hidden_modules=["creators"])
        project = self.c.get(f"/api/v1/projects/{p}").json()
        self.assertEqual(project["name"], "From a template")
        self.assertEqual({k: project[k] for k in body}, body)
        self.assertEqual(project["hidden_modules"], ["creators"])
        gate = [m for m in self.table(p, "milestones") if m["id"] == project["release_gate_id"]]
        self.assertEqual([m["title"] for m in gate], ["Release candidate"])  # the template's own setting stays

        for table, found in SHIPPED["tables"].items():
            self.assertEqual(len(self.table(p, table)), len(found), table)
        tasks = {t["id"]: t["title"] for t in self.table(p, "tasks")}
        edges = {(tasks[d["task_id"]], tasks[d["predecessor_id"]]) for d in self.table(p, "task_dependencies")}
        self.assertIn(("Build the core loop", "Write a one-page pitch"), edges)
        linked = [t for t in self.table(p, "tasks") if t["title"] == "Fix every critical issue"]
        self.assertEqual(
            [m["title"] for m in self.table(p, "milestones") if m["id"] == linked[0]["milestone_id"]], ["Beta"]
        )

        for table in ("projects", *SHIPPED["tables"]):
            for r in self.table(p, table) if table != "projects" else [project]:
                if "created_at" in r:
                    made = datetime.datetime.fromisoformat(r["created_at"])
                    self.assertGreaterEqual(made, before - datetime.timedelta(seconds=1), table)
                    self.assertEqual(r["revision"], 1, table)
        actions = [e["action"] for e in self.table(p, "audit_events")]
        self.assertEqual(actions, ["project.created_from_template"])
        detail = json.loads(self.table(p, "audit_events")[0]["detail_json"])
        self.assertEqual(detail["template"], "indie-game")

    def test_nothing_in_it_has_a_day_and_nothing_is_done_or_scored(self):
        p = self.created()
        for table, columns in DAYS.items():
            for r in self.table(p, table):
                self.assertEqual({c: r[c] for c in columns}, dict.fromkeys(columns), (table, r.get("title")))
        self.assertEqual({t["status"] for t in self.table(p, "tasks")}, {"not_started"})
        self.assertEqual({t["estimate_minutes"] for t in self.table(p, "tasks")}, {None})
        self.assertEqual({m["status"] for m in self.table(p, "milestones")}, {"pending"})
        self.assertEqual(
            {(r["likelihood"], r["impact"], r["status"]) for r in self.table(p, "risks")}, {(None, None, "open")}
        )
        self.assertEqual({r["status"] for r in self.table(p, "release_checks")}, {"open"})
        self.assertEqual([d["decision"] for d in self.table(p, "decisions")], [None])  # an open question
        project = self.c.get(f"/api/v1/projects/{p}").json()
        self.assertEqual((project["planned_release_date"], project["actual_release_date"]), (None, None))
        self.assertEqual(project["budget_minor"], None)

    def test_each_record_is_one_that_its_form_would_store(self):
        p = self.created()
        self.assertEqual(set(SHIPPED["tables"]) - set(FORMS), {"task_dependencies"})
        for table, form in FORMS.items():
            for r in self.table(p, table):
                fields = {k: r[k] for k in form.model_fields if k in r and not k.endswith("_id")}
                if table == "resources":
                    fields["tags"] = json.loads(r["tags_json"])
                if table == "release_checks":
                    fields["required"] = bool(r["required"])
                with self.subTest(table=table, record=r.get("title") or r.get("question")):
                    form.model_validate(fields)

    def test_its_lists_keep_the_rules_of_the_release_page(self):
        """The rules of release_checks._check, which an import does not run."""
        p = self.created()
        for r in self.table(p, "release_checks"):
            if r["kind"] == "gate":
                self.assertIsNone(r["relative_days"], r["title"])
            elif r["kind"] == "launch":
                self.assertFalse(r["required"], r["title"])
                self.assertLessEqual(r["relative_days"], 0, r["title"])
            else:
                self.assertFalse(r["required"], r["title"])
                self.assertGreaterEqual(r["relative_days"], 1, r["title"])
        self.assertEqual({r["kind"] for r in self.table(p, "release_checks")}, {"gate", "launch", "support"})

    def test_its_records_can_be_edited_and_the_release_planned(self):
        p = self.created()
        (check,) = [r for r in self.table(p, "release_checks") if r["kind"] == "support"][:1]
        r = self.c.patch(
            f"/api/v1/projects/{p}/release-checks/{check['id']}",
            json={"relative_days": 10, "revision": check["revision"]},
        )
        self.assertEqual(r.status_code, 200, r.text)
        task = self.table(p, "tasks")[0]
        r = self.c.patch(f"/api/v1/projects/{p}/tasks/{task['id']}", json={"title": "Mine", "revision": 1})
        self.assertEqual(r.status_code, 200, r.text)

    def test_each_use_is_a_separate_project(self):
        first, second = self.created(), self.created(name="Another")
        self.assertNotEqual(first, second)
        for table in ("milestones", "tasks", "risks", "release_checks", "resources"):
            ids = [{r["id"] for r in self.table(p, table)} for p in (first, second)]
            self.assertFalse(ids[0] & ids[1], table)
        gates = [self.c.get(f"/api/v1/projects/{p}").json()["release_gate_id"] for p in (first, second)]
        self.assertEqual(
            [g in {m["id"] for m in self.table(p, "milestones")} for g, p in zip(gates, (first, second))], [True, True]
        )
        self.assertEqual(len(self.projects()), 2)

    def test_a_project_from_a_template_can_be_exported_and_imported_again(self):
        p = self.created()
        name, data, _, _ = portable.export(p, True)
        a = portable.read(io.BytesIO(data))
        self.assertEqual(len(a.tables["tasks"]), len(SHIPPED["tables"]["tasks"]))


class Refused(TemplateCase):
    def test_the_form_is_checked_as_for_a_blank_project(self):
        for body, field in (
            ({"name": ""}, "name"),
            ({"currency": "usd"}, "currency"),
            ({"currency": "XAU"}, "currency"),
            ({"release_start_month": "2031-06", "release_end_month": "2031-05"}, "release_end_month"),
            ({"unknown": 1}, "unknown"),
        ):
            r = self.create(**body)
            self.assertEqual(r.status_code, 422, (body, r.text))
            self.assertIn(field, [f["field"] for f in r.json()["field_errors"]], body)
        self.assertEqual(self.projects(), [])

    def test_a_template_that_does_not_exist(self):
        for name in ("nothing", "indie-game.json", "INDIE-GAME", "indie-game%2F"):
            r = self.create(name)
            self.assertEqual(r.status_code, 404, (name, r.text))
        self.assertEqual(self.projects(), [])

    def test_it_needs_the_session_and_csrf(self):
        anonymous = self.client()
        anonymous.headers["origin"] = self.c.headers["origin"]
        r = anonymous.post("/api/v1/templates/indie-game/projects", json={"name": "X"})
        self.assertIn(r.status_code, (401, 403))
        self.assertEqual(self.projects(), [])


class OtherTemplates(TemplateCase):
    def test_an_older_template_goes_through_the_migrations(self):
        self.in_folder(("small", minimal()))
        p = self.created("small")
        self.assertEqual([m["title"] for m in self.table(p, "milestones")], ["A", "B"])
        self.assertEqual(
            {m["relative_days"] for m in self.table(p, "milestones")}, {None}
        )  # a column of a later version
        project = self.c.get(f"/api/v1/projects/{p}").json()
        self.assertEqual(self.table(p, "milestones")[1]["id"], project["release_gate_id"])

    def test_one_this_version_cannot_use_is_a_fault_of_the_program(self):
        broken = {
            "a reference to no record": minimal(tables={"tasks": [{"id": "t", "title": "T", "milestone_id": "gone"}]}),
            "a release gate that is no record": minimal(release_gate="gone"),
            "a column of no version": minimal(tables={"tasks": [{"id": "t", "title": "T", "colour": "red"}]}),
            "a value the schema refuses": minimal(tables={"tasks": [{"id": "t", "title": "T", "priority": "P9"}]}),
            "a newer database": minimal(database_version=len(migrations.load_migrations()) + 1),
            "another format": minimal(format="something else"),
            "no description": minimal(description=""),
            "its own project": minimal(tables={"tasks": [{"id": "t", "title": "T", "project_id": "x"}]}),
        }
        for why, template in broken.items():
            with self.subTest(why):
                self.in_folder(("broken", template))
                with self.assertRaises(templates.TemplateError):
                    templates.project_file("broken")

    def test_one_an_import_would_refuse_is_refused_whole(self):
        """The checks of a project file run on every template: here a cycle of dependencies."""
        cycle = minimal(
            tables={
                "tasks": [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}],
                "task_dependencies": [{"task_id": "a", "predecessor_id": "b"}, {"task_id": "b", "predecessor_id": "a"}],
            },
            release_gate=None,
        )
        self.in_folder(("cycle", cycle))
        r = self.create("cycle")
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(self.projects(), [])
