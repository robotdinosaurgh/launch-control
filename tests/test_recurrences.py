"""LC-08b (D-040): recurring tasks. A schedule is explicit, tasks are created only on request, and each occurrence
gets one task however often it is asked for."""

import base64
import concurrent.futures
import datetime
import json

from support import AppTestCase
from fixtures import synthetic_phase1 as fx
from launch_control import repository
from launch_control.services import recurrences as svc


class RecurrenceCase(AppTestCase):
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
        return r.json()["message"]

    def rule(self, **body):
        body = {"title": "Devlog", "interval_days": 14, "anchor_date": "2031-01-06", **body}
        return self.ok(self.c.post(f"{self.url}/recurrences", json=body), 201)["id"]

    def get(self, i):
        return next(r for r in self.all_items(f"{self.url}/recurrences") if r["id"] == i)

    def patch(self, i, rev, **body):
        return self.c.patch(f"{self.url}/recurrences/{i}", json={"revision": rev, **body})

    def preview(self, i, start, end, url=None):
        return self.c.get(f"{url or self.url}/recurrences/{i}/occurrences", params={"start": start, "end": end})

    def create(self, i, start, end, rev=1, url=None):
        body = {"start": start, "end": end, "revision": rev}
        return self.c.post(f"{url or self.url}/recurrences/{i}/tasks", json=body)

    def tasks(self):
        return self.all_items(f"{self.url}/tasks", sort="created")

    def due(self):
        return [t["due_date"] for t in self.tasks()]

    def sql(self, statement, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(statement, args)]


