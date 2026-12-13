"""LC-15c (D-063): the launch-day checklist and the support reviews, with days counted from the release."""

import json
import sqlite3

from test_release_checks import CheckCase, day
from launch_control import repository


class ListCase(CheckCase):
    def launch(self, title="Press release", relative_days=0, **body):
        return self.add(kind="launch", title=title, relative_days=relative_days, **body)

    def support(self, title="First review", relative_days=7, **body):
        return self.add(kind="support", title=title, relative_days=relative_days, **body)

    def get(self, i):
        return next(x for kind in ("gate", "launch", "support") for x in self.checks(kind=kind) if x["id"] == i)

    def preview(self, **days):
        return self.c.post(f"{self.url}/rebaseline/preview", json=days)

    def commit(self, found, **days):
        body = {**days, "digest": found["digest"], "revision": found["revision"]}
        return self.c.post(f"{self.url}/rebaseline/commit", json=body)

    def release(self, **days):
        return self.ok(self.commit(self.ok(self.preview(**days)), **days))["moved"]

    def month(self, month):
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"preferred_release_month": month, "revision": rev}))

    def due(self, i):
        return self.get(i)["due_date"]


class RuleTests(ListCase):
    def test_each_entry_is_in_its_own_list_only(self):
        ids = {"gate": self.add(), "launch": self.launch(), "support": self.support()}
        for kind, i in ids.items():
            self.assertEqual([(x["id"], x["kind"]) for x in self.checks(kind=kind)], [(i, kind)])
        self.assertEqual([x["id"] for x in self.checks()], [ids["gate"]], "the gate is the default")
        self.assertEqual(self.c.get(f"{self.url}/release-checks", params={"kind": "other"}).status_code, 422)

    def test_only_the_gate_requires_anything(self):
        for i in (self.launch(), self.support()):
            x = self.get(i)
            self.assertEqual((x["required"], x["blocking"], x["status"]), (False, False, "open"))
            self.refused(self.patch(i, required=True), "required")
        self.refused(self.post(kind="launch", relative_days=0, required=True), "required")
        for kind in ("launch", "support"):
            self.assertEqual(self.checks(kind=kind, blocking=True), [])

    def test_open_entries_do_not_hold_up_the_gate(self):
        self.launch()
        self.support()
        gate = self.ok(self.c.post(f"{self.url}/milestones", json={"title": "Release"}), 201)["id"]
        self.ok(self.c.patch(self.url, json={"release_gate_id": gate, "revision": 1}))
        review = {"decision": "passed", "evidence": "e", "review_note": "n", "revision": 1}
        self.ok(self.c.post(f"{self.url}/milestones/{gate}/review", json=review))

    def test_the_launch_list_ends_with_the_release_and_support_starts_after_it(self):
        for kind, good, bad in (("launch", (-3650, -1, 0), (1, 3651, None)), ("support", (1, 3650), (0, -1, None))):
            for days in good:
                self.add(kind=kind, relative_days=days)
            i = self.checks(kind=kind)[0]["id"]
            for days in (*bad, "1", 1.5, True):
                with self.subTest(kind=kind, days=days):
                    self.refused(self.post(kind=kind, relative_days=days), "relative_days")
                    self.refused(self.patch(i, relative_days=days), "relative_days")
            self.refused(self.post(kind=kind), "relative_days")
        self.refused(self.post(relative_days=0), "relative_days")

    def test_what_done_needs_depends_on_the_list(self):
        launch, support = self.launch(), self.support()
        self.ok(self.patch(launch, status="done"))
        self.refused(self.patch(support, status="done"), "evidence")
        self.ok(self.patch(support, status="done", evidence="Two crashes, one refund"))
        for i in (self.launch("B"), self.support("B")):
            self.refused(self.patch(i, status="waived"), "waiver_note")
            self.refused(self.patch(i, evidence="Not yet"), "evidence")
            self.ok(self.patch(i, status="waived", waiver_note="Not for this game"))
        self.refused(self.patch(support, status="open"), "evidence")
        self.ok(self.patch(support, status="open", evidence=None))

    def test_order_is_by_day_then_as_entered_also_over_pages(self):
        for title, days in (("C", 0), ("A", -7), ("D", 0), ("B", -1), ("E", 0)):
            self.launch(title, days)
        self.assertEqual([x["title"] for x in self.checks(kind="launch", limit=2)], list("ABCDE"))
        cursor = self.ok(self.c.get(f"{self.url}/release-checks", params={"kind": "launch", "limit": 1}))["next_cursor"]
        r = self.c.get(f"{self.url}/release-checks", params={"kind": "support", "cursor": cursor})
        self.refused(r, "cursor")

    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        i = self.support()
        self.assertEqual(self.checks(other, kind="support"), [])
        edit = self.c.patch(f"{other}/release-checks/{i}", json={"title": "x", "revision": 1})
        gone = self.c.delete(f"{other}/release-checks/{i}", params={"revision": 1})
        self.assertEqual((edit.status_code, gone.status_code, self.get(i)["revision"]), (404, 404, 1))

    def test_changes_of_the_day_are_kept(self):
        i = self.support()
        self.ok(self.patch(i, relative_days=14))
        self.assertEqual(
            self.audits("release_check.assessed"),
            [{"title": "First review", "before": {"relative_days": 7}, "after": {"relative_days": 14}}],
        )
        self.assertEqual(self.patch(i, relative_days=30, revision=1).status_code, 409)
        self.assertEqual(self.get(i)["relative_days"], 14)

    def test_backup_and_restore(self):
        self.release(release_date="2031-06-10")
        self.launch()
        self.support()
        before = [self.checks(kind=k) for k in ("launch", "support")]
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.release(release_date="2031-07-10")
        self.support("Later")
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual([self.checks(kind=k) for k in ("launch", "support")], before)


