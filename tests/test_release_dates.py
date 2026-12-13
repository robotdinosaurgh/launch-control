"""LC-08c (D-041): dates counted from the release. A month never becomes a day, only open tasks counted from the
release follow it, and nothing moves that a preview did not show."""

import json

from support import AppTestCase
from launch_control import repository


class ReleaseCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual([e["field"] for e in r.json()["field_errors"]], [field], r.text)

    def sql(self, statement, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(statement, args)]

    def month(self, month):
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"revision": rev, "preferred_release_month": month}))

    def preview(self, url=None, **body):
        return self.c.post(f"{url or self.url}/rebaseline/preview", json=body)

    def commit(self, day, found, url=None):
        body = {"release_date": day, "digest": found["digest"], "revision": found["revision"]}
        return self.c.post(f"{url or self.url}/rebaseline/commit", json=body)

    def release(self, day):
        return self.ok(self.commit(day, self.ok(self.preview(release_date=day))))["moved"]

    def due(self, i):
        return self.get_task(self.p, i)["due_date"]

    def edit(self, i, **body):
        return self.patch_task(self.p, i, revision=self.get_task(self.p, i)["revision"], **body)


class RelativeTaskTests(ReleaseCase):
    def test_without_any_release_there_is_no_date(self):
        t = self.get_task(self.p, self.task(self.p, relative_days=30))
        self.assertEqual((t["relative_days"], t["due_date"], t["tentative"]), (30, None, None))

    def test_a_preferred_month_gives_a_tentative_span_and_never_a_due_date(self):
        self.month("2032-02")
        for days, earliest, latest in [
            (0, "2032-02-01", "2032-02-29"),
            (30, "2032-03-02", "2032-03-30"),
            (-7, "2032-01-25", "2032-02-22"),
        ]:
            with self.subTest(days=days):
                t = self.get_task(self.p, self.task(self.p, relative_days=days))
                self.assertEqual(t["tentative"], {"earliest": earliest, "latest": latest})
                self.assertIsNone(t["due_date"])
                self.assertIs(t["overdue"], False)
        feed = self.ok(self.c.get(f"{self.url}/calendar", params={"start": "2032-01-01", "end": "2032-05-01"}))
        self.assertEqual(feed["items"], [], "a tentative date is never placed on a day")

    def test_months_without_a_span_do_not_break_the_list(self):
        self.task(self.p, relative_days=3650)
        for month in ("0000-01", "9999-12"):
            self.sql("UPDATE projects SET preferred_release_month=?", month)
            self.assertIsNone(self.ok(self.c.get(f"{self.url}/tasks"))["items"][0]["tentative"])

    def test_a_known_release_day_gives_the_due_date(self):
        self.month("2031-02")
        self.release("2031-03-01")
        for days, due in ((0, "2031-03-01"), (-1, "2031-02-28"), (30, "2031-03-31")):
            t = self.get_task(self.p, self.task(self.p, relative_days=days))
            self.assertEqual((t["due_date"], t["tentative"]), (due, None))
        feed = self.ok(self.c.get(f"{self.url}/calendar", params={"start": "2031-03-01", "end": "2031-04-01"}))
        self.assertEqual([(x["starts"], x["relative_days"]) for x in feed["items"]], [("2031-03-01", 0), ("2031-03-31", 30)])  # fmt: skip

    def test_counting_is_by_days_across_clock_changes_and_leap_days(self):
        self.release("2032-02-28")
        for days, due in ((1, "2032-02-29"), (2, "2032-03-01"), (30, "2032-03-29"), (366, "2033-02-28")):
            self.assertEqual(self.due(self.task(self.p, relative_days=days)), due)

    def test_a_due_date_typed_by_hand_is_never_replaced(self):
        self.release("2031-06-10")
        both = {"title": "T", "relative_days": 1, "due_date": "2031-01-01"}
        self.refused(self.c.post(f"{self.url}/tasks", json=both), "due_date")
        i = self.task(self.p, due_date="2031-01-01")
        self.refused(self.edit(i, relative_days=1), "due_date")
        self.refused(self.edit(i, relative_days=1, due_date="2031-01-01"), "due_date")
        self.assertEqual((self.due(i), self.get_task(self.p, i)["relative_days"]), ("2031-01-01", None))
        self.ok(self.edit(i, relative_days=1, due_date=None))
        self.assertEqual(self.due(i), "2031-06-11")
        self.refused(self.edit(i, due_date="2031-07-01"), "due_date")  # as a drag on the calendar would
        self.refused(self.edit(i, due_date=None), "due_date")
        self.ok(self.edit(i, title="Resent", due_date="2031-06-11", relative_days=1))
        self.ok(self.edit(i, relative_days=5))
        self.assertEqual(self.due(i), "2031-06-15")
        self.ok(self.edit(i, relative_days=None))
        self.assertEqual(self.due(i), "2031-06-15", "the date stays, now as an ordinary one")
        self.ok(self.edit(i, due_date="2031-07-01"))

    def test_invalid_days(self):
        for bad in (3651, -3651, 1.5, "7", True):
            self.refused(self.c.post(f"{self.url}/tasks", json={"title": "T", "relative_days": bad}), "relative_days")
        self.release("2199-12-31")
        self.refused(self.c.post(f"{self.url}/tasks", json={"title": "T", "relative_days": 1}), "relative_days")
        self.assertEqual(self.db_count("tasks"), 0)

    def test_filter_and_order(self):
        for title, days in (("after", 10), ("plain", None), ("before", -10), ("day", 0)):
            self.task(self.p, title=title, relative_days=days)
        get = lambda **q: [t["title"] for t in self.all_items(f"{self.url}/tasks", limit=1, **q)]  # noqa: E731
        self.assertEqual(get(relative=True, sort="release"), ["before", "day", "after"])
        self.assertEqual(get(relative=False), ["plain"])
        self.assertEqual(get(sort="release"), ["before", "day", "after", "plain"])