class RuleTests(RecurrenceCase):
    def test_a_rule_keeps_what_was_entered_and_creates_no_tasks(self):
        i = self.rule(cadence="every other Monday", workstream="Marketing", acceptance_criteria="Posted")
        got = self.get(i)
        self.assertEqual((got["interval_days"], got["anchor_date"]), (14, "2031-01-06"))
        self.assertEqual((got["cadence"], got["workstream"]), ("every other Monday", "Marketing"))
        self.assertEqual(self.tasks(), [])

    def test_interval_and_first_day_belong_together(self):
        post = lambda **b: self.c.post(f"{self.url}/recurrences", json={"title": "R", **b})  # noqa: E731
        self.refused(post(interval_days=7), "anchor_date")
        self.refused(post(anchor_date="2031-01-06"), "interval_days")
        i = self.ok(post(cadence="every 2-4 weeks"), 201)["id"]
        self.refused(self.patch(i, 1, interval_days=7), "anchor_date")
        self.ok(self.patch(i, 1, interval_days=7, anchor_date="2031-01-06"))
        self.refused(self.patch(i, 2, anchor_date=None), "anchor_date")
        self.ok(self.patch(i, 2, interval_days=None, anchor_date=None))
        self.assertEqual((self.get(i)["interval_days"], self.get(i)["cadence"]), (None, "every 2-4 weeks"))

    def test_invalid_rules_are_refused(self):
        for body, field in [
            ({"title": " "}, "title"),
            ({"interval_days": 0}, "interval_days"),
            ({"interval_days": -7}, "interval_days"),
            ({"interval_days": 1.5}, "interval_days"),
            ({"interval_days": True}, "interval_days"),
            ({"interval_days": "7"}, "interval_days"),
            ({"interval_days": 3651}, "interval_days"),
            ({"anchor_date": "2031-02-29"}, "anchor_date"),
            ({"anchor_date": "2031-02"}, "anchor_date"),
            ({"cadence": None}, "cadence"),
            ({"recurrence_id": "x"}, "recurrence_id"),
        ]:
            with self.subTest(body=body):
                base = {"title": "R", "interval_days": 7, "anchor_date": "2031-01-06"}
                self.refused(self.c.post(f"{self.url}/recurrences", json={**base, **body}), field)
        self.assertEqual(self.db_count("recurrences"), 0)

    def test_partial_and_stale_edits(self):
        i = self.rule(workstream="Marketing")
        self.ok(self.patch(i, 1, title="Renamed"))
        got = self.get(i)
        self.assertEqual((got["title"], got["workstream"], got["interval_days"]), ("Renamed", "Marketing", 14))
        self.assertEqual(self.patch(i, 1, title="Stale").status_code, 409)
        self.assertEqual(self.get(i)["title"], "Renamed")

    def test_archiving_stops_the_rule_and_keeps_its_tasks(self):
        i = self.rule()
        self.ok(self.create(i, "2031-01-06", "2031-01-20"))
        before = self.sql("SELECT * FROM tasks")
        archive = lambda rev: self.c.delete(f"{self.url}/recurrences/{i}", params={"revision": rev})  # noqa: E731
        self.assertEqual(archive(9).status_code, 409)
        self.ok(archive(1))
        self.assertEqual(self.all_items(f"{self.url}/recurrences"), [])
        for r in (
            archive(2),
            self.patch(i, 2, title="x"),
            self.preview(i, "2031-01-06", "2031-03-01"),
            self.create(i, "2031-01-06", "2031-03-01", rev=2),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.sql("SELECT * FROM tasks"), before)
        self.assertIn(("recurrence.archived", i), self.sql("SELECT action,entity_id FROM audit_events"))
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]
        self.assertEqual((len(exported["recurrences"]), len(exported["tasks"])), (1, 2))

    def test_rules_of_another_project_are_out_of_reach(self):
        i = self.rule()
        other = f"/api/v1/projects/{self.project('Other')}"
        for r in (
            self.c.patch(f"{other}/recurrences/{i}", json={"revision": 1, "title": "x"}),
            self.c.delete(f"{other}/recurrences/{i}", params={"revision": 1}),
            self.preview(i, "2031-01-06", "2031-03-01", url=other),
            self.create(i, "2031-01-06", "2031-03-01", url=other),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual((self.get(i)["title"], self.db_count("tasks")), ("Devlog", 0))


class OccurrenceDayTests(RecurrenceCase):
    def days(self, interval, anchor, start, end):
        day = datetime.date.fromisoformat
        return svc.occurrence_days({"interval_days": interval, "anchor_date": anchor}, day(start), day(end))

    def test_days_match_counting_one_by_one(self):
        """Checked against the plain definition, around the anchor, month ends and a leap day."""
        day, one = datetime.date.fromisoformat, datetime.timedelta(days=1)
        for anchor in ("2032-02-20", "2032-02-29", "2032-03-05"):
            for interval in (1, 2, 7, 14, 30):
                for start, end in (
                    ("2032-02-01", "2032-03-31"),
                    ("2032-02-29", "2032-02-29"),
                    ("2032-03-06", "2032-03-20"),
                    ("2032-01-01", "2032-01-31"),
                ):
                    want, at = [], day(start)
                    while at <= day(end):
                        if at >= day(anchor) and (at - day(anchor)).days % interval == 0:
                            want.append(at.isoformat())
                        at += one
                    with self.subTest(anchor=anchor, interval=interval, start=start):
                        self.assertEqual(self.days(interval, anchor, start, end), want)

    def test_weeks_stay_on_their_weekday_across_clock_changes_and_the_year(self):
        for start, end in (("2031-03-17", "2031-04-14"), ("2031-10-13", "2031-11-10"), ("2031-12-15", "2032-01-12")):
            got = self.days(7, "2031-01-06", start, end)
            self.assertEqual(len(got), 5)
            self.assertEqual({datetime.date.fromisoformat(d).weekday() for d in got}, {0}, "Mondays")


class CreateTasksTests(RecurrenceCase):
    def test_creates_one_task_for_each_day(self):
        i = self.rule(workstream="Marketing", acceptance_criteria="Posted")
        self.assertEqual(
            self.ok(self.preview(i, "2031-01-01", "2031-02-03")),
            {
                "revision": 1,
                "items": [{"date": d, "task_id": None} for d in ("2031-01-06", "2031-01-20", "2031-02-03")],
                "off_schedule": 0,
            },
        )
        self.assertEqual(self.tasks(), [], "the preview changes nothing")
        created = self.ok(self.create(i, "2031-01-01", "2031-02-03"))["created"]
        self.assertEqual(created, ["2031-01-06", "2031-01-20", "2031-02-03"])
        for t, day in zip(self.tasks(), created, strict=True):
            self.assertEqual((t["title"], t["workstream"], t["acceptance_criteria"]), ("Devlog", "Marketing", "Posted"))
            self.assertEqual((t["due_date"], t["occurrence_key"], t["recurrence_id"]), (day, day, i))
            self.assertEqual((t["status"], t["priority"], t["planning_month"]), ("not_started", "P1", None))
        audit = self.sql("SELECT entity_id,detail_json FROM audit_events WHERE action='recurrence.tasks_created'")
        self.assertEqual([(e, json.loads(d)) for e, d in audit], [(i, {"days": created})])
        feed = self.ok(self.c.get(f"{self.url}/calendar", params={"start": "2031-01-01", "end": "2031-02-01"}))
        self.assertEqual([x["starts"] for x in feed["items"]], ["2031-01-06", "2031-01-20"])

    def test_asking_again_never_repeats_an_occurrence(self):
        i = self.rule()
        self.ok(self.create(i, "2031-01-06", "2031-02-03"))
        before = self.sql("SELECT * FROM tasks")
        self.assertEqual(self.ok(self.create(i, "2031-01-06", "2031-02-03"))["created"], [])
        self.assertEqual(self.sql("SELECT * FROM tasks"), before)
        self.assertEqual(self.ok(self.create(i, "2031-01-20", "2031-02-17"))["created"], ["2031-02-17"])
        audits = self.sql("SELECT count(*) FROM audit_events WHERE action='recurrence.tasks_created'")
        self.assertEqual(audits, [(2,)], "creating nothing is not logged")

    def test_an_occurrence_that_was_moved_finished_canceled_or_archived_stays_used(self):
        i = self.rule(interval_days=7)
        self.ok(self.create(i, "2031-01-06", "2031-01-27"))
        ids = [t["id"] for t in self.tasks()]
        self.ok(self.patch_task(self.p, ids[0], revision=1, due_date="2031-01-09", title="Moved"))
        self.ok(self.patch_task(self.p, ids[1], revision=1, status="done", completion_note="Posted"))
        self.ok(self.patch_task(self.p, ids[2], revision=1, status="canceled"))
        self.sql("UPDATE tasks SET archived_at='2031-01-01 00:00:00' WHERE id=?", ids[3])
        self.assertEqual(self.ok(self.create(i, "2031-01-06", "2031-02-03"))["created"], ["2031-02-03"])
        self.assertEqual(self.get_task(self.p, ids[0])["due_date"], "2031-01-09")
        self.assertEqual(self.get_task(self.p, ids[0])["occurrence_key"], "2031-01-06")
        self.assertEqual(self.db_count("tasks"), 5)

    def test_simultaneous_requests_create_each_task_once(self):
        i = self.rule(interval_days=1)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            answers = list(pool.map(lambda _: self.create(i, "2031-01-06", "2031-02-04"), range(4)))
        self.assertEqual(sorted(len(self.ok(r)["created"]) for r in answers), [0, 0, 0, 30])
        self.assertEqual(self.db_count("tasks"), 30)

    def test_a_new_schedule_leaves_existing_tasks_and_says_they_are_there(self):
        i = self.rule()
        self.ok(self.create(i, "2031-01-06", "2031-02-03"))
        before = self.sql("SELECT * FROM tasks")
        self.ok(self.patch(i, 1, title="Devlog video", anchor_date="2031-01-07"))
        self.assertEqual(self.sql("SELECT * FROM tasks"), before)
        got = self.ok(self.preview(i, "2031-01-06", "2031-01-31"))
        self.assertEqual([x["date"] for x in got["items"]], ["2031-01-07", "2031-01-21"])
        self.assertEqual((got["off_schedule"], got["revision"]), (2, 2))
        self.assertEqual(self.create(i, "2031-01-06", "2031-01-31", rev=1).status_code, 409, "the old schedule")
        self.assertEqual(self.sql("SELECT * FROM tasks"), before)
        self.ok(self.create(i, "2031-01-06", "2031-01-31", rev=2))
        self.assertEqual([t["title"] for t in self.tasks()], ["Devlog"] * 3 + ["Devlog video"] * 2)

    def test_a_rule_without_a_schedule_creates_nothing(self):
        i = self.rule(cadence="every 2-4 weeks", interval_days=None, anchor_date=None)
        self.refused(self.preview(i, "2031-01-06", "2031-02-06"), "interval_days")
        self.refused(self.create(i, "2031-01-06", "2031-02-06"), "interval_days")
        self.assertEqual(self.tasks(), [])

    def test_imported_cadences_get_no_schedule_until_the_user_sets_one(self):
        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.ok(self.c.post("/api/v1/imports/preview", json={"archive": archive}))["digest"]
        done = self.ok(self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": digest}), 201)
        self.url = f"/api/v1/projects/{done['id']}"
        rules = self.all_items(f"{self.url}/recurrences")
        self.assertEqual({(r["interval_days"], r["anchor_date"]) for r in rules}, {(None, None)})
        flexible = next(r for r in rules if r["cadence"] == "every 2-4 weeks")
        self.ok(self.patch(flexible["id"], 1, interval_days=21, anchor_date="2031-01-06"))
        self.assertEqual(self.get(flexible["id"])["cadence"], "every 2-4 weeks")
        self.assertEqual(
            self.ok(self.create(flexible["id"], "2031-01-06", "2031-01-31", rev=2))["created"],
            ["2031-01-06", "2031-01-27"],
        )

    def test_bad_periods_are_refused_whole(self):
        i = self.rule(interval_days=1)
        for start, end, field in [
            ("2031-02-01", "2031-01-31", "end"),
            ("2031-01-06", "2031-04-16", "end"),  # 101 days
            ("2031-01-06", "2031-02-30", "end"),
            ("2031-01", "2031-02-01", "start"),
            ("1899-12-31", "2031-02-01", "start"),
            (1925000000, "2031-02-01", "start"),
            (None, "2031-02-01", "start"),
        ]:
            with self.subTest(start=start, end=end):
                self.refused(self.create(i, start, end), field)
        self.refused(self.preview(i, "2031-01-06", "2031-04-16"), "end")
        self.refused(self.preview(i, "0001-01-01", "2031-01-06"), "start")
        self.refused(self.preview(i, "2199-12-01", "9999-12-31"), "end")
        self.assertEqual(self.db_count("tasks"), 0)
        self.assertEqual(len(self.ok(self.create(i, "2031-01-06", "2031-04-15"))["created"]), 100)
        self.assertEqual(self.ok(self.create(i, "2030-01-01", "2030-12-31"))["created"], [], "before the first day")

    def test_a_failure_part_way_creates_nothing(self):
        i = self.rule(interval_days=7)
        self.sql(
            "CREATE TRIGGER stop BEFORE INSERT ON tasks WHEN NEW.occurrence_key='2031-01-20'"
            " BEGIN SELECT RAISE(ABORT,'synthetic failure'); END"
        )
        self.assertGreaterEqual(self.create(i, "2031-01-06", "2031-01-27").status_code, 400)
        self.assertEqual((self.db_count("tasks"), self.db_count("audit_events")), (0, 0))
        self.sql("DROP TRIGGER stop")
        self.assertEqual(len(self.ok(self.create(i, "2031-01-06", "2031-01-27"))["created"]), 4)
