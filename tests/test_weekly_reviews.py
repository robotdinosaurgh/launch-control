"""LC-11c (D-051): weekly reviews. The fixed figures, drafts, one review a week, corrections, archive, isolation."""

import datetime
import json
import threading

from support import AppTestCase
from launch_control import repository

MONDAY = "2027-03-08"
TODAY = "2027-03-14"  # the Sunday of that week


class ReviewCase(AppTestCase):
    data_subdir = "data folder ü"

    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual({f["field"].split(".")[0] for f in r.json()["field_errors"]}, {field})

    def post(self, week_start=MONDAY, **body):
        return self.c.post(f"{self.url}/reviews", params={"today": TODAY}, json={"week_start": week_start, **body})

    def add(self, week_start=MONDAY, **body):
        return self.ok(self.post(week_start, **body), 201)["id"]

    def get(self, i, today=TODAY):
        return self.ok(self.c.get(f"{self.url}/reviews/{i}", params={"today": today}))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/reviews/{i}", json=body)

    def finish(self, i, revision=None):
        body = {"revision": revision or self.get(i)["revision"]}
        return self.c.post(f"{self.url}/reviews/{i}/finish", params={"today": TODAY}, json=body)

    def weeks(self, **params):
        return [r["week_start"] for r in self.all_items(f"{self.url}/reviews", **params)]

    def sql(self, sql, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(sql, args).fetchall()]

    def audits(self):
        found = self.sql("SELECT action,detail_json FROM audit_events WHERE entity_type='weekly_review' ORDER BY rowid")
        return [(a, json.loads(d)) for a, d in found]

    def happened(self, entity, local):
        """Move the audit events of a record to a time on this computer's clock."""
        at = datetime.datetime.fromisoformat(local).astimezone(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        self.sql("UPDATE audit_events SET created_at=? WHERE entity_id=?", at, entity)

    def done(self, title, local):
        i = self.task(
            self.p, title=title, status="done", completion_note="shown", acceptance_criteria="it can be shown"
        )
        self.happened(i, local)
        return i

    def reopen(self, i):
        body = {"status": "in_progress", "rationale": "bug", "revision": self.get_task(self.p, i)["revision"]}
        self.ok(self.patch_task(self.p, i, **body))

    def expense(self, amount, date, **body):
        body = {"amount": amount, "currency": "USD", "date": date, "category": "Art", **body}
        return self.ok(self.c.post(f"{self.url}/expenses", json=body), 201)["id"]


class RecordTests(ReviewCase):
    def test_every_field_is_kept(self):
        body = {
            "accomplishments": "Boss fight\nSound pass",
            "blockers": "Waiting for “fonts”",
            "lessons": "Smaller tasks",
            "rest_plan": "Sonntag frei für alle",
            "minutes_worked": 750,
            "priorities": ["Port menus", "Fix saves", "Rest"],
        }
        r = self.get(self.add(**body))
        self.assertEqual({k: r[k] for k in body}, body)
        self.assertEqual((r["week_start"], r["week_end"], r["finished_at"], r["revision"]), (MONDAY, TODAY, None, 1))

    def test_bad_input_changes_nothing(self):
        i = self.add()
        bad = [("minutes_worked", v) for v in (-1, 10_081, 1.5, "60", True)]
        bad += [("priorities", ["a", "b", "c", "d"]), ("priorities", ["a", " "]), ("lessons", "x" * 20_001)]
        bad += [("snapshot_json", "{}"), ("figures", {}), ("finished_at", "2027-03-14T00:00:00Z")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                self.refused(self.post("2027-03-01", **{field: value}), field)
        self.refused(self.patch(i, week_start="2027-03-01"), "week_start")
        for day in ("2027-03-09", "2027-03-15", "2027-02-30", None):  # not a Monday, not started, not a day, missing
            with self.subTest(day=day):
                self.refused(self.post(day), "week_start")
        self.assertEqual((self.weeks(), self.get(i)["revision"]), ([MONDAY], 1))

    def test_a_week_has_one_review(self):
        i = self.add(lessons="kept")
        self.refused(self.post(lessons="other"), "week_start", 409)
        self.ok(self.c.delete(f"{self.url}/reviews/{i}", params={"revision": 1}))
        self.assertEqual(self.c.get(f"{self.url}/reviews/{i}").status_code, 404)
        r = self.post(lessons="other")
        self.refused(r, "week_start", 409)
        self.assertIn("archived", r.json()["message"])
        self.assertEqual((self.weeks(), self.weeks(archived=True)), ([], [MONDAY]))
        back = f"{self.url}/reviews/{i}/unarchive"
        self.assertEqual(self.c.post(back, json={"revision": 1}).status_code, 409)
        self.ok(self.c.post(back, json={"revision": 2}))
        self.assertEqual(self.c.post(back, json={"revision": 3}).status_code, 409)
        self.assertEqual((self.get(i)["lessons"], self.weeks(archived=True)), ("kept", []))

    def test_simultaneous_new_reviews_have_one_winner(self):
        got = []
        threads = [threading.Thread(target=lambda: got.append(self.post().status_code)) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [201, 409, 409, 409])

    def test_list_order_filters_and_search(self):
        weeks = ["2027-02-22", MONDAY, "2027-03-01"]
        ids = {w: self.add(w) for w in weeks}
        self.ok(self.patch(ids[MONDAY], priorities=["ÜBER wichtig"]))
        self.ok(self.finish(ids["2027-03-01"]))
        for limit in (1, 2, 100):
            self.assertEqual(self.weeks(limit=limit), sorted(weeks, reverse=True))
        self.assertEqual(self.weeks(finished=True), ["2027-03-01"])
        self.assertEqual(self.weeks(finished=False), [MONDAY, "2027-02-22"])
        self.assertEqual(self.weeks(q="über"), [MONDAY])


class FigureTests(ReviewCase):
    def test_the_week_starts_and_ends_at_local_midnight(self):
        self.done("before", "2027-03-07T23:59:59")
        self.done("first", "2027-03-08T00:00:00")
        self.done("last", "2027-03-14T23:59:59")
        self.done("after", "2027-03-15T00:00:00")
        f = self.get(self.add())["figures"]
        self.assertEqual([t["title"] for t in f["completed"]], ["first", "last"])

    def test_a_task_counts_once_in_the_week_it_was_last_completed(self):
        i = self.done("again", "2027-03-09T12:00:00")
        review = self.add()
        self.assertEqual(len(self.get(review)["figures"]["completed"]), 1)
        self.reopen(i)
        self.assertEqual(self.get(review)["figures"]["completed"], [])
        self.ok(self.patch_task(self.p, i, status="done", revision=self.get_task(self.p, i)["revision"]))
        self.sql(
            "UPDATE audit_events SET created_at='2027-03-20 12:00:00' WHERE rowid="
            "(SELECT max(rowid) FROM audit_events WHERE action='task.completed')"
        )
        self.assertEqual(self.get(review)["figures"]["completed"], [], "it belongs to a later week now")

    def test_money_gates_decisions_and_plans_of_the_week(self):
        self.sql("UPDATE projects SET budget_minor=10000 WHERE id=?", self.p)
        self.expense("30.10", MONDAY)
        self.expense("10", TODAY, kind="refund")
        self.expense("5", TODAY, excluded=True)
        self.expense("40", "2027-03-07")
        self.expense("1", "2027-03-15")
        g = self.ok(self.c.post(f"{self.url}/milestones", json={"title": "Slice"}), 201)["id"]
        body = {"decision": "deferred", "review_note": "late", "revision": 1}
        self.ok(self.c.post(f"{self.url}/milestones/{g}/review", json=body))
        self.happened(g, "2027-03-10T09:00:00")
        for q, day in (("in", MONDAY), ("out", "2027-03-15")):
            body = {"question": q, "decision": "yes", "decision_date": day}
            self.ok(self.c.post(f"{self.url}/decisions", json=body), 201)
        self.add("2027-03-01", priorities=["Menus"])
        f = self.get(self.add())["figures"]
        self.assertEqual((f["spent_in_week"], f["entries_in_week"]), ({"minor": 2010, "text": "20.10"}, 2))
        self.assertEqual((f["spent"]["text"], f["remaining"]["text"]), ("61.10", "38.90"))
        self.assertEqual([(x["title"], x["decision"]) for x in f["gate_reviews"]], [("Slice", "deferred")])
        self.assertEqual([d["question"] for d in f["decisions"]], ["in"])
        self.assertEqual(f["planned"], ["Menus"])

    def test_how_the_project_stands(self):
        self.task(self.p, due_date="2027-03-13")
        self.task(self.p, blocker="fonts", due_date=TODAY)
        self.task(self.p, status="canceled")
        self.done("x", "2027-03-01T10:00:00")
        self.ok(self.c.post(f"{self.url}/risks", json={"title": "r", "likelihood": 3, "impact": 4}), 201)
        self.ok(self.c.post(f"{self.url}/assets", json={"name": "Font"}), 201)
        f = self.get(self.add())["figures"]
        self.assertEqual([f[k] for k in ("tasks", "tasks_done", "tasks_open")], [4, 1, 2])
        self.assertEqual([f[k] for k in ("tasks_blocked", "tasks_overdue")], [1, 1])
        self.assertEqual([f[k] for k in ("unresolved_risks", "highest_risk", "unresolved_assets")], [1, 12, 1])
        self.assertIsNone(f["remaining"], "no budget is not zero")


class SnapshotTests(ReviewCase):
    def test_later_changes_never_reach_a_finished_review(self):
        task = self.done("Boss fight", "2027-03-09T12:00:00")
        self.expense("10", MONDAY)
        earlier = self.add("2027-03-01", priorities=["Boss"])
        i = self.add(lessons="typo")
        draft = self.get(i)["figures"]
        self.assertEqual([t["title"] for t in draft["completed"]], ["Boss fight"])
        self.ok(self.finish(i))
        kept, raw = self.get(i), self.sql("SELECT snapshot_json FROM weekly_reviews WHERE id=?", i)
        self.assertEqual(kept["figures"], draft)
        self.assertIsNotNone(kept["finished_at"])

        self.ok(self.patch_task(self.p, task, title="renamed", revision=1))
        self.reopen(task)
        self.done("late entry", "2027-03-10T10:00:00")
        self.expense("99", MONDAY)
        self.ok(self.c.post(f"{self.url}/risks", json={"title": "r", "likelihood": 5, "impact": 5}), 201)
        self.ok(self.c.post(f"{self.url}/assets", json={"name": "Font"}), 201)
        self.ok(self.patch(earlier, priorities=["Something else"]))
        self.ok(self.patch(i, lessons="fixed", priorities=["Next"], minutes_worked=60))

        after = self.get(i, today="2028-01-01")
        self.assertEqual((after["figures"], after["finished_at"]), (draft, kept["finished_at"]))
        self.assertEqual(after["lessons"], "fixed")
        self.assertEqual(self.sql("SELECT snapshot_json FROM weekly_reviews WHERE id=?", i), raw)

    def test_a_draft_follows_changes(self):
        i = self.add()
        self.expense("10", MONDAY)
        self.assertEqual(self.get(i)["figures"]["spent_in_week"]["text"], "10.00")

    def test_a_review_is_finished_once_and_as_seen(self):
        i = self.add()
        self.ok(self.patch(i, lessons="x"))
        self.assertEqual(self.finish(i, revision=1).status_code, 409)
        self.assertIsNone(self.get(i)["finished_at"])
        self.ok(self.finish(i))
        self.assertEqual(self.finish(i).status_code, 409)
        self.assertEqual(self.audits(), [("weekly_review.finished", {"week_start": MONDAY})])

    def test_only_corrections_of_a_finished_review_are_audited(self):
        i = self.add(lessons="a", priorities=["p"])
        self.ok(self.patch(i, lessons="b"))
        self.ok(self.finish(i))
        self.ok(self.patch(i, lessons="b", priorities=["p"]))
        self.assertEqual(len(self.audits()), 1)
        self.ok(self.patch(i, lessons="c", priorities=[], minutes_worked=None))
        want = {"before": {"lessons": "b", "priorities": ["p"]}, "after": {"lessons": "c", "priorities": []}}
        self.assertEqual(self.audits()[1:], [("weekly_review.changed", want)])

    def test_archive_backup_and_export_keep_the_figures(self):
        self.done("Boss fight", "2027-03-09T12:00:00")
        i = self.add(minutes_worked=90)
        self.ok(self.finish(i))
        kept = self.get(i)
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.c.delete(f"{self.url}/reviews/{i}", params={"revision": 2}))
        self.ok(self.c.post(f"{self.url}/reviews/{i}/unarchive", json={"revision": 3}))
        self.assertEqual(self.get(i)["figures"], kept["figures"])
        row = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["weekly_reviews"][0]
        self.assertEqual(row["minutes_worked"], 90)
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual(self.get(i), kept)


class ScopeTests(ReviewCase):
    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        self.done("mine", "2027-03-09T12:00:00")
        self.expense("10", MONDAY)
        i = self.add(priorities=["mine"])
        body = {"week_start": "2027-03-15"}
        j = self.ok(self.c.post(f"{other}/reviews", params={"today": "2027-03-20"}, json=body), 201)["id"]
        f = self.ok(self.c.get(f"{other}/reviews/{j}"))["figures"]
        self.assertEqual((f["completed"], f["planned"], f["spent"]["minor"], f["tasks"]), ([], [], 0, 0))
        for r in (
            self.c.get(f"{other}/reviews/{i}"),
            self.c.patch(f"{other}/reviews/{i}", json={"lessons": "x", "revision": 1}),
            self.c.post(f"{other}/reviews/{i}/finish", json={"revision": 1}),
            self.c.post(f"{other}/reviews/{i}/unarchive", json={"revision": 1}),
            self.c.delete(f"{other}/reviews/{i}", params={"revision": 1}),
            self.c.get("/api/v1/projects/nope/reviews"),
            self.c.post("/api/v1/projects/nope/reviews", json={"week_start": "2020-01-06"}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual((self.get(i)["revision"], self.get(i)["finished_at"]), (1, None))

    def test_an_archived_project_refuses_reviews(self):
        i = self.add()
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual((self.finish(i, 1).status_code, self.post("2027-03-01").status_code), (404, 404))
