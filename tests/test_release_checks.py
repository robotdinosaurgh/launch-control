"""LC-15b (D-062): the planned and the actual release day, and the checklist of the release gate."""

import datetime
import json
import sqlite3
import threading

from support import AppTestCase
from test_release_dates import ReleaseCase
from launch_control import repository

TODAY = datetime.date.today()


def day(offset):
    return (TODAY + datetime.timedelta(days=offset)).isoformat()


class ActualReleaseTests(ReleaseCase):
    def days(self):
        project = self.ok(self.c.get(self.url))
        return project["planned_release_date"], project["actual_release_date"]

    def record(self, when):
        found = self.ok(self.preview(actual_release_date=when))
        return self.c.post(f"{self.url}/rebaseline/commit", json=self.body(found, actual_release_date=when))

    def body(self, found, **days):
        return {**days, "digest": found["digest"], "revision": found["revision"]}

    def events(self):
        sql = "SELECT action,detail_json FROM audit_events WHERE action LIKE 'project.release_%' ORDER BY rowid"
        return [(a, json.loads(d)["before"], json.loads(d)["after"]) for a, d in self.sql(sql)]

    def test_planning_a_day_never_says_that_the_game_was_released(self):
        for when in (day(-30), day(30)):
            self.release(when)
            self.assertEqual(self.days(), (when, None))

    def test_dates_are_counted_from_the_actual_day_once_it_is_recorded(self):
        self.release(day(-10))
        task = self.task(self.p, title="Review", relative_days=30)
        done = self.task(self.p, title="Done", relative_days=30, status="done", completion_note="ok")
        found = self.ok(self.preview(actual_release_date=day(-7)))
        self.assertEqual([(x["title"], x["after"]["latest"]) for x in found["items"]], [("Review", day(23))])
        self.assertEqual(self.days(), (day(-10), None), "a preview records nothing")
        self.assertEqual(self.ok(self.record(day(-7)))["moved"], 1)
        self.assertEqual(self.days(), (day(-10), day(-7)))
        self.assertEqual((self.due(task), self.due(done)), (day(23), day(20)))
        self.assertEqual(self.due(self.task(self.p, relative_days=1)), day(-6))
        # Taken back, the plan counts again.
        self.assertEqual(self.ok(self.record(None))["moved"], 2)
        self.assertEqual((self.days(), self.due(task)), ((day(-10), None), day(20)))
        recorded = "project.release_recorded"
        self.assertEqual(
            self.events(),
            [
                ("project.release_day_changed", None, day(-10)),
                (recorded, None, day(-7)),
                (recorded, day(-7), None),
            ],
        )

    def test_released_as_planned_or_without_a_plan(self):
        self.ok(self.record(day(0)))
        self.assertEqual(self.days(), (None, day(0)))
        self.ok(self.record(None))
        self.release(day(-1))
        task = self.task(self.p, relative_days=0)
        self.assertEqual(self.ok(self.record(day(-1)))["moved"], 0)
        self.assertEqual((self.days(), self.due(task)), ((day(-1), day(-1)), day(-1)))

    def test_a_day_to_come_is_not_a_release(self):
        self.refused(self.preview(actual_release_date=day(2)), "actual_release_date")
        found = self.ok(self.preview(release_date=day(2)))
        r = self.c.post(f"{self.url}/rebaseline/commit", json=self.body(found, actual_release_date=day(2)))
        self.refused(r, "actual_release_date")
        self.assertEqual(self.days(), (None, None))

    def test_the_plan_stays_as_it_was_after_the_release(self):
        self.release(day(-10))
        self.ok(self.record(day(-7)))
        for when in (day(-7), None):
            self.refused(self.preview(release_date=when), "release_date")
        self.assertEqual(self.days(), (day(-10), day(-7)))
        self.assertEqual(self.ok(self.preview(preferred_release_month="2031-01"))["total"], 0)

    def test_one_day_at_a_time_and_only_as_previewed(self):
        found = self.ok(self.preview(actual_release_date=day(-1)))
        commit = lambda **days: self.c.post(f"{self.url}/rebaseline/commit", json=self.body(found, **days))  # noqa: E731
        self.refused(commit(), "release_date")
        self.refused(commit(release_date=day(-1), actual_release_date=day(-1)), "release_date")
        self.assertEqual(commit(release_date=day(-1)).status_code, 409, "previewed as the actual day, not a plan")
        self.assertEqual(commit(actual_release_date=day(-2)).status_code, 409)
        self.task(self.p, relative_days=1)
        self.assertEqual(commit(actual_release_date=day(-1)).status_code, 409, "a task came in between")
        self.assertEqual(self.days(), (None, None))
        for bad in ("2026-02-30", "2026-05", 20260501):
            self.refused(self.preview(actual_release_date=bad), "actual_release_date")

    def test_neither_day_is_an_ordinary_setting(self):
        for field in ("planned_release_date", "actual_release_date"):
            self.refused(self.c.patch(self.url, json={"revision": 1, field: day(-1)}), field)

    def test_another_project_keeps_its_dates(self):
        other = self.project("B")
        theirs = self.task(other, relative_days=0)
        self.ok(self.record(day(-1)))
        self.assertIsNone(self.get_task(other, theirs)["due_date"])
        self.assertIsNone(self.ok(self.c.get(f"/api/v1/projects/{other}"))["actual_release_date"])


class CheckCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual([f["field"] for f in r.json()["field_errors"]], [field] if field else [])
        return r.json()["message"]

    def post(self, url=None, **body):
        return self.c.post(f"{url or self.url}/release-checks", json={"title": "Old saves load", **body})

    def add(self, **body):
        return self.ok(self.post(**body), 201)["id"]

    def checks(self, url=None, **query):
        return self.all_items(f"{url or self.url}/release-checks", **query)

    def get(self, i):
        return next(x for x in self.checks() if x["id"] == i)

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/release-checks/{i}", json=body)

    def audits(self, action):
        with repository.db() as c:
            sql = "SELECT detail_json FROM audit_events WHERE action=? ORDER BY rowid"
            return [json.loads(r[0]) for r in c.execute(sql, (action,))]


class ChecklistTests(CheckCase):
    def test_a_new_check_is_required_and_open(self):
        x = self.get(self.add())
        self.assertEqual((x["required"], x["status"], x["blocking"]), (True, "open", True))
        self.assertEqual((x["evidence"], x["waiver_note"], x["revision"]), (None, None, 1))

    def test_done_needs_evidence_and_waived_a_reason(self):
        i = self.add()
        self.refused(self.patch(i, status="done"), "evidence")
        self.refused(self.patch(i, status="done", evidence=" \n "), "evidence")
        self.refused(self.patch(i, status="waived"), "waiver_note")
        self.refused(self.patch(i, status="waived", evidence="x", waiver_note="y"), "evidence")
        self.refused(self.patch(i, evidence="Not yet"), "evidence")
        self.refused(self.patch(i, waiver_note="Not yet"), "waiver_note")
        self.refused(self.post(status="done"), "evidence")
        self.refused(self.post(status="waived"), "waiver_note")
        self.assertEqual((self.get(i)["status"], self.get(i)["revision"], self.db_count("release_checks")), ("open", 1, 1))  # fmt: skip
        self.ok(self.patch(i, status="done", evidence="Build 1.0.2, ten saves"))
        self.assertEqual((self.get(i)["status"], self.get(i)["blocking"]), ("done", False))
        self.refused(self.patch(i, status="open"), "evidence")  # old evidence never stands for a new check
        self.ok(self.patch(i, status="waived", evidence=None, waiver_note="First release, no old saves"))
        self.assertIs(self.get(i)["blocking"], False)

    def test_every_change_that_matters_is_kept(self):
        i = self.add()
        self.ok(self.patch(i, title="Saves load"))
        self.assertEqual(self.audits("release_check.assessed"), [], "a new title is not an assessment")
        self.ok(self.patch(i, status="done", evidence="Build 1"))
        self.ok(self.patch(i, required=False))
        self.ok(self.patch(i, required=False))  # not a change
        before, after = {"status": "open", "evidence": None}, {"status": "done", "evidence": "Build 1"}
        self.assertEqual(
            self.audits("release_check.assessed"),
            [
                {"title": "Saves load", "before": before, "after": after},
                {"title": "Saves load", "before": {"required": True}, "after": {"required": False}},
            ],
        )
        self.assertEqual(self.get(i)["revision"], 4)

    def test_order_filter_and_pages(self):
        for n in range(5):
            self.add(title=f"C{n}", required=n != 1, **({"status": "done", "evidence": "e"} if n == 3 else {}))
        titles = lambda **q: [x["title"] for x in self.checks(limit=2, **q)]  # noqa: E731
        self.assertEqual(titles(), ["C0", "C1", "C2", "C3", "C4"])
        self.assertEqual((titles(blocking=True), titles(blocking=False)), (["C0", "C2", "C4"], ["C1", "C3"]))

    def test_columns_left_empty_by_another_tool_are_read_as_required_and_open(self):
        with repository.db() as c:
            c.execute("INSERT INTO release_checks (id,project_id,title,required) VALUES ('x',?,'Old',NULL)", (self.p,))
        self.assertEqual([(x["required"], x["status"]) for x in self.checks(blocking=True)], [(True, "open")])
        self.ok(self.patch("x", status="done", evidence="e"))
        self.assertEqual(self.checks(blocking=True), [])

    def test_entries_of_the_other_lists_are_not_in_this_one(self):
        with repository.db() as c:
            for kind in ("launch", "support"):
                sql = "INSERT INTO release_checks (id,project_id,title,kind) VALUES (?,?,?,?)"
                c.execute(sql, (kind, self.p, kind, kind))
        self.assertEqual((self.checks(), self.checks(blocking=True)), ([], []))

    def patch_raw(self, i, url=None):
        return self.c.patch(f"{url or self.url}/release-checks/{i}", json={"title": "x", "revision": 1})

    def test_stale_and_invalid_requests(self):
        i = self.add()
        self.ok(self.patch(i, title="New"))
        self.assertEqual(self.patch_raw(i).status_code, 409)
        self.assertEqual(self.c.delete(f"{self.url}/release-checks/{i}", params={"revision": 1}).status_code, 409)
        self.assertEqual(self.get(i)["title"], "New")
        for field, bad in (
            ("title", " "),
            ("title", "x" * 501),
            ("required", "yes"),
            ("required", None),
            ("status", "passed"),
            ("status", None),
            ("evidence", 5),
            ("relative_days", 3),
        ):
            with self.subTest(field=field, bad=bad):
                self.refused(self.post(**{field: bad}), field)
                self.refused(self.patch(i, **{field: bad}), field)
        self.refused(self.c.patch(f"{self.url}/release-checks/{i}", json={"title": "x"}), "revision")
        self.refused(self.patch(i, kind="launch"), "kind")  # an entry stays in its list
        self.refused(self.post(kind="other"), "kind")

    def test_archive_takes_it_off_the_list_and_keeps_it(self):
        i = self.add()
        self.ok(self.c.delete(f"{self.url}/release-checks/{i}", params={"revision": 1}))
        self.assertEqual(self.checks(), [])
        again = self.c.patch(f"{self.url}/release-checks/{i}", json={"title": "x", "revision": 2})
        self.assertEqual(again.status_code, 404)
        self.assertEqual([x["title"] for x in self.audits("release_check.archived")], ["Old saves load"])
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["release_checks"]
        self.assertEqual([(x["id"], x["kind"]) for x in exported], [(i, "gate")])

    def test_project_isolation(self):
        i = self.add()
        other = f"/api/v1/projects/{self.project('B')}"
        self.assertEqual(self.checks(other), [])
        for r in (
            self.patch_raw(i, other),
            self.c.delete(f"{other}/release-checks/{i}", params={"revision": 1}),
            self.post("/api/v1/projects/nope"),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.get(i)["revision"], 1)
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual((self.post().status_code, self.patch_raw(i).status_code), (404, 404))

    def test_the_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["release"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["release"])

    def test_backup_and_restore(self):
        i = self.add(status="waived", waiver_note="No old saves")
        before = self.checks()
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch(i, status="open", waiver_note=None))
        self.add(title="Later")
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual(self.checks(), before)