class RebaselineTests(ReleaseCase):
    def test_preview_shows_the_change_and_changes_nothing(self):
        self.month("2031-06")
        i = self.task(self.p, title="Patch", relative_days=7)
        before = self.sql("SELECT * FROM tasks"), self.sql("SELECT * FROM projects")
        found = self.ok(self.preview(release_date="2031-06-12"))
        self.assertEqual(found["total"], 1)
        item = found["items"][0]
        self.assertEqual((item["id"], item["relative_days"]), (i, 7))
        self.assertEqual(item["before"], {"earliest": "2031-06-08", "latest": "2031-07-07"})
        self.assertEqual(item["after"], {"earliest": "2031-06-19", "latest": "2031-06-19"})
        self.assertEqual((self.sql("SELECT * FROM tasks"), self.sql("SELECT * FROM projects")), before)
        self.assertEqual(self.db_count("audit_events"), 0)

    def test_only_open_tasks_counted_from_the_release_move(self):
        self.release("2031-06-10")
        add = lambda title, **b: self.task(self.p, title=title, **b)  # noqa: E731
        moving = add("open", relative_days=7)
        done = add("done", relative_days=7, status="done", completion_note="ok")
        canceled = add("canceled", relative_days=7, status="canceled")
        add("dated", due_date="2031-06-17", dependencies=[moving])
        add("month", planning_month="2031-06")
        self.ok(self.c.post(f"{self.url}/milestones", json={"title": "G", "target_date": "2031-06-17"}), 201)
        self.ok(self.c.post(f"{self.url}/events", json={"title": "E", "start_date": "2031-06-10"}), 201)
        others = lambda: [  # noqa: E731
            self.sql("SELECT * FROM tasks WHERE id!=?", moving),
            self.sql("SELECT * FROM milestones"),
            self.sql("SELECT * FROM events"),
        ]
        before = others()
        self.assertEqual(self.release("2031-07-01"), 1)
        self.assertEqual(self.due(moving), "2031-07-08")
        self.assertEqual(others(), before)
        self.assertEqual((self.due(done), self.due(canceled)), ("2031-06-17", "2031-06-17"))
        detail = self.sql("SELECT detail_json FROM audit_events WHERE action='project.release_day_changed'")[-1][0]
        self.assertEqual(
            json.loads(detail),
            {
                "before": "2031-06-10",
                "after": "2031-07-01",
                "tasks": [{"task_id": moving, "before": "2031-06-17", "after": "2031-07-08"}],
                "milestones": [],
                "release_checks": [],
            },
        )

    def test_the_release_day_comes_before_the_preferred_month(self):
        self.month("2031-06")
        self.release("2031-09-01")
        i = self.task(self.p, relative_days=1)
        self.assertEqual(self.ok(self.preview(preferred_release_month="2031-12"))["total"], 0)
        self.month("2031-12")
        self.assertEqual(self.due(i), "2031-09-02")

    def test_changing_the_preferred_month_can_be_previewed(self):
        self.month("2031-06")
        self.task(self.p, relative_days=0)
        item = self.ok(self.preview(preferred_release_month="2031-07"))["items"][0]
        self.assertEqual((item["before"]["earliest"], item["after"]["latest"]), ("2031-06-01", "2031-07-31"))
        self.assertIsNone(self.ok(self.preview(preferred_release_month=None))["items"][0]["after"])

    def test_clearing_the_release_day_makes_dates_tentative_again(self):
        self.month("2031-06")
        self.release("2031-06-10")
        i = self.task(self.p, relative_days=0)
        self.assertEqual(self.release(None), 1)
        t = self.get_task(self.p, i)
        self.assertEqual((t["due_date"], t["tentative"]["earliest"]), (None, "2031-06-01"))

    def test_a_commit_does_only_what_its_preview_showed(self):
        self.release("2031-06-10")
        i = self.task(self.p, relative_days=0)
        day = "2031-07-01"
        changes = {
            "a new task": lambda: self.task(self.p, relative_days=3),
            "an edited task": lambda: self.ok(self.edit(i, title="x")),
            "an edited project": lambda: self.month("2031-07"),
        }
        for name, change in changes.items():
            with self.subTest(name):
                found = self.ok(self.preview(release_date=day))
                change()
                self.assertEqual(self.commit(day, found).status_code, 409)
        found = self.ok(self.preview(release_date=day))
        self.assertEqual(self.commit("2031-08-01", found).status_code, 409, "another day than previewed")
        self.assertEqual(self.due(i), "2031-06-10")
        self.ok(self.commit(day, found))
        self.assertEqual(self.commit(day, found).status_code, 409, "a preview is used once")
        self.assertEqual(self.due(i), day)

    def test_a_failure_part_way_changes_nothing(self):
        self.release("2031-06-10")
        for n in range(3):
            self.task(self.p, relative_days=n)
        before = self.sql("SELECT * FROM tasks"), self.sql("SELECT * FROM projects")
        self.sql(
            "CREATE TRIGGER stop BEFORE UPDATE ON tasks WHEN NEW.relative_days=2"
            " BEGIN SELECT RAISE(ABORT,'synthetic failure'); END"
        )
        found = self.ok(self.preview(release_date="2031-07-01"))
        self.assertGreaterEqual(self.commit("2031-07-01", found).status_code, 400)
        self.assertEqual((self.sql("SELECT * FROM tasks"), self.sql("SELECT * FROM projects")), before)

    def test_reopening_takes_up_the_current_release_day_and_says_so(self):
        self.release("2031-06-10")
        i = self.task(self.p, relative_days=1, status="done", completion_note="ok")
        self.release("2031-07-10")
        self.ok(self.edit(i, title="Still done"))
        self.assertEqual(self.due(i), "2031-06-11")
        self.assertEqual(self.ok(self.edit(i, status="in_progress"))["new_due_date"], "2031-07-11")
        self.assertEqual(self.due(i), "2031-07-11")
        self.assertNotIn("new_due_date", self.ok(self.edit(i, status="blocked")))

    def test_many_tasks(self):
        self.release("2031-06-10")
        for n in range(105):
            self.task(self.p, relative_days=n)
        found = self.ok(self.preview(release_date="2031-06-11"))
        self.assertEqual((found["total"], len(found["items"])), (105, 100))
        self.assertEqual(self.ok(self.commit("2031-06-11", found))["moved"], 105)

    def test_bad_requests_and_other_projects(self):
        for bad in ("2031-06", "2031-02-30", "1899-12-31", 20310610):
            self.refused(self.preview(release_date=bad), "release_date")
        self.refused(self.c.post(f"{self.url}/rebaseline/commit", json={"digest": "x", "revision": 1}), "release_date")
        self.refused(self.c.patch(self.url, json={"revision": 1, "actual_release_date": "2031-06-10"}), "actual_release_date")  # fmt: skip
        self.task(self.p, relative_days=0)
        other = self.project("Other")
        theirs = self.task(other, relative_days=0)
        found = self.ok(self.preview(release_date="2031-06-10"))
        self.assertEqual(self.commit("2031-06-10", found, url=f"/api/v1/projects/{other}").status_code, 409)
        self.assertEqual(self.preview(url="/api/v1/projects/nope", release_date="2031-06-10").status_code, 404)
        self.ok(self.commit("2031-06-10", found))
        self.assertIsNone(self.get_task(other, theirs)["due_date"])
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": found["revision"] + 1}))
        self.assertEqual(self.preview(release_date="2031-06-11").status_code, 404)


