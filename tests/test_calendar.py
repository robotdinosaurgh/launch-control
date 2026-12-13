"""LC-08a (D-039): due dates, target days, events with time zones and clock changes, and the calendar feed."""

import zoneinfo

from support import AppTestCase
from launch_control import repository
from launch_control.services import events as event_svc

BERLIN = "Europe/Berlin"  # clocks forward 2031-03-30 02:00 to 03:00, back 2031-10-26 03:00 to 02:00


class CalendarCase(AppTestCase):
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

    def add(self, what, **body):
        return self.ok(self.c.post(f"{self.url}/{what}", json=body), 201)["id"]

    def event(self, i):
        return self.ok(self.c.get(f"{self.url}/events/{i}"))

    def feed(self, start, end, url=None, **params):
        path = (url or self.url) + "/calendar"
        items, cursor = [], None
        while True:
            extra = {"cursor": cursor} if cursor else {}
            page = self.ok(self.c.get(path, params={"start": start, "end": end, **params, **extra}))
            items += page["items"]
            cursor = page["next_cursor"]
            if not cursor:
                self.assertEqual(len(items), page["total"])
                return items

    def titles(self, *args, **params):
        return [x["title"] for x in self.feed(*args, **params)]

    def sql(self, statement, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(statement, args)]


class DateFieldTests(CalendarCase):
    def test_due_date_is_separate_from_the_planning_month(self):
        t = self.add("tasks", title="T", due_date="2032-02-29", planning_month="2032-01")
        got = self.ok(self.c.get(f"{self.url}/tasks/{t}"))
        self.assertEqual((got["due_date"], got["planning_month"]), ("2032-02-29", "2032-01"))
        self.ok(self.c.patch(f"{self.url}/tasks/{t}", json={"revision": 1, "due_date": None}))
        got = self.ok(self.c.get(f"{self.url}/tasks/{t}"))
        self.assertEqual((got["due_date"], got["planning_month"]), (None, "2032-01"))

    def test_impossible_dates_are_refused(self):
        for bad in ("2031-02-29", "2031-13-01", "2031-1-1", "2031-02", "1899-12-31", "2200-01-01", 20310101):
            with self.subTest(bad=bad):
                self.refused(self.c.post(f"{self.url}/tasks", json={"title": "T", "due_date": bad}), "due_date")

    def test_milestone_day_and_month_never_disagree(self):
        g = self.add("milestones", title="G", target_date="2031-05-20")
        patch = lambda rev, **b: self.c.patch(f"{self.url}/milestones/{g}", json={"revision": rev, **b})  # noqa: E731
        get = lambda: self.ok(self.c.get(f"{self.url}/milestones"))["items"][0]  # noqa: E731
        target = lambda: (get()["target_month"], get()["target_date"])  # noqa: E731
        self.assertEqual(target(), ("2031-05", "2031-05-20"), "the month follows from the day")
        self.refused(patch(1, target_month="2031-06"), "target_month")
        self.refused(patch(1, target_month=None), "target_month")
        self.refused(patch(1, target_month="2031-06", target_date="2031-07-01"), "target_month")
        self.ok(patch(1, target_date="2031-07-01"))
        self.assertEqual(target(), ("2031-07", "2031-07-01"))
        self.ok(patch(2, target_date=None))
        self.assertEqual(target(), ("2031-07", None), "clearing the day keeps the month")
        self.ok(patch(3, title="Renamed"))
        self.assertEqual(target(), ("2031-07", None))
        self.ok(patch(4, target_month="2031-08"))
        self.assertEqual(target(), ("2031-08", None))

    def test_milestones_are_ordered_by_day_within_the_month(self):
        for title, body in [
            ("later", {"target_month": "2031-06"}),
            ("month", {"target_month": "2031-05"}),
            ("none", {}),
            ("day", {"target_date": "2031-05-31"}),
            ("early", {"target_date": "2031-05-02"}),
        ]:
            self.add("milestones", title=title, **body)
        got = [g["title"] for g in self.all_items(f"{self.url}/milestones", limit=2)]
        self.assertEqual(got, ["early", "day", "month", "later", "none"])


