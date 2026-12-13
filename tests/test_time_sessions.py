"""LC-16a (D-064): time worked. The timer that survives, sessions by hand, overlaps, totals, the weekly review, isolation."""

import datetime
import json
import threading
from unittest import mock

from support import AppTestCase
from launch_control import repository
from launch_control.services import time_sessions

NOW = "2027-03-10T15:00:00Z"
TODAY = "2027-03-10"  # a Wednesday; in Berlin it is 16:00
ZONE = "Europe/Berlin"


class TimeCase(AppTestCase):
    data_subdir = "data folder ü"

    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"
        self.at(NOW)

    def at(self, stamp):
        """Set the clock that the sessions are checked against."""
        patcher = mock.patch.object(time_sessions, "now", return_value=stamp)
        patcher.start()
        self.addCleanup(patcher.stop)

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual({f["field"].split(".")[0] for f in r.json()["field_errors"]}, {field})
        return r.json()["message"]

    def post(self, url=None, **body):
        return self.c.post(f"{url or self.url}/time-sessions", params={"today": TODAY}, json=body)

    def times(self, start, end, day=TODAY, **body):
        return {"start_local": f"{day}T{start}", "end_local": f"{day}T{end}", "timezone": ZONE, **body}

    def add(self, start, end, **body):
        return self.ok(self.post(**self.times(start, end, **body)), 201)["id"]

    def add_day(self, minutes, day=TODAY, **body):
        return self.ok(self.post(day=day, duration_minutes=minutes, **body), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/time-sessions/{i}"))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/time-sessions/{i}", params={"today": TODAY}, json=body)

    def archive(self, i, revision=None):
        revision = revision or self.get(i)["revision"]
        return self.c.delete(f"{self.url}/time-sessions/{i}", params={"revision": revision})

    def begin(self, **body):
        return self.c.post(f"{self.url}/timer", json=body)

    def running(self):
        return self.ok(self.c.get(f"{self.url}/timer"))["running"]

    def stop(self, i, revision=1):
        return self.c.post(f"{self.url}/time-sessions/{i}/stop", json={"revision": revision})

    def ids(self, **params):
        return [x["id"] for x in self.all_items(f"{self.url}/time-sessions", **params)]

    def summary(self, **params):
        return self.ok(self.c.get(f"{self.url}/time-summary", params=params))

    def sql(self, sql, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(sql, args).fetchall()]

    def audits(self):
        found = self.sql("SELECT action,detail_json FROM audit_events WHERE entity_type='time_session' ORDER BY rowid")
        return [(a, json.loads(d)) for a, d in found]