class GateTests(CheckCase):
    def setUp(self):
        super().setUp()
        self.g = self.gate("Release")
        self.choose(self.g)

    def gate(self, title, url=None):
        return self.ok(self.c.post(f"{url or self.url}/milestones", json={"title": title}), 201)["id"]

    def choose(self, gate):
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"release_gate_id": gate, "revision": rev}))

    def stored(self, i=None):
        return next(g for g in self.all_items(f"{self.url}/milestones") if g["id"] == (i or self.g))

    def review(self, decision="passed", i=None, **body):
        full = {"decision": decision, "evidence": "e", "review_note": "n", "revision": self.stored(i)["revision"]}
        return self.c.post(f"{self.url}/milestones/{i or self.g}/review", json={**full, **body})

    def history(self):
        return self.ok(self.c.get(f"{self.url}/milestones/{self.g}/reviews"))["items"]

    def test_an_open_required_check_is_refused(self):
        i = self.add()
        message = self.refused(self.review(), None)
        self.assertIn("“Old saves load”", message)
        self.assertEqual((self.stored()["status"], self.stored()["revision"], self.history()), ("pending", 1, []))
        self.ok(self.patch(i, status="done", evidence="Build 1"))
        self.ok(self.review())
        self.assertEqual((self.stored()["status"], self.history()[0]["waived_checks"]), ("passed", []))

    def test_no_reason_for_something_else_gets_past_it(self):
        self.add()
        asset = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Font"}), 201)["id"]
        self.refused(self.review(asset_reason="ok", accepted_assets={asset: 1}), None)

    def test_a_waived_check_passes_and_the_history_keeps_the_reason_as_it_was(self):
        i = self.add(status="waived", waiver_note="First release")
        self.add(title="Reminder", required=False, status="waived", waiver_note="Not needed")
        self.ok(self.review())
        self.ok(self.patch(i, title="Renamed", waiver_note="Another reason"))
        want = [{"id": i, "title": "Old saves load", "waiver_note": "First release"}]
        self.assertEqual(self.history()[0]["waived_checks"], want)

    def test_reminders_and_archived_checks_do_not_hold_it_up(self):
        self.add(title="Reminder", required=False)
        i = self.add()
        self.ok(self.c.delete(f"{self.url}/release-checks/{i}", params={"revision": 1}))
        self.ok(self.review())

    def test_other_decisions_milestones_and_projects_are_not_checked(self):
        self.add()
        for decision in ("ready_for_review", "deferred", "failed", "pending"):
            self.ok(self.review(decision))
        self.ok(self.review(i=self.gate("Demo")))
        self.choose(None)
        self.ok(self.review())
        mine, self.url = self.url, f"/api/v1/projects/{self.project('B')}"
        self.g = self.gate("Release")
        self.choose(self.g)
        self.ok(self.review())
        self.assertEqual(len(self.checks(mine, blocking=True)), 1)

    def test_a_passed_gate_stays_passed_but_passing_again_is_checked(self):
        self.ok(self.review())
        self.add()
        self.assertEqual(self.stored()["status"], "passed")
        self.refused(self.review(), None)

    def test_a_long_list_is_shortened_in_the_message(self):
        for n in range(7):
            self.add(title=f"C{n}")
        message = self.refused(self.review(), None)
        self.assertIn("“C4” and 2 more", message)
        self.assertNotIn("C5", message)

    def test_a_check_added_at_the_same_time_ends_cleanly(self):
        got = {}
        revision = self.stored()["revision"]
        body = {"decision": "passed", "evidence": "e", "review_note": "n", "revision": revision}
        gate = f"{self.url}/milestones/{self.g}/review"
        threads = [
            threading.Thread(target=lambda: got.update(review=self.c.post(gate, json=body).status_code)),
            threading.Thread(target=lambda: got.update(add=self.post().status_code)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(got["add"], 201)
        self.assertEqual(self.stored()["status"], {200: "passed", 422: "pending"}[got["review"]])

    def test_the_database_refuses_a_check_without_a_project(self):
        with self.assertRaises(sqlite3.IntegrityError), repository.db() as c:
            c.execute("INSERT INTO release_checks (id,project_id,title) VALUES ('x','nope','T')")