class DayTests(ListCase):
    def test_without_a_release_day_there_is_none_and_a_month_gives_a_span(self):
        i = self.support(relative_days=30)
        self.assertEqual((self.due(i), self.get(i)["tentative"]), (None, None))
        self.month("2031-06")
        x = self.get(i)
        self.assertEqual((x["due_date"], x["overdue"]), (None, False))
        self.assertEqual(x["tentative"], {"earliest": "2031-07-01", "latest": "2031-07-30"})
        self.ok(self.patch(i, status="waived", waiver_note="No"))
        self.assertIsNone(self.get(i)["tentative"])

    def test_the_plan_counts_until_the_release_is_recorded(self):
        launch, support = self.launch(relative_days=-1), self.support(relative_days=30)
        self.assertEqual(self.release(release_date=day(-10)), 2)
        self.assertEqual((self.due(launch), self.due(support)), (day(-11), day(20)))
        found = self.ok(self.preview(actual_release_date=day(-7)))
        self.assertEqual(
            [(x["type"], x["before"]["latest"], x["after"]["latest"]) for x in found["items"]],
            [("launch", day(-11), day(-8)), ("support", day(20), day(23))],
        )
        self.assertEqual(self.due(support), day(20), "a preview moves nothing")
        self.assertEqual(self.ok(self.commit(found, actual_release_date=day(-7)))["moved"], 2)
        self.assertEqual((self.due(launch), self.due(support)), (day(-8), day(23)))
        self.assertEqual(self.get(support)["revision"], 1, "nothing of the entry itself changed")
        self.assertEqual(self.release(actual_release_date=None), 2)
        self.assertEqual(self.due(support), day(20))

    def test_the_audit_log_keeps_what_moved(self):
        i = self.support(relative_days=1)
        self.release(release_date="2032-02-28")
        self.release(release_date=None)
        moved = [x["release_checks"] for x in self.audits("project.release_day_changed")]
        self.assertEqual(
            moved,
            [
                [{"release_check_id": i, "before": None, "after": "2032-02-29"}],
                [{"release_check_id": i, "before": "2032-02-29", "after": None}],
            ],
        )

    def test_only_open_entries_have_a_day_and_move(self):
        done = self.launch("Done", status="done")
        waived = self.support("Waived", status="waived", waiver_note="No")
        gone = self.support("Archived")
        self.ok(self.c.delete(f"{self.url}/release-checks/{gone}", params={"revision": 1}))
        self.add(title="Gate")
        self.assertEqual(self.ok(self.preview(release_date="2031-06-10"))["total"], 0)
        self.assertEqual(self.release(release_date="2031-06-10"), 0)
        self.assertEqual((self.due(done), self.due(waived)), (None, None))
        self.ok(self.patch(done, status="open"))
        self.assertEqual(self.due(done), "2031-06-10", "reopened, it has the day of the current release")

    def test_a_new_or_changed_entry_makes_a_preview_stale(self):
        i = self.support()
        for change in (
            lambda: self.launch(),
            lambda: self.ok(self.patch(i, relative_days=8)),
            lambda: self.ok(self.patch(i, status="done", evidence="Fine")),
        ):
            found = self.ok(self.preview(release_date="2031-06-10"))
            change()
            self.assertEqual(self.commit(found, release_date="2031-06-10").status_code, 409)
        self.assertIsNone(self.ok(self.c.get(self.url))["planned_release_date"])

    def test_a_day_outside_the_years_of_the_app_is_refused(self):
        self.release(release_date="2199-12-30")
        self.support(relative_days=1)
        self.refused(self.post(kind="support", relative_days=2), "relative_days")
        i = self.support("Closed", relative_days=2, status="done", evidence="e")
        self.refused(self.patch(i, status="open", evidence=None), "relative_days")
        self.assertEqual(len(self.checks(kind="support")), 2)
        self.refused(self.preview(release_date="2199-12-31"), "relative_days")

    def test_overdue_is_after_its_day_on_the_users_calendar(self):
        self.release(release_date="2031-06-10")
        self.support("Week", 7)
        self.support("Month", 30)
        self.support("Closed", 1, status="done", evidence="e")
        titles = lambda today, late=True: [  # noqa: E731
            x["title"] for x in self.checks(kind="support", overdue=late, today=today)
        ]
        self.assertEqual(titles("2031-06-17"), [])
        self.assertEqual((titles("2031-06-18"), titles("2031-06-18", False)), (["Week"], ["Closed", "Month"]))
        shown = {x["title"]: x["overdue"] for x in self.checks(kind="support", today="2031-06-18")}
        self.assertEqual(shown, {"Week": True, "Month": False, "Closed": False})

    def test_nothing_is_overdue_without_a_release_day(self):
        self.launch()
        self.month("2020-01")
        self.assertEqual(self.checks(kind="launch", overdue=True), [])

    def test_the_calendar_has_the_open_ones_on_their_day(self):
        self.launch("Upload", -1)
        self.support("Review", 30)
        self.launch("Done", 0, status="done")
        self.add(title="Gate")
        other = self.project("B")
        query = {"start": "2031-06-01", "end": "2031-07-10"}
        feed = lambda p=self.p, **q: [  # noqa: E731
            (x["type"], x["title"], x["starts"], x["relative_days"], x["status"])
            for x in self.all_items(f"/api/v1/projects/{p}/calendar", **{**query, **q})
        ]
        self.assertEqual(feed(), [])
        self.release(release_date="2031-06-10")
        upload, review = ("launch", "Upload", "2031-06-09", -1, None), ("support", "Review", "2031-07-10", 30, None)
        self.assertEqual(feed(), [upload], "the end is not included")
        self.assertEqual(feed(end="2031-07-11", limit=1), [upload, review])
        self.assertEqual((feed(other), feed(precision="month")), ([], []))

    def test_another_project_keeps_its_days(self):
        mine, other = self.url, f"/api/v1/projects/{self.project('B')}"
        self.ok(self.post(other, kind="support", relative_days=7), 201)
        self.support()
        self.assertEqual(self.release(release_date="2031-06-10"), 1)
        self.assertEqual([x["due_date"] for x in self.checks(other, kind="support")], [None])
        self.assertEqual([x["due_date"] for x in self.checks(mine, kind="support")], ["2031-06-17"])

    def test_a_failure_part_way_changes_nothing(self):
        self.support()
        self.ok(self.c.post(f"{self.url}/tasks", json={"title": "T", "relative_days": 1}), 201)
        with repository.db() as c:
            c.execute("CREATE TRIGGER no_audit BEFORE INSERT ON audit_events BEGIN SELECT RAISE(ABORT,'full'); END")
        found = self.ok(self.preview(release_date="2031-06-10"))
        self.assertGreaterEqual(self.commit(found, release_date="2031-06-10").status_code, 400)
        with repository.db() as c:
            c.execute("DROP TRIGGER no_audit")
        self.assertIsNone(self.ok(self.c.get(self.url))["planned_release_date"])
        self.assertEqual([x["due_date"] for x in self.checks(kind="support")], [None])

    def test_rows_of_another_tool_do_not_break_the_lists(self):
        self.release(release_date="2199-12-31")
        with repository.db() as c:
            sql = "INSERT INTO release_checks (id,project_id,title,kind,relative_days,required) VALUES (?,?,?,?,?,1)"
            c.execute(sql, ("a", self.p, "No day", "support", None))
            c.execute(sql, ("b", self.p, "Far", "support", 3650))
        got = [(x["title"], x["required"], x["blocking"]) for x in self.checks(kind="support")]
        self.assertEqual(got, [("No day", False, False), ("Far", False, False)])
        with self.assertRaises(sqlite3.IntegrityError), repository.db() as c:
            c.execute(sql, ("c", "nope", "T", "launch", 0))

    def test_exports_have_every_list(self):
        self.launch()
        self.support()
        found = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["release_checks"]
        self.assertEqual([(x["kind"], x["relative_days"]) for x in found], [("launch", 0), ("support", 7)])
        self.assertNotIn("due_date", json.dumps(found))