class EventTests(CalendarCase):
    def timed(self, start, end=None, zone=BERLIN, **more):
        body = {"title": "E", "start_local": start, "end_local": end, "timezone": zone, **more}
        return self.c.post(f"{self.url}/events", json=body)

    def test_whole_days(self):
        i = self.add(
            "events", title="Expo", kind="Show", notes="Hall 3", start_date="2031-08-20", end_date="2031-08-24"
        )
        e = self.event(i)
        self.assertEqual(
            (e["start_date"], e["end_date"], e["kind"], e["notes"]), ("2031-08-20", "2031-08-24", "Show", "Hall 3")
        )
        self.assertEqual((e["start_utc"], e["timezone"], e["start_local"]), (None, None, None))

    def test_times_keep_the_clock_time_across_a_clock_change(self):
        """The same 09:00 in Berlin is 08:00 UTC in winter and 07:00 UTC in summer."""
        for day, utc in (
            ("2031-03-29", "08:00"),
            ("2031-03-30", "07:00"),
            ("2031-10-25", "07:00"),
            ("2031-10-26", "08:00"),
        ):
            with self.subTest(day=day):
                e = self.event(self.ok(self.timed(f"{day}T09:00", f"{day}T10:30"), 201)["id"])
                self.assertEqual(e["start_utc"], f"{day}T{utc}:00Z")
                self.assertEqual((e["start_local"], e["end_local"]), (f"{day}T09:00", f"{day}T10:30"))

    def test_a_time_the_clocks_skip_is_refused(self):
        self.assertIn("does not exist", self.refused(self.timed("2031-03-30T02:30"), "start_local"))
        self.refused(self.timed("2031-03-30T01:30", "2031-03-30T02:00"), "end_local")
        self.ok(self.timed("2031-03-30T03:00"), 201)

    def test_a_time_that_happens_twice_must_say_which(self):
        self.assertIn("happens twice", self.refused(self.timed("2031-10-26T02:30"), "start_fold"))
        first = self.event(self.ok(self.timed("2031-10-26T02:30", start_fold=0), 201)["id"])
        second = self.event(self.ok(self.timed("2031-10-26T02:30", start_fold=1), 201)["id"])
        self.assertEqual((first["start_utc"], first["start_fold"]), ("2031-10-26T00:30:00Z", 0))
        self.assertEqual((second["start_utc"], second["start_fold"]), ("2031-10-26T01:30:00Z", 1))
        self.assertEqual(first["start_local"], second["start_local"])
        self.refused(self.timed("2031-10-26T01:00", "2031-10-26T02:30"), "end_fold")
        # From the first 02:30 to the second is one real hour; the reverse ends before it starts.
        self.ok(self.timed("2031-10-26T02:30", "2031-10-26T02:30", start_fold=0, end_fold=1), 201)
        self.refused(self.timed("2031-10-26T02:30", "2031-10-26T02:30", start_fold=1, end_fold=0), "end_local")

    def test_invalid_events_are_refused(self):
        for body, field in [
            ({}, "start_date"),
            ({"end_date": "2031-01-01"}, "start_date"),
            ({"start_date": "2031-01-02", "end_date": "2031-01-01"}, "end_date"),
            ({"start_date": "2031-01-01", "timezone": BERLIN}, "start_date"),
            ({"start_local": "2031-01-01T09:00"}, "timezone"),
            ({"timezone": BERLIN, "end_local": "2031-01-01T09:00"}, "start_local"),
            ({"start_local": "2031-01-01T25:00", "timezone": BERLIN}, "start_local"),
            ({"start_local": "2031-01-01T09:00", "end_local": "2031-01-01T09:00", "timezone": BERLIN}, "end_local"),
            *(
                ({"start_local": "2031-01-01T09:00", "timezone": z}, "timezone")
                for z in ("Mars/Base", "Europe", "../x", "C:\\x", "europe/berlin")
            ),
        ]:
            with self.subTest(body=body):
                self.refused(self.c.post(f"{self.url}/events", json={"title": "E", **body}), field)
        self.assertEqual(self.sql("SELECT count(*) FROM events"), [(0,)])

    def test_edit_replaces_when_as_a_whole_and_leaves_the_rest(self):
        i = self.ok(self.timed("2031-01-01T09:00", "2031-01-01T10:00", notes="Keep"), 201)["id"]
        patch = lambda rev, **b: self.c.patch(f"{self.url}/events/{i}", json={"revision": rev, **b})  # noqa: E731
        self.ok(patch(1, title="Renamed"))
        self.assertEqual((self.event(i)["start_local"], self.event(i)["notes"]), ("2031-01-01T09:00", "Keep"))
        self.refused(patch(2, end_local="2031-01-01T11:00"), "start_local")
        self.ok(patch(2, start_date="2031-01-05"))
        e = self.event(i)
        self.assertEqual(
            (e["start_date"], e["start_utc"], e["end_utc"], e["timezone"]), ("2031-01-05", None, None, None)
        )
        self.assertEqual(patch(2, title="Stale").status_code, 409)

    def test_archiving_hides_the_event_and_keeps_the_row(self):
        i = self.add("events", title="E", start_date="2031-01-01")
        self.assertEqual(self.c.delete(f"{self.url}/events/{i}", params={"revision": 9}).status_code, 409)
        self.ok(self.c.delete(f"{self.url}/events/{i}", params={"revision": 1}))
        self.assertEqual(self.titles("2031-01-01", "2031-02-01"), [])
        self.assertEqual(self.ok(self.c.get(f"{self.url}/events"))["items"], [])
        for r in (
            self.c.get(f"{self.url}/events/{i}"),
            self.c.patch(f"{self.url}/events/{i}", json={"revision": 2, "title": "x"}),
            self.c.delete(f"{self.url}/events/{i}", params={"revision": 2}),
        ):
            self.assertEqual(r.status_code, 404)
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["events"]
        self.assertEqual([e["title"] for e in exported], ["E"])
        self.assertEqual(self.sql("SELECT action,entity_id FROM audit_events"), [("event.archived", i)])

    def test_events_of_another_project_are_out_of_reach(self):
        i = self.add("events", title="E", start_date="2031-01-01")
        other = f"/api/v1/projects/{self.project('Other')}"
        for r in (
            self.c.get(f"{other}/events/{i}"),
            self.c.patch(f"{other}/events/{i}", json={"revision": 1, "title": "x"}),
            self.c.delete(f"{other}/events/{i}", params={"revision": 1}),
        ):
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.feed("2031-01-01", "2031-02-01", url=other), [])
        self.assertEqual(self.event(i)["title"], "E")

    def test_every_zone_the_server_accepts_can_be_shown(self):
        self.assertGreater(len(event_svc.zones()), 400, "tzdata is installed")
        for name in event_svc.zones():
            zoneinfo.ZoneInfo(name)

    def test_an_unknown_stored_zone_keeps_the_utc_times(self):
        i = self.ok(self.timed("2031-01-01T09:00"), 201)["id"]
        self.sql("UPDATE events SET timezone='Mars/Base'")
        self.assertEqual((self.event(i)["start_utc"], self.event(i)["start_local"]), ("2031-01-01T08:00:00Z", None))
        self.assertEqual(self.ok(self.c.get(f"{self.url}/events"))["total"], 1)