class RelativeMilestoneTests(ReleaseCase):
    """LC-08d (D-042): the same rules for milestones; a passed one is a record."""

    def gate(self, **body):
        return self.ok(self.c.post(f"{self.url}/milestones", json={"title": "G", **body}), 201)["id"]

    def get(self, i):
        return next(g for g in self.all_items(f"{self.url}/milestones") if g["id"] == i)

    def target(self, i):
        return self.get(i)["target_month"], self.get(i)["target_date"]

    def patch(self, i, **body):
        return self.c.patch(f"{self.url}/milestones/{i}", json={"revision": self.get(i)["revision"], **body})

    def review(self, i, decision):
        body = {"decision": decision, "evidence": "e", "review_note": "n", "revision": self.get(i)["revision"]}
        return self.ok(self.c.post(f"{self.url}/milestones/{i}/review", json=body))

    def test_tentative_until_the_release_day_is_known(self):
        self.month("2031-06")
        i = self.gate(relative_days=30)
        self.assertEqual(self.get(i)["tentative"], {"earliest": "2031-07-01", "latest": "2031-07-30"})
        self.assertEqual(self.target(i), (None, None))
        found = self.ok(self.preview(release_date="2031-06-10"))
        self.assertEqual([(x["type"], x["after"]["latest"]) for x in found["items"]], [("milestone", "2031-07-10")])
        self.assertEqual(self.ok(self.commit("2031-06-10", found))["moved"], 1)
        self.assertEqual((self.target(i), self.get(i)["tentative"]), (("2031-07", "2031-07-10"), None))
        feed = self.ok(self.c.get(f"{self.url}/calendar", params={"start": "2031-07-01", "end": "2031-08-01"}))
        self.assertEqual([(x["type"], x["starts"], x["relative_days"]) for x in feed["items"]], [("milestone", "2031-07-10", 30)])  # fmt: skip
        self.release(None)
        self.assertEqual(self.target(i), (None, None))

    def test_a_target_set_by_hand_is_never_replaced(self):
        self.release("2031-06-10")
        self.refused(
            self.c.post(f"{self.url}/milestones", json={"title": "G", "relative_days": 1, "target_month": "2031-01"}),
            "target_month",
        )
        for body, field in (
            ({"target_month": "2031-01"}, "target_month"),
            ({"target_date": "2031-01-02"}, "target_date"),
        ):
            with self.subTest(body=body):
                i = self.gate(**body)
                before = self.target(i)
                self.assertEqual(self.patch(i, relative_days=1).status_code, 422)
                self.assertEqual((self.target(i), self.get(i)["relative_days"]), (before, None))
                self.ok(self.patch(i, relative_days=1, target_month=None, target_date=None))
                self.assertEqual(self.target(i), ("2031-06", "2031-06-11"))
                self.assertEqual(self.patch(i, **body).status_code, 422)
                self.assertEqual(self.patch(i, target_date=None).status_code, 422)
                self.ok(self.patch(i, title="Same", target_month="2031-06", target_date="2031-06-11"))
                self.ok(self.patch(i, relative_days=None))
                self.assertEqual(self.target(i), ("2031-06", "2031-06-11"), "kept, now as an ordinary target")
                self.ok(self.patch(i, **{"target_date": None, **body}))

    def test_invalid_days(self):
        for bad in (3651, 1.5, "7", True):
            self.refused(self.c.post(f"{self.url}/milestones", json={"title": "G", "relative_days": bad}), "relative_days")  # fmt: skip
        self.assertEqual(self.db_count("milestones"), 0)

    def test_every_state_but_passed_moves(self):
        self.release("2031-06-10")
        gates = {s: self.gate(title=s, relative_days=0) for s in ("pending", "ready_for_review", "deferred", "failed", "passed")}  # fmt: skip
        plain = self.gate(target_date="2031-06-10")
        task = self.task(self.p, relative_days=0)
        for state, i in gates.items():
            if state != "pending":
                self.review(i, state)
        passed = self.get(gates["passed"]), self.get(plain)
        self.assertEqual(self.release("2031-07-01"), 5)
        self.assertEqual((self.get(gates["passed"]), self.get(plain)), passed)
        for state, i in gates.items():
            if state != "passed":
                self.assertEqual((self.target(i), self.get(i)["status"]), (("2031-07", "2031-07-01"), state))
        self.assertEqual(self.due(task), "2031-07-01")
        detail = json.loads(self.sql("SELECT detail_json FROM audit_events ORDER BY rowid DESC LIMIT 1")[0][0])
        self.assertEqual((len(detail["tasks"]), len(detail["milestones"])), (1, 4))

    def test_taking_back_a_pass_takes_up_the_current_release_day_and_says_so(self):
        self.release("2031-06-10")
        i = self.gate(relative_days=5)
        self.assertNotIn("new_target_date", self.review(i, "passed"))
        self.release("2031-07-10")
        self.assertNotIn("new_target_date", self.review(i, "passed"))
        self.assertEqual(self.target(i), ("2031-06", "2031-06-15"))
        self.assertEqual(self.review(i, "deferred")["new_target_date"], "2031-07-15")
        self.assertEqual(self.target(i), ("2031-07", "2031-07-15"))
        reviews = self.ok(self.c.get(f"{self.url}/milestones/{i}/reviews"))
        self.assertEqual(reviews["total"], 3)

    def test_a_changed_milestone_makes_the_preview_stale(self):
        i = self.gate(relative_days=0)
        found = self.ok(self.preview(release_date="2031-06-10"))
        self.ok(self.patch(i, title="x"))
        self.assertEqual(self.commit("2031-06-10", found).status_code, 409)
        self.assertEqual(self.target(i), (None, None))
