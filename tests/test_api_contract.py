"""GB-2 (D-032, D-036): paginated lists, the server's task order and filters, and the published contract."""

import base64
import importlib.util
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fixtures import synthetic_phase1 as fx  # noqa: E402
from support import AppTestCase  # noqa: E402
from launch_control import repository  # noqa: E402
from launch_control.api.app import app  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
TODAY = "2031-03-15"


class ListCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}/tasks"

    def get(self, url=None, **params):
        r = self.c.get(url or self.url, params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def titles(self, **params):
        return [t["title"] for t in self.all_items(self.url, today=TODAY, **params)]

    def sql(self, statement, *args):
        with repository.db() as c:
            c.execute(statement, args)


class PaginationTests(ListCase):
    def test_pages_cover_every_task_once_in_both_orders(self):
        for n in range(23):
            self.task(self.p, title=f"t{n}", priority=f"P{n % 3}", pinned_rank=n if n % 5 == 0 else None)
        for sort in ("next", "created"):
            whole = [t["id"] for t in self.get(sort=sort, today=TODAY)["items"]]
            self.assertEqual(len(set(whole)), 23)
            for limit in (1, 7, 23):
                with self.subTest(sort=sort, limit=limit):
                    paged = self.all_items(self.url, sort=sort, today=TODAY, limit=limit)
                    self.assertEqual([t["id"] for t in paged], whole)

    def test_page_shape_total_and_limits(self):
        for n in range(3):
            self.task(self.p, title=f"t{n}")
        first = self.get(limit=2)
        self.assertEqual((len(first["items"]), first["total"]), (2, 3))
        last = self.get(limit=2, cursor=first["next_cursor"])
        self.assertEqual((len(last["items"]), last["total"], last["next_cursor"]), (1, 3, None))
        self.assertIsNone(self.get(limit=3)["next_cursor"], "an exactly full last page has no next page")
        for limit in (0, 101, "x"):
            self.assertEqual(self.c.get(self.url, params={"limit": limit}).status_code, 422, limit)

    def test_a_row_removed_or_added_between_pages_does_not_shift_the_rest(self):
        ids = [self.task(self.p, title=f"t{n}") for n in range(6)]
        first = self.get(sort="created", limit=3)
        self.sql("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id IN (?,?)", ids[0], ids[2])
        new = self.task(self.p, title="new")
        rest = self.get(sort="created", limit=10, cursor=first["next_cursor"])
        self.assertEqual([t["id"] for t in rest["items"]], [*ids[3:], new])

    def test_bad_cursors_are_refused(self):
        for n in range(3):
            self.task(self.p, title=f"t{n}")
        good = self.get(sort="created", limit=1)["next_cursor"]

        def made(value):
            return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip("=")

        bad = ["x", "é", "====", made({}), made([]), made(["tasks"]), made(["tasks", "1"]), made(["tasks", True])]
        bad += [made(["tasks", 1.5]), made(["tasks", 2**70]), made(["months", 1]), made(["tasks", 1, 2]), "W" * 3000]
        for cursor in bad:
            with self.subTest(cursor=cursor[:30]):
                r = self.c.get(self.url, params={"sort": "created", "cursor": cursor})
                self.assertEqual(r.status_code, 422, r.text)
                self.assertEqual(r.json()["field_errors"][0]["field"], "cursor")
        lone = made(["projects", 0, "\ud800", "a", "b", "c"])
        self.assertEqual(self.c.get("/api/v1/projects", params={"cursor": lone}).status_code, 422)
        # A cursor belongs to one order, and the default order to one day.
        self.assertEqual(self.c.get(self.url, params={"sort": "next", "cursor": good}).status_code, 422)
        dated = self.get(limit=1, today=TODAY)["next_cursor"]
        self.assertEqual(self.c.get(self.url, params={"today": "2031-03-16", "cursor": dated}).status_code, 422)

    def test_a_cursor_from_one_project_cannot_read_another(self):
        for n in range(3):
            self.task(self.p, title=f"mine {n}")
        q = self.project("Other")
        theirs = self.task(q, title="theirs")
        cursor = self.get(sort="created", limit=1)["next_cursor"]
        found = self.get(f"/api/v1/projects/{q}/tasks", sort="created", cursor=cursor)["items"]
        self.assertEqual([t["id"] for t in found], [theirs])
        self.assertEqual(self.c.get(f"/api/v1/projects/{q}/tasks/{self.get()['items'][0]['id']}").status_code, 404)

    def test_every_other_list_pages_without_loss(self):
        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.c.post("/api/v1/imports/preview", json={"archive": archive}).json()["digest"]
        p = self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": digest}).json()["id"]
        gate = self.get(f"/api/v1/projects/{p}/milestones")["items"][0]
        for n, decision in enumerate(["deferred", "failed", "pending"]):
            body = {"decision": decision, "review_note": f"n{n}", "revision": gate["revision"] + n}
            self.assertEqual(
                self.c.post(f"/api/v1/projects/{p}/milestones/{gate['id']}/review", json=body).status_code, 200
            )
        for name in ("Ärger", "alpha", "Zeta"):
            self.project(name)
        for _ in range(3):
            self.assertEqual(self.c.post("/api/v1/backups", json={}).status_code, 201)
        base = f"/api/v1/projects/{p}"
        lists = {
            f"{base}/milestones": 9,
            f"{base}/months": 19,
            f"{base}/recurrences": 5,
            f"{base}/resources": 8,
            f"{base}/milestones/{gate['id']}/reviews": 3,
            "/api/v1/projects": 5,
            "/api/v1/backups": 4,  # three manual and one pre-import
        }
        for url, count in lists.items():
            with self.subTest(url=url.replace(p, "P")):
                whole = self.get(url)
                self.assertEqual((len(whole["items"]), whole["total"], whole["next_cursor"]), (count, count, None))
                self.assertEqual(self.all_items(url, limit=2), whole["items"])

    def test_lists_of_a_missing_or_archived_project_are_404(self):
        self.c.post(f"/api/v1/projects/{self.p}/archive", json={"revision": 1})
        for p in (self.p, "nope"):
            for name in (
                "tasks",
                "tasks/x",
                "milestones",
                "months",
                "recurrences",
                "resources",
                "resource-tags",
                "decisions",
                "reviews",
                "campaigns",
                "content",
                "posts",
                "creators",
                "outreach",
                "issues",
                "playtests",
                "playtest-summary",
                "feedback",
                "feedback-summary",
                "themes",
                "metrics",
                "metric-series",
                "metric-chart?metric=a&source=b&unit=c",
                "release-checks",
                "time-sessions",
                "time-sessions/x",
                "time-summary",
                "time-by-task",
                "timer",
            ):
                self.assertEqual(self.c.get(f"/api/v1/projects/{p}/{name}").status_code, 404, name)


class TaskOrderAndFilterTests(ListCase):
    def test_spec_order(self):
        """Spec §3, D-024: pinned, overdue, priority, due date (a month is its last day), creation."""
        add = lambda title, **b: self.task(self.p, title=title, **b)  # noqa: E731
        add("P1 undated a", priority="P1")
        add("P1 undated b", priority="P1")
        add("P0 this month", priority="P0", planning_month="2031-03")
        day = add("P0 day this month", priority="P0")
        self.sql("UPDATE tasks SET due_date='2031-03-31' WHERE id=?", day)
        add("P3 last month", priority="P3", planning_month="2031-02")
        add("Pinned 2", priority="P3", pinned_rank=2)
        add("Pinned -1", priority="P3", pinned_rank=-1)
        expected = ["Pinned -1", "Pinned 2", "P3 last month", "P0 day this month", "P0 this month"]
        self.assertEqual(self.titles(), [*expected, "P1 undated a", "P1 undated b"])
        self.assertEqual(self.titles(limit=1), self.titles())

    def test_overdue_boundaries(self):
        ids = {k: self.task(self.p, title=k) for k in ("yesterday", "today", "month", "last", "done", "both")}
        for key, due, month, status in [
            ("yesterday", "2031-03-14", None, "not_started"),
            ("today", "2031-03-15", None, "not_started"),
            ("month", None, "2031-03", "not_started"),
            ("last", None, "2031-02", "in_progress"),
            ("done", "2030-01-01", None, "done"),
            ("both", "2031-04-01", "2031-01", "not_started"),  # the exact day decides, not the month
        ]:
            self.sql("UPDATE tasks SET due_date=?,planning_month=?,status=? WHERE id=?", due, month, status, ids[key])
        late = {t["title"] for t in self.get(today=TODAY)["items"] if t["overdue"]}
        self.assertEqual(late, {"yesterday", "last"})
        self.assertIs(self.get(f"{self.url}/{ids['month']}", today="2031-04-01")["overdue"], True)
        for today in ("2031-02-30", "tomorrow", "2031-03-15' OR 1=1"):
            self.assertEqual(self.c.get(self.url, params={"today": today}).status_code, 422, today)

    def test_blocked_is_derived_and_filterable(self):
        done = self.task(self.p, title="done", status="done", completion_note="ok")
        open_ = self.task(self.p, title="open")
        canceled = self.task(self.p, title="canceled", status="canceled")
        self.task(self.p, title="after done", dependencies=[done])
        self.task(self.p, title="after open", dependencies=[done, open_])
        self.task(self.p, title="after canceled", dependencies=[canceled])
        waived = self.task(self.p, title="after waived", dependencies=[open_])
        self.assertEqual(self.patch_task(self.p, waived, waivers={open_: "fine"}, revision=1).status_code, 200)
        self.task(self.p, title="noted", blocker="vendor")
        self.task(self.p, title="status", status="blocked")
        self.task(self.p, title="canceled with blocker", status="canceled", blocker="vendor")
        stuck = ["after open", "after canceled", "noted", "status"]
        self.assertEqual(self.titles(sort="created", blocked="true"), stuck)
        self.assertEqual(
            self.titles(sort="created", blocked="false", open="true"), ["open", "after done", "after waived"]
        )
        self.assertEqual(self.titles(sort="created", open="false"), ["done", "canceled", "canceled with blocker"])
        self.assertEqual(self.titles(status="blocked"), ["status"])
        self.assertEqual(self.c.get(self.url, params={"status": "nope"}).status_code, 422)

    def test_dependencies_describe_the_predecessor(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        edge = {"predecessor_id": a, "waiver_note": None, "external_id": None, "title": "a", "status": "not_started"}
        self.assertEqual(self.get(f"{self.url}/{b}")["dependencies"], [edge])
        self.assertEqual(self.get(sort="created")["items"][1]["dependencies"], [edge])

    def test_search_covers_written_text_in_any_case_and_nothing_hidden(self):
        i = self.task(self.p, title="Écran TITLE", description="50% _done_", blocker="STRASSE")
        self.task(self.p, title="other")
        for q in ("écran", "ÉCRAN title", "50%", "_done_", "straße"):
            self.assertEqual(self.titles(q=q), ["Écran TITLE"], q)
        for q in ("%", "not_started", i):
            self.assertEqual(self.titles(q=q), ["Écran TITLE"] if q == "%" else [], q)
        self.assertEqual(self.get(q="other", limit=1)["total"], 1, "total counts the filtered list")


class ContractTests(AppTestCase):
    def test_openapi_file_is_current(self):
        spec = importlib.util.spec_from_file_location("export_openapi", ROOT / "scripts" / "export_openapi.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(
            module.TARGET.read_text(encoding="utf-8"),
            module.document(),
            "docs/openapi.json is out of date: run scripts/export_openapi.py",
        )
        self.assertEqual(self.c.get("/openapi.json").status_code, 404, "the document is not served")

    def test_every_operation_has_a_unique_name_and_typed_responses(self):
        names = []
        for path, operations in app.openapi()["paths"].items():
            for method, op in operations.items():
                names.append(op["operationId"])
                self.assertIn("4XX", op["responses"], path)
                downloads = (
                    "/exports/{p}",
                    "/exports/{p}/file",
                    "/receipts/{i}",
                    "/evidence/{i}",
                    "/resource-files/{i}",
                )
                if method == "get" and path.endswith((*downloads, "/issue-files/{i}")):
                    continue
                ok = next(v for k, v in op["responses"].items() if k.startswith("2"))
                self.assertIn("$ref", ok["content"]["application/json"]["schema"], f"{method} {path}")
        self.assertEqual(len(names), len(set(names)))

    def test_committing_an_already_imported_archive_creates_nothing(self):
        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.c.post("/api/v1/imports/preview", json={"archive": archive}).json()["digest"]
        body = {"archive": archive, "digest": digest}
        first = self.c.post("/api/v1/imports/commit", json=body)
        self.assertEqual(first.status_code, 201, first.text)
        again = self.c.post("/api/v1/imports/commit", json=body)
        self.assertEqual((again.status_code, again.json()["duplicate"]), (200, True))
        self.assertEqual(again.json()["id"], first.json()["id"])
        self.assertEqual(self.db_count("projects"), 1)

    def test_former_paths_are_gone(self):
        p = self.project()
        for method, path in [
            ("POST", "/api/v1/backup"),
            ("POST", "/api/v1/import"),
            ("POST", "/api/v1/restore"),
            ("GET", f"/api/v1/projects/{p}/export"),
        ]:
            r = self.c.request(method, path, json={} if method == "POST" else None)
            self.assertEqual(r.status_code, 404, path)


if __name__ == "__main__":
    unittest.main()