class TimerTests(TimeCase):
    def test_the_timer_is_stored_so_a_new_client_finds_it_running(self):
        task = self.task(self.p, title="Map")
        i = self.ok(self.begin(task_id=task, notes="  legend "), 201)["id"]
        self.at("2027-03-10T16:25:00Z")
        # Nothing of the timer is kept outside the database: the answer is the same for a page that was just opened.
        found = self.running()
        self.assertEqual((found["id"], found["started_at"], found["ended_at"]), (i, NOW, None))
        self.assertEqual((found["duration_minutes"], found["notes"], found["task"]["title"]), (None, "legend", "Map"))
        self.assertEqual(
            self.sql("SELECT started_at,ended_at,duration_minutes FROM time_sessions"), [(NOW, None, None)]
        )
        self.assertEqual(self.ids(), [], "it is no recorded session yet")
        self.assertEqual(self.summary()["minutes"], 0)

        done = self.ok(self.stop(i))
        self.assertEqual(done, {"ok": True, "revision": 2, "minutes": 85, "overlaps": 0})
        self.assertIsNone(self.running())
        self.assertEqual(self.get(i)["ended_at"], "2027-03-10T16:25:00Z")
        self.assertEqual(self.ids(), [i])

    def test_a_project_has_one_timer_also_when_started_twice_at_once(self):
        answers = []
        start = threading.Barrier(4)

        def go():
            start.wait()
            answers.append(self.begin().status_code)

        threads = [threading.Thread(target=go) for _ in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(answers), [201, 409, 409, 409])
        self.assertEqual(self.db_count("time_sessions"), 1)
        other = self.project("Other")
        self.ok(self.c.post(f"/api/v1/projects/{other}/timer", json={}), 201)

    def test_stopping_records_nothing_that_cannot_be_meant(self):
        i = self.ok(self.begin(), 201)["id"]
        for now, says in [
            (NOW, "less than a minute"),
            ("2027-03-10T14:59:00Z", "later than the clock"),
            ("2027-03-11T15:01:00Z", "more than 24 hours"),
        ]:
            self.at(now)
            r = self.stop(i)
            self.assertEqual(r.status_code, 409, now)
            self.assertIn(says, r.json()["message"])
            self.assertEqual(self.running()["revision"], 1, "it still runs, unchanged")
        self.at("2027-03-11T15:00:00Z")
        self.assertEqual(self.ok(self.stop(i))["minutes"], 24 * 60)
        self.assertEqual(self.stop(i, 2).status_code, 409, "already stopped")
        self.assertEqual(self.get(i)["revision"], 2)

    def test_a_forgotten_timer_is_stopped_at_the_time_the_work_ended(self):
        i = self.ok(self.begin(), 201)["id"]
        self.at("2027-03-13T08:00:00Z")
        self.refused(self.patch(i, start_local=f"{TODAY}T16:00", timezone=ZONE, duration_minutes=30), "end_local")
        self.ok(self.patch(i, **self.times("16:00", "18:30")))
        x = self.get(i)
        self.assertEqual((x["started_at"], x["ended_at"], x["duration_minutes"]), (NOW, "2027-03-10T17:30:00Z", 150))
        self.assertIsNone(self.running())

    def test_a_running_timer_can_be_changed_and_runs_on(self):
        i = self.ok(self.begin(), 201)["id"]
        task = self.task(self.p)
        self.ok(self.patch(i, task_id=task, notes="n", start_local=f"{TODAY}T15:30", timezone=ZONE))
        x = self.running()
        self.assertEqual((x["started_at"], x["task_id"], x["duration_minutes"]), ("2027-03-10T14:30:00Z", task, None))
        self.ok(self.patch(i, notes=None))
        self.assertEqual((self.running()["notes"], self.running()["started_at"]), (None, "2027-03-10T14:30:00Z"))

    def test_a_discarded_timer_makes_room_for_another(self):
        i = self.ok(self.begin(), 201)["id"]
        self.ok(self.archive(i))
        self.assertIsNone(self.running())
        self.assertEqual(self.stop(i, 2).status_code, 404)
        self.assertNotEqual(self.ok(self.begin(), 201)["id"], i)
        self.assertEqual(self.audits()[0][0], "time_session.archived")

    def test_stop_and_edit_need_the_current_revision(self):
        i = self.ok(self.begin(), 201)["id"]
        self.at("2027-03-10T15:10:00Z")
        self.ok(self.patch(i, notes="changed in another tab"))
        self.assertEqual(self.stop(i, 1).status_code, 409)
        self.assertEqual(self.patch(i, notes="x", revision=1).status_code, 409)
        self.assertEqual(self.archive(i, 1).status_code, 409)
        self.assertIsNotNone(self.running())
        self.ok(self.stop(i, 2))

    def test_the_real_clock_gives_whole_minutes(self):
        mock.patch.stopall()
        self.assertRegex(time_sessions.now(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:00Z$")


class SessionTests(TimeCase):
    def test_start_and_end_are_stored_in_utc_and_breaks_taken_off(self):
        x = self.get(self.add("09:00", "12:30"))
        self.assertEqual((x["started_at"], x["ended_at"]), ("2027-03-10T08:00:00Z", "2027-03-10T11:30:00Z"))
        self.assertEqual((x["duration_minutes"], x["task"], x["overlaps"]), (210, None, []))
        self.assertEqual(self.get(self.add("13:00", "15:00", duration_minutes=90))["duration_minutes"], 90)
        self.refused(self.post(**self.times("07:00", "08:00", duration_minutes=61)), "duration_minutes")

    def test_only_a_day_is_kept_as_a_day(self):
        x = self.get(self.add_day(120))
        self.assertEqual((x["started_at"], x["ended_at"], x["duration_minutes"]), (TODAY, None, 120))
        self.assertIsNone(self.running(), "a day without an end is not a timer")
        self.assertEqual(self.stop(x["id"]).status_code, 409)

    def test_past_midnight_needs_the_day_it_ended(self):
        day = "2027-03-09"
        self.assertIn("past midnight", self.refused(self.post(**self.times("23:00", "01:00", day=day)), "end_local"))
        body = {"start_local": f"{day}T23:00", "end_local": f"{TODAY}T01:00", "timezone": ZONE}
        self.assertEqual(self.get(self.ok(self.post(**body), 201)["id"])["duration_minutes"], 120)

    def test_clock_changes(self):
        """In Berlin, 02:30 happens twice on 2026-10-25 and not at all on 2026-03-29."""
        self.refused(self.post(**self.times("02:30", "04:00", day="2026-03-29")), "start_local")
        self.assertEqual(self.get(self.add("01:00", "04:00", day="2026-03-29"))["duration_minutes"], 120)
        twice = self.times("01:00", "02:30", day="2026-10-25")
        self.refused(self.post(**twice), "end_fold")
        for fold, minutes in ((0, 90), (1, 150)):
            i = self.ok(self.post(**twice, end_fold=fold, allow_overlap=True), 201)["id"]
            self.assertEqual(self.get(i)["duration_minutes"], minutes)

    def test_refused_input_stores_nothing(self):
        start = {"start_local": f"{TODAY}T09:00", "timezone": ZONE}
        for field, body in [
            ("day", {}),
            ("day", {"duration_minutes": 60}),
            ("day", {"day": "2027-03-11", "duration_minutes": 60}),
            ("day", {"day": "2027-02-30", "duration_minutes": 60}),
            ("day", {**self.times("09:00", "10:00"), "day": TODAY}),
            ("duration_minutes", {"day": TODAY}),
            ("duration_minutes", {"day": TODAY, "duration_minutes": 0}),
            ("duration_minutes", {"day": TODAY, "duration_minutes": 1441}),
            ("duration_minutes", {"day": TODAY, "duration_minutes": 1.5}),
            ("start_local", {"end_local": f"{TODAY}T09:00", "timezone": ZONE}),
            ("start_local", self.times("16:01", "17:00")),
            ("end_local", self.times("15:00", "16:01")),
            ("end_local", self.times("09:00", "09:00")),
            ("end_local", start),
            ("end_local", {**start, "duration_minutes": 60}),
            ("end_local", {"start_local": "2027-03-08T09:00", "end_local": "2027-03-09T09:01", "timezone": ZONE}),
            ("timezone", {**self.times("09:00", "10:00"), "timezone": None}),
            ("timezone", {**self.times("09:00", "10:00"), "timezone": "Mars/Base"}),
            ("allow_overlap", {**self.times("09:00", "10:00"), "allow_overlap": "yes"}),
            ("started_at", {"day": TODAY, "duration_minutes": 1, "started_at": NOW}),
        ]:
            with self.subTest(field=field, body=body):
                self.refused(self.post(**body), field)
        self.assertEqual(self.db_count("time_sessions"), 0)

    def test_an_edit_writes_only_what_it_names(self):
        i = self.add("09:00", "12:00", duration_minutes=150, notes="a")
        self.ok(self.patch(i, notes="b"))
        x = self.get(i)
        self.assertEqual((x["notes"], x["duration_minutes"], x["started_at"]), ("b", 150, "2027-03-10T08:00:00Z"))
        self.assertEqual(self.ok(self.patch(i, **self.times("09:00", "12:00", duration_minutes=150)))["revision"], 2)
        self.assertEqual(self.audits(), [], "a note and an unchanged time are no correction")
        self.ok(self.patch(i, **self.times("09:00", "11:00")))
        self.assertEqual(self.get(i)["duration_minutes"], 120)
        self.refused(self.patch(i, duration_minutes=60), "day")
        self.refused(self.patch(i, start_local=f"{TODAY}T09:00", timezone=ZONE), "end_local")
        self.ok(self.patch(i, day="2027-03-01", duration_minutes=60))
        self.assertEqual((self.get(i)["started_at"], self.get(i)["ended_at"]), ("2027-03-01", None))
        action, detail = self.audits()[0]
        self.assertEqual(action, "time_session.changed")
        self.assertEqual(detail["before"], {"ended_at": "2027-03-10T11:00:00Z", "duration_minutes": 150})
        self.assertNotIn("notes", json.dumps(self.audits()))

    def test_a_task_of_another_project_or_an_archived_one_is_refused(self):
        other = self.task(self.project("Other"))
        gone, mine = self.task(self.p), self.task(self.p, title="Map")
        self.sql("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id=?", gone)
        for task in (other, gone, "nope"):
            self.refused(self.post(day=TODAY, duration_minutes=5, task_id=task), "task_id")
            self.refused(self.begin(task_id=task), "task_id")
        i = self.add_day(5, task_id=mine)
        self.refused(self.patch(i, task_id=other), "task_id")
        # Archiving the task later takes nothing away, and the rest of the session can still be corrected.
        self.sql("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id=?", mine)
        self.ok(self.patch(i, task_id=mine, notes="still editable"))
        self.assertEqual(self.get(i)["task"]["title"], "Map")
        self.ok(self.patch(i, task_id=None))
        self.assertIsNone(self.get(i)["task"])


class OverlapTests(TimeCase):
    def test_a_warning_first_then_the_users_choice(self):
        a = self.add("09:00", "11:00")
        body = self.times("10:30", "12:00")
        says = self.refused(self.post(**body), "allow_overlap")
        self.assertIn("2027-03-10 09:00 to 2027-03-10 11:00", says)
        self.assertEqual(self.ids(), [a])
        b = self.ok(self.post(**body, allow_overlap=True), 201)["id"]
        self.assertEqual([x["id"] for x in self.get(a)["overlaps"]], [b])
        self.assertEqual([x["id"] for x in self.get(b)["overlaps"]], [a])
        s = self.summary()
        self.assertEqual((s["minutes"], s["overlapping"]), (210, 2))
        self.ok(self.archive(b))
        self.assertEqual(self.get(a)["overlaps"], [])
        self.assertEqual(self.summary()["overlapping"], 0)

    def test_touching_sessions_and_days_do_not_overlap(self):
        self.add("09:00", "10:00")
        self.add("10:00", "11:00")
        self.add("08:00", "09:00")
        self.add_day(600)
        self.assertEqual(self.summary()["overlapping"], 0)

    def test_one_inside_another_and_several(self):
        outer = self.add("09:00", "15:00")
        ids = [self.add(f"{h}:00", f"{h}:30", allow_overlap=True) for h in (10, 11, 12, 13)]
        self.assertEqual([x["id"] for x in self.get(outer)["overlaps"]], ids)
        self.assertEqual([x["id"] for x in self.get(ids[3])["overlaps"]], [outer])
        self.assertIn(", and 2 more", self.refused(self.post(**self.times("08:00", "14:00")), "allow_overlap"))

    def test_an_edit_warns_only_when_the_time_changes(self):
        self.add("09:00", "11:00")
        b = self.add("10:00", "12:00", allow_overlap=True)
        self.ok(self.patch(b, notes="n"))
        self.ok(self.patch(b, **self.times("10:00", "12:00")))
        self.refused(self.patch(b, **self.times("10:30", "12:00")), "allow_overlap")
        self.ok(self.patch(b, **self.times("10:30", "12:00"), allow_overlap=True))
        self.ok(self.patch(b, **self.times("11:00", "12:00")))

    def test_the_running_timer_counts_until_now(self):
        i = self.ok(self.begin(), 201)["id"]
        self.add("15:00", "16:00")  # until the minute the timer started
        self.at("2027-03-10T16:00:00Z")
        body = self.times("16:30", "16:45")
        self.assertIn("the running timer", self.refused(self.post(**body), "allow_overlap"))
        self.ok(self.post(**body, allow_overlap=True), 201)
        self.assertEqual(len(self.running()["overlaps"]), 1)
        self.refused(self.patch(i, start_local=f"{TODAY}T15:30", timezone=ZONE), "allow_overlap")
        self.assertEqual(self.ok(self.stop(i))["overlaps"], 1, "stopping is never held up")

    def test_other_projects_are_not_compared(self):
        self.add("09:00", "11:00")
        other = f"/api/v1/projects/{self.project('Other')}"
        self.ok(self.post(other, **self.times("09:00", "11:00")), 201)
        self.assertEqual(self.summary()["overlapping"], 0)


class ListAndTotalTests(TimeCase):
    def test_latest_first_in_pages_and_search(self):
        task = self.task(self.p, title="Ärger mit der Karte")
        a = self.add("09:00", "10:00", day="2027-03-01", task_id=task)
        b = self.add_day(30, day="2027-03-02", notes="Läuft")
        c = self.add("09:00", "10:00", day="2027-03-02")
        d = self.add("11:00", "12:00")
        self.assertEqual(self.ids(), [d, c, b, a])
        self.assertEqual(self.ids(limit=1), [d, c, b, a])
        self.assertEqual(self.ids(q="ärger"), [a])
        self.assertEqual(self.ids(q="LÄUFT"), [b])

    def test_a_period_is_in_the_days_of_the_users_time_zone(self):
        """00:30 in Berlin is still the day before in UTC."""
        early = self.add("00:30", "01:30", day="2027-03-08")
        late = self.ok(self.post(start_local="2027-03-07T23:30", end_local="2027-03-08T00:15", timezone=ZONE), 201)[
            "id"
        ]
        only = self.add_day(20, day="2027-03-08")
        week = {"start": "2027-03-08", "end": "2027-03-14", "timezone": ZONE}
        self.assertEqual(self.ids(**week), [only, early])
        self.assertEqual(self.summary(**week)["minutes"], 80)
        before = {"start": "2027-03-07", "end": "2027-03-07", "timezone": ZONE}
        self.assertEqual(self.ids(**before), [late], "it belongs to the day it started on")
        self.assertEqual(self.summary(**before)["minutes"], 45)
        self.assertEqual(self.ids(**{**week, "timezone": "UTC"}), [only])

    def test_bad_periods(self):
        for path in ("time-sessions", "time-summary", "time-by-task"):
            for field, query in [
                ("end", {"start": TODAY, "timezone": ZONE}),
                ("start", {"end": TODAY, "timezone": ZONE}),
                ("end", {"start": TODAY, "end": "2027-03-09", "timezone": ZONE}),
                ("start", {"start": "0001-01-01", "end": TODAY, "timezone": ZONE}),
                ("start", {"start": TODAY, "end": "9999-12-31", "timezone": ZONE}),
                ("timezone", {"start": TODAY, "end": TODAY}),
                ("timezone", {"start": TODAY, "end": TODAY, "timezone": "../etc"}),
            ]:
                with self.subTest(path=path, query=query):
                    self.refused(self.c.get(f"{self.url}/{path}", params=query), field)

    def test_totals_for_each_task_beside_its_estimate(self):
        small = self.task(self.p, title="Small", estimate_minutes=60)
        big = self.task(self.p, title="Big")
        self.task(self.p, title="Not worked on")
        self.add_day(50, task_id=small)
        self.add_day(40, day="2027-02-01", task_id=small)
        self.add_day(90, task_id=big)
        self.add_day(15)
        self.ok(self.begin(task_id=small), 201)  # not counted while it runs
        url = f"{self.url}/time-by-task"
        read = lambda **q: [  # noqa: E731
            (x["title"], x["minutes"], x["total_minutes"], x["estimate_minutes"]) for x in self.all_items(url, **q)
        ]
        self.assertEqual(read(limit=1), [("Small", 90, 90, 60), ("Big", 90, 90, None)])
        march = {"start": "2027-03-01", "end": "2027-03-31", "timezone": ZONE}
        self.assertEqual(read(**march), [("Big", 90, 90, None), ("Small", 50, 90, 60)])
        expected = {"minutes": 155, "sessions": 3, "minutes_without_task": 15, "overlapping": 0}
        self.assertEqual(self.summary(**march), expected)


class WeeklyReviewTests(TimeCase):
    def review(self, **body):
        body = {"week_start": "2027-03-08", **body}
        return self.ok(self.c.post(f"{self.url}/reviews", params={"today": TODAY}, json=body), 201)["id"]

    def figures(self, i):
        return self.ok(self.c.get(f"{self.url}/reviews/{i}", params={"today": TODAY}))

    def test_the_week_shows_the_recorded_time_and_never_fills_in_the_hours(self):
        self.add_day(30, day="2027-03-07")
        self.add_day(60, day="2027-03-08")
        i = self.review()
        x = self.figures(i)
        self.assertEqual((x["figures"]["minutes_recorded"], x["minutes_worked"]), (60, None))
        self.ok(self.c.post(f"{self.url}/reviews/{i}/finish", params={"today": TODAY}, json={"revision": 1}))
        self.add_day(45)
        self.assertEqual(self.figures(i)["figures"]["minutes_recorded"], 60, "finished figures never change")

    def test_the_week_starts_and_ends_on_this_computers_clock(self):
        """As the other figures of a review (D-051)."""
        stamp = lambda local: (  # noqa: E731
            datetime.datetime.fromisoformat(local).astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        )
        for n, (local, minutes) in enumerate(
            [("2027-03-07T23:59", 1), ("2027-03-08T00:00", 10), ("2027-03-14T23:59", 100), ("2027-03-15T00:00", 1000)]
        ):
            self.sql(
                "INSERT INTO time_sessions (id,project_id,started_at,ended_at,duration_minutes) VALUES (?,?,?,?,?)",
                f"s{n}",
                self.p,
                stamp(local),
                stamp(local),
                minutes,
            )
        self.assertEqual(self.figures(self.review())["figures"]["minutes_recorded"], 110)

    def test_a_review_finished_before_there_was_a_time_page_still_opens(self):
        i = self.review()
        self.ok(self.c.post(f"{self.url}/reviews/{i}/finish", params={"today": TODAY}, json={"revision": 1}))
        kept = json.loads(self.sql("SELECT snapshot_json FROM weekly_reviews WHERE id=?", i)[0][0])
        del kept["figures"]["minutes_recorded"]
        self.sql("UPDATE weekly_reviews SET snapshot_json=? WHERE id=?", json.dumps(kept), i)
        self.assertIsNone(self.figures(i)["figures"]["minutes_recorded"], "not known, which is not zero")


class IsolationAndSafetyTests(TimeCase):
    def test_another_project_cannot_reach_a_session(self):
        mine = self.add("09:00", "10:00")
        timer = self.ok(self.begin(), 201)["id"]
        other = f"/api/v1/projects/{self.project('Other')}"
        for i in (mine, timer):
            url = f"{other}/time-sessions/{i}"
            self.assertEqual(self.c.get(url).status_code, 404)
            self.assertEqual(self.c.patch(url, json={"notes": "x", "revision": 1}).status_code, 404)
            self.assertEqual(self.c.delete(url, params={"revision": 1}).status_code, 404)
            self.assertEqual(self.c.post(f"{url}/stop", json={"revision": 1}).status_code, 404)
        self.assertIsNone(self.ok(self.c.get(f"{other}/timer"))["running"])
        self.assertEqual(self.ok(self.c.get(f"{other}/time-sessions"))["total"], 0)
        self.assertEqual(self.ok(self.c.get(f"{other}/time-summary"))["sessions"], 0)
        self.assertEqual(self.ok(self.c.get(f"{other}/time-by-task"))["total"], 0)

    def test_an_archived_project_takes_no_time(self):
        i = self.add("09:00", "10:00")
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        for r in (self.begin(), self.post(day=TODAY, duration_minutes=1), self.stop(i)):
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.db_count("time_sessions"), 1)

    def test_an_archived_session_is_kept_but_not_counted(self):
        i = self.add("09:00", "10:00")
        self.ok(self.archive(i))
        self.assertEqual((self.ids(), self.summary()["sessions"]), ([], 0))
        self.assertEqual(self.c.get(f"{self.url}/time-sessions/{i}").status_code, 404)
        self.assertEqual(self.db_count("time_sessions"), 1)

    def test_export_and_backup_have_the_sessions_and_the_running_timer(self):
        self.add("09:00", "10:00", notes="in the export")
        timer = self.ok(self.begin(), 201)["id"]
        self.assertIn("in the export", self.c.get(f"/api/v1/exports/{self.p}").text)
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.archive(timer))
        staged = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))["restore_id"]
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": staged, "confirm": "RESTORE"}))
        self.assertEqual(self.running()["id"], timer)
        self.assertEqual(self.summary()["minutes"], 60)

    def test_the_time_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["time"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["time"])