class FeedTests(CalendarCase):
    def test_days_and_months_are_never_mixed(self):
        self.add("tasks", title="day", due_date="2031-05-31", planning_month="2031-04")
        self.add("tasks", title="month", planning_month="2031-05")
        self.add("tasks", title="undated")
        self.add("milestones", title="gate day", target_date="2031-05-01")
        self.add("milestones", title="gate month", target_month="2031-05")
        self.assertEqual(self.titles("2031-05-01", "2031-06-01"), ["gate day", "day"])
        months = self.feed("2031-05-01", "2031-06-01", precision="month")
        self.assertEqual([(x["title"], x["starts"]) for x in months], [("gate month", "2031-05"), ("month", "2031-05")])
        self.assertEqual(self.titles("2031-04-01", "2031-05-01", precision="month"), [], "the due date wins")

    def test_the_end_is_not_included_and_long_events_overlap(self):
        for d in ("2031-04-30", "2031-05-01", "2031-05-31", "2031-06-01"):
            self.add("tasks", title=d, due_date=d)
        self.add("events", title="spans", start_date="2031-04-01", end_date="2031-07-01")
        self.add("events", title="before", start_date="2031-04-01", end_date="2031-04-30")
        self.assertEqual(self.titles("2031-05-01", "2031-06-01"), ["spans", "2031-05-01", "2031-05-31"])

    def test_timed_events_near_the_edge_are_included_for_the_client_to_place(self):
        """23:30 UTC on 30 April is already 1 May in Berlin."""
        body = {"title": "late", "start_local": "2031-05-01T01:30", "timezone": BERLIN}
        self.ok(self.c.post(f"{self.url}/events", json=body), 201)
        self.assertEqual(self.feed("2031-05-01", "2031-06-01")[0]["starts"], "2031-04-30T23:30:00Z")
        self.assertEqual(self.titles("2031-05-03", "2031-06-01"), [])

    def test_a_passed_milestone_shows_its_target_and_the_day_it_passed(self):
        g = self.add("milestones", title="G", target_date="2031-05-10")
        self.sql("UPDATE milestones SET status='passed',actual_date='2031-05-12' WHERE id=?", g)
        got = [(x["type"], x["starts"], x["status"]) for x in self.feed("2031-05-01", "2031-06-01")]
        self.assertEqual(got, [("milestone", "2031-05-10", "passed"), ("milestone_passed", "2031-05-12", "passed")])

    def test_pages_cover_everything_once(self):
        for n in range(7):
            self.add("tasks", title=f"t{n}", due_date="2031-05-05")
            self.add("events", title=f"e{n}", start_date="2031-05-05")
        got = self.titles("2031-05-01", "2031-06-01", limit=3)
        self.assertEqual((len(got), len(set(got))), (14, 14))

    def test_bad_ranges_and_projects(self):
        get = lambda **q: self.c.get(f"{self.url}/calendar", params=q)  # noqa: E731
        self.refused(get(start="2031-05-01", end="2031-05-01"), "end")
        self.refused(get(start="2031-05-01", end="2033-05-01"), "end")
        self.refused(get(start="2031-05-01"), "query.end")
        for start, end in (("0001-01-01", "0001-01-05"), ("9999-12-01", "9999-12-31")):
            self.refused(get(start=start, end=end), "start")
        r = self.c.get("/api/v1/projects/none/calendar", params={"start": "2031-05-01", "end": "2031-06-01"})
        self.assertEqual(r.status_code, 404)

    def test_moving_a_due_date_changes_that_task_only(self):
        """Spec §3: changes never cascade to dependent tasks."""
        a = self.add("tasks", title="a", due_date="2031-05-05")
        self.add("tasks", title="b", due_date="2031-05-06", dependencies=[a])
        before = self.sql("SELECT * FROM tasks WHERE title='b'")
        self.ok(self.c.patch(f"{self.url}/tasks/{a}", json={"revision": 1, "due_date": "2031-06-20"}))
        self.assertEqual(self.sql("SELECT * FROM tasks WHERE title='b'"), before)
