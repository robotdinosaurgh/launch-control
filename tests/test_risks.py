"""LC-10c (D-048): the risk register. Derived scores, the order of the list, overdue reviews, linked tasks, audit."""

import json
import threading

from support import AppTestCase
from launch_control import repository

TODAY = "2027-03-10"


class RiskCase(AppTestCase):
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
        self.assertEqual([f["field"] for f in r.json()["field_errors"]], [field])

    def add(self, title="Lead artist leaves", url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/risks", json={"title": title, **body}), 201)["id"]

    def get(self, i, today=TODAY):
        return self.ok(self.c.get(f"{self.url}/risks/{i}", params={"today": today}))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/risks/{i}", json=body)

    def titles(self, **params):
        return [r["title"] for r in self.all_items(f"{self.url}/risks", today=TODAY, **params)]

    def audits(self):
        with repository.db() as c:
            found = c.execute("SELECT action,project_id,detail_json FROM audit_events ORDER BY rowid").fetchall()
        return [(r[0], r[1], json.loads(r[2])) for r in found]


class RecordTests(RiskCase):
    def test_every_field_is_kept_and_text_is_trimmed(self):
        t = self.task(self.p, title="Write handover notes")
        body = {
            "likelihood": 4,
            "impact": 5,
            "rationale": " Two people left “last year” ",
            "mitigation": "Document the pipeline\nSecond artist",
            "trigger": "Missed check-ins",
            "owner": "Producer Ünal",
            "review_date": "2027-04-01",
            "status": "mitigating",
        }
        r = self.get(self.add(**body, task_ids=[t]))
        self.assertEqual({k: r[k] for k in body}, {**body, "rationale": "Two people left “last year”"})
        self.assertEqual((r["score"], r["review_overdue"], r["revision"]), (20, False, 1))
        self.assertEqual([x["title"] for x in r["tasks"]], ["Write handover notes"])

    def test_a_title_is_enough(self):
        r = self.get(self.add())
        self.assertEqual((r["status"], r["likelihood"], r["impact"], r["score"]), ("open", None, None, None))
        self.assertEqual((r["rationale"], r["review_date"], r["tasks"]), (None, None, []))

    def test_bad_input_changes_nothing(self):
        i = self.add(likelihood=2, impact=2)
        bad = [("likelihood", v) for v in (0, 6, -1, 2.5, "3", True)] + [("impact", 6)]
        bad += [("status", "closed"), ("status", None), ("title", "  "), ("review_date", "2027-02-30")]
        bad += [("owner", "x" * 501), ("rationale", "x" * 20_001), ("score", 25)]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                if field != "title":
                    self.refused(self.c.post(f"{self.url}/risks", json={"title": "x", field: value}), field)
        self.assertEqual((self.get(i)["revision"], self.titles(), self.audits()), (1, ["Lead artist leaves"], []))

    def test_the_score_follows_its_parts(self):
        i = self.add(likelihood=3)
        self.assertIsNone(self.get(i)["score"])
        self.ok(self.patch(i, impact=4))
        self.assertEqual(self.get(i)["score"], 12)
        self.ok(self.patch(i, likelihood=None))
        self.assertIsNone(self.get(i)["score"], "half an assessment is not a score")

    def test_stale_edits_are_refused(self):
        i = self.add()
        self.ok(self.patch(i, owner="Ada"))
        self.assertEqual(self.patch(i, owner="Bo", revision=1).status_code, 409)
        self.assertEqual(self.c.delete(f"{self.url}/risks/{i}", params={"revision": 1}).status_code, 409)
        self.assertEqual(self.get(i)["owner"], "Ada")

    def test_simultaneous_edits_have_one_winner(self):
        i, got = self.add(), []
        threads = [
            threading.Thread(target=lambda n=n: got.append(self.patch(i, impact=n, revision=1).status_code))
            for n in (1, 2, 3, 4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [200, 409, 409, 409])
        self.assertEqual(len(self.audits()), 1)


class AuditTests(RiskCase):
    def test_only_changes_of_the_assessment_are_audited(self):
        i = self.add(likelihood=2, impact=3)
        self.ok(self.patch(i, owner="Ada", likelihood=2))
        self.ok(self.patch(i, likelihood=5, rationale="Seen twice", status="mitigating", impact=3))
        before = {"likelihood": 2, "rationale": None, "status": "open"}
        after = {"likelihood": 5, "rationale": "Seen twice", "status": "mitigating"}
        self.assertEqual(self.audits(), [("risk.assessed", self.p, {"before": before, "after": after})])

    def test_resolved_risks_stay_and_can_be_opened_again(self):
        i = self.add()
        self.ok(self.patch(i, status="resolved"))
        self.assertEqual(self.titles(), ["Lead artist leaves"])
        self.ok(self.patch(i, status="open"))
        self.assertEqual(len(self.audits()), 2)

    def test_archiving_keeps_the_row_and_its_assessment(self):
        i = self.add(likelihood=1, impact=2)
        self.ok(self.c.delete(f"{self.url}/risks/{i}", params={"revision": 1}))
        self.assertEqual(self.titles(), [])
        self.assertEqual(self.c.get(f"{self.url}/risks/{i}").status_code, 404)
        self.assertEqual(self.c.patch(f"{self.url}/risks/{i}", json={"revision": 2, "impact": 1}).status_code, 404)
        action, _, detail = self.audits()[0]
        self.assertEqual((action, detail["title"], detail["impact"]), ("risk.archived", "Lead artist leaves", 2))
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["risks"]
        self.assertEqual([r["id"] for r in exported], [i])


class ListTests(RiskCase):
    def setUp(self):
        super().setUp()
        self.add("unscored", review_date="2027-03-09")
        self.add("low", likelihood=1, impact=4, review_date=TODAY)
        self.add("resolved high", likelihood=5, impact=5, status="resolved", review_date="2027-01-01")
        self.add("high", likelihood=5, impact=4, status="accepted", review_date="2027-03-01", owner="ÜNAL")
        self.add("low, later", likelihood=2, impact=2)

    def test_unresolved_first_then_the_highest_score(self):
        order = ["high", "low", "low, later", "unscored", "resolved high"]
        for limit in (1, 2, 100):
            with self.subTest(limit=limit):
                self.assertEqual(self.titles(limit=limit), order)

    def test_filters_and_search(self):
        cases = [
            ({"status": "accepted"}, ["high"]),
            ({"unresolved": False}, ["resolved high"]),
            ({"unresolved": True}, ["high", "low", "low, later", "unscored"]),
            ({"review_overdue": True}, ["high", "unscored"]),
            ({"review_overdue": False}, ["low", "low, later", "resolved high"]),
            ({"q": "ünal"}, ["high"]),
            ({"q": "nothing like it"}, []),
        ]
        for params, want in cases:
            with self.subTest(params=params):
                self.assertEqual(self.titles(**params), want)
        self.assertEqual(self.c.get(f"{self.url}/risks", params={"status": "closed"}).status_code, 422)

    def test_a_review_is_overdue_only_after_its_day(self):
        late = {r["title"]: r["review_overdue"] for r in self.all_items(f"{self.url}/risks", today=TODAY)}
        self.assertEqual([t for t, v in late.items() if v], ["high", "unscored"])
        self.assertEqual(len(self.all_items(f"{self.url}/risks", today="2027-03-11", review_overdue=True)), 3)


class LinkAndScopeTests(RiskCase):
    def test_links_are_replaced_and_restored(self):
        a, b = self.task(self.p, title="A"), self.task(self.p, title="B")
        i = self.add(task_ids=[a])
        for wanted in ([b], [], [a, b]):
            with self.subTest(wanted=len(wanted)):
                self.ok(self.patch(i, task_ids=wanted))
                self.assertEqual([t["id"] for t in self.get(i)["tasks"]], wanted)
        self.ok(self.patch(i, owner="Ada"))
        self.assertEqual(len(self.get(i)["tasks"]), 2, "not sent: the links stay")
        self.refused(self.patch(i, task_ids=[a, a]), "task_ids")

    def test_links_of_assets_and_risks_are_separate(self):
        t = self.task(self.p)
        i = self.add(task_ids=[t])
        asset = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Tiles", "task_ids": [t]}), 201)["id"]
        self.ok(self.patch(i, task_ids=[]))
        self.assertEqual(len(self.ok(self.c.get(f"{self.url}/assets/{asset}"))["tasks"]), 1)

    def test_project_isolation(self):
        q = self.project("B")
        other = f"/api/v1/projects/{q}"
        foreign = self.task(q)
        i = self.add()
        self.refused(self.patch(i, task_ids=[foreign]), "task_ids")
        self.refused(self.c.post(f"{self.url}/risks", json={"title": "x", "task_ids": [foreign]}), "task_ids")
        for r in (
            self.c.get(f"{other}/risks/{i}"),
            self.c.patch(f"{other}/risks/{i}", json={"title": "x", "revision": 1}),
            self.c.delete(f"{other}/risks/{i}", params={"revision": 1}),
            self.c.get("/api/v1/projects/nope/risks"),
            self.c.post("/api/v1/projects/nope/risks", json={"title": "x"}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.all_items(f"{other}/risks"), [])
        self.assertEqual((self.titles(), self.get(i)["revision"]), (["Lead artist leaves"], 1))

    def test_an_archived_project_refuses_risks(self):
        i = self.add()
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/risks/{i}", json={"impact": 1, "revision": 1}).status_code, 404)

    def test_backup_and_restore_keep_risks(self):
        i = self.add(likelihood=2, impact=5, rationale="why")
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch(i, rationale="changed"))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual((self.get(i)["rationale"], self.get(i)["score"]), ("why", 10))
