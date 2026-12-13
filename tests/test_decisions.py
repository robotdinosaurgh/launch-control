"""LC-11b (D-050): decisions. Superseding, what stays fixed, derived status, the list, links, audit."""

import json
import threading

from support import AppTestCase
from launch_control import repository

TODAY = "2027-03-10"


class DecisionCase(AppTestCase):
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

    def post(self, question="Which engine?", **body):
        return self.c.post(f"{self.url}/decisions", json={"question": question, **body})

    def add(self, question="Which engine?", **body):
        return self.ok(self.post(question, **body), 201)["id"]

    def get(self, i, today=TODAY):
        return self.ok(self.c.get(f"{self.url}/decisions/{i}", params={"today": today}))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/decisions/{i}", json=body)

    def supersede(self, i, decision="Godot", **body):
        body.setdefault("supersedes_revision", self.get(i)["revision"])
        return self.post(decision=decision, supersedes_id=i, **body)

    def archive(self, i, revision=None):
        params = {"revision": revision or self.get(i)["revision"]}
        return self.c.delete(f"{self.url}/decisions/{i}", params=params)

    def questions(self, **params):
        return [d["question"] for d in self.all_items(f"{self.url}/decisions", today=TODAY, **params)]

    def audits(self):
        with repository.db() as c:
            found = c.execute("SELECT action,entity_id,detail_json FROM audit_events ORDER BY rowid").fetchall()
        return [(r[0], r[1], json.loads(r[2])) for r in found]

    def milestone(self, p=None, title="Vertical slice"):
        r = self.c.post(f"/api/v1/projects/{p or self.p}/milestones", json={"title": title})
        return self.ok(r, 201)["id"]


class RecordTests(DecisionCase):
    def test_every_field_is_kept_and_text_is_trimmed(self):
        t, m = self.task(self.p, title="Port the prototype"), self.milestone()
        body = {
            "question": "Which engine?",
            "alternatives": "Unity\nUnreal",
            "rationale": " Small “team” ",
            "decision": "Godot für alles",
            "evidence": "Two prototypes",
            "decision_date": "2027-02-01",
            "revisit_date": "2027-06-01",
        }
        d = self.get(self.add(**body, task_ids=[t], milestone_ids=[m]))
        self.assertEqual({k: d[k] for k in body}, {**body, "rationale": "Small “team”"})
        self.assertEqual((d["status"], d["revisit_overdue"], d["revision"]), ("decided", False, 1))
        self.assertEqual((d["supersedes"], d["superseded_by"]), (None, None))
        self.assertEqual([x["title"] for x in d["tasks"]], ["Port the prototype"])
        self.assertEqual([(x["title"], x["status"]) for x in d["milestones"]], [("Vertical slice", "pending")])

    def test_a_question_is_enough_and_can_be_decided_later(self):
        i = self.add()
        self.assertEqual(self.get(i)["status"], "open")
        self.ok(self.patch(i, decision="Godot", decision_date=TODAY))
        self.assertEqual(self.get(i)["status"], "decided")
        self.assertEqual(self.audits(), [], "there was no decision to change yet")

    def test_bad_input_changes_nothing(self):
        i = self.add(decision="Unity")
        bad = [("question", "  "), ("question", "x" * 501), ("decision_date", "2027-02-30"), ("revisit_date", "soon")]
        bad += [("rationale", "x" * 20_001), ("status", "superseded"), ("superseded_by", "x")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                self.refused(self.c.post(f"{self.url}/decisions", json={"question": "x", field: value}), field)
        self.assertEqual((self.get(i)["revision"], self.questions(), self.audits()), (1, ["Which engine?"], []))

    def test_a_date_needs_a_decision(self):
        self.refused(self.post(decision_date=TODAY), "decision_date")
        i = self.add(decision="Unity", decision_date=TODAY)
        self.refused(self.patch(i, decision=None), "decision_date")
        self.ok(self.patch(i, decision=None, decision_date=None))
        self.assertEqual(self.get(i)["status"], "open")

    def test_stale_and_simultaneous_edits(self):
        i, got = self.add(decision="Unity"), []
        threads = [
            threading.Thread(target=lambda n=n: got.append(self.patch(i, decision=f"d{n}", revision=1).status_code))
            for n in range(4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [200, 409, 409, 409])
        self.assertEqual(len(self.audits()), 1)
        self.assertEqual(self.archive(i, revision=1).status_code, 409)

    def test_changes_of_a_decision_are_audited(self):
        i = self.add(decision="Unity", rationale="Known")
        self.ok(self.patch(i, revisit_date="2027-09-01", rationale="Known"))
        self.assertEqual(self.audits(), [])
        self.ok(self.patch(i, decision="Unity 6", rationale="Known"))
        detail = {"before": {"decision": "Unity"}, "after": {"decision": "Unity 6"}}
        self.assertEqual(self.audits(), [("decision.changed", i, detail)])


class SupersedeTests(DecisionCase):
    def test_the_earlier_decision_is_kept_and_linked_both_ways(self):
        old = self.add(decision="Unity", rationale="Known", decision_date="2026-01-01", revisit_date="2026-06-01")
        before = self.get(old)
        new = self.ok(self.supersede(old, rationale="Cheaper", decision_date=TODAY), 201)["id"]
        after, d = self.get(old), self.get(new)
        self.assertEqual((before["status"], after["status"], d["status"]), ("decided", "superseded", "decided"))
        changed = {k for k in before if before[k] != after[k]} - {"updated_at"}
        self.assertEqual(changed, {"status", "superseded_by", "revisit_overdue", "revision"})
        self.assertFalse(after["revisit_overdue"], "a superseded decision needs no look")
        self.assertEqual((after["superseded_by"]["id"], after["superseded_by"]["decision"]), (new, "Godot"))
        self.assertEqual((d["supersedes"]["id"], d["supersedes"]["decision"]), (old, "Unity"))
        self.assertEqual(self.audits(), [("decision.superseded", old, {"superseded_by": new})])

    def test_a_superseded_decision_cannot_change(self):
        old = self.add(decision="Unity")
        new = self.ok(self.supersede(old), 201)["id"]
        before = self.get(old)
        t = self.task(self.p)
        for body in ({"decision": "CryEngine"}, {"revisit_date": TODAY}, {"task_ids": [t]}, {}):
            with self.subTest(body=body):
                self.assertEqual(self.patch(old, **body).status_code, 409)
        self.assertEqual(self.archive(old).status_code, 409)
        self.assertEqual(self.supersede(old, "Unreal").status_code, 409)
        self.assertEqual(self.get(old), before)
        third = self.ok(self.supersede(new, "Unreal"), 201)["id"]
        self.assertEqual([self.get(i)["status"] for i in (old, new, third)], ["superseded", "superseded", "decided"])

    def test_refusals_leave_both_as_they_were(self):
        old, question = self.add(decision="Unity"), self.add("Which art style?")
        self.refused(self.supersede(old, None), "decision")
        self.refused(self.supersede(question), "supersedes_id")
        self.refused(self.post(decision="Godot", supersedes_id="nope", supersedes_revision=1), "supersedes_id")
        self.refused(self.post(decision="Godot", supersedes_id=old), "supersedes_revision")
        self.refused(self.post(decision="Godot", supersedes_revision=1), "supersedes_revision")
        self.refused(self.supersede(old, task_ids=["nope"]), "task_ids")
        self.refused(self.supersede(old, milestone_ids=["nope"]), "milestone_ids")
        self.assertEqual((self.get(old)["status"], self.get(old)["revision"]), ("decided", 1))
        self.assertEqual((self.db_count("decisions"), self.audits()), (2, []))

    def test_superseding_needs_the_decision_as_seen(self):
        old = self.add(decision="Unity")
        self.ok(self.patch(old, decision="Unity 6"))
        self.assertEqual(self.supersede(old, supersedes_revision=1).status_code, 409)
        self.assertEqual(self.get(old)["status"], "decided")

    def test_simultaneous_successors_have_one_winner(self):
        old, got = self.add(decision="Unity"), []
        threads = [
            threading.Thread(
                target=lambda n=n: got.append(self.supersede(old, f"d{n}", supersedes_revision=1).status_code)
            )
            for n in range(4)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [201, 409, 409, 409])
        self.assertEqual(self.db_count("decisions"), 2)

    def test_the_link_is_set_only_when_the_decision_is_made(self):
        a, b = self.add(decision="Unity"), self.add(decision="Godot")
        self.refused(self.patch(b, supersedes_id=a), "supersedes_id")
        new = self.ok(self.supersede(a), 201)["id"]
        self.refused(self.patch(new, decision=None), "decision")

    def test_archiving_the_latest_makes_the_earlier_one_current(self):
        old = self.add(decision="Unity")
        new = self.ok(self.supersede(old, task_ids=[self.task(self.p)]), 201)["id"]
        self.assertEqual(self.ok(self.archive(new))["current_again"], old)
        self.assertEqual((self.get(old)["status"], self.get(old)["superseded_by"]), ("decided", None))
        self.assertEqual(self.c.get(f"{self.url}/decisions/{new}").status_code, 404)
        action, entity, detail = self.audits()[-1]
        self.assertEqual((action, entity), ("decision.archived", new))
        self.assertEqual((detail["decision"], detail["supersedes_id"]), ("Godot", old))
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["decisions"]
        self.assertEqual({r["id"] for r in exported}, {old, new})
        again = self.ok(self.supersede(old, "Unreal"), 201)["id"]
        self.assertEqual(self.get(old)["superseded_by"]["id"], again)
        self.assertIsNone(self.ok(self.archive(self.add()))["current_again"])


class ListTests(DecisionCase):
    def setUp(self):
        super().setUp()
        self.add("undated", decision="yes")
        self.add("old", decision="yes", decision_date="2026-05-01", revisit_date="2027-03-09")
        self.add("new", decision="yes", decision_date="2027-01-01", revisit_date=TODAY, evidence="ÜBER 3 tests")
        self.add("question", revisit_date="2027-01-01")
        gone = self.add("gone", decision="yes", decision_date="2027-02-01", revisit_date="2027-02-02")
        self.ok(self.post("instead", decision="no", supersedes_id=gone, supersedes_revision=1), 201)

    def test_open_then_decided_then_superseded(self):
        order = ["question", "new", "old", "instead", "undated", "gone"]
        for limit in (1, 2, 100):
            with self.subTest(limit=limit):
                self.assertEqual(self.questions(limit=limit), order)

    def test_filters_and_search(self):
        cases = [
            ({"status": "open"}, ["question"]),
            ({"status": "decided"}, ["new", "old", "instead", "undated"]),
            ({"status": "superseded"}, ["gone"]),
            ({"revisit_overdue": True}, ["question", "old"]),
            ({"revisit_overdue": False}, ["new", "instead", "undated", "gone"]),
            ({"q": "über"}, ["new"]),
            ({"q": "nothing like it"}, []),
        ]
        for params, want in cases:
            with self.subTest(params=params):
                self.assertEqual(self.questions(**params), want)
        self.assertEqual(self.c.get(f"{self.url}/decisions", params={"status": "done"}).status_code, 422)


class LinkAndScopeTests(DecisionCase):
    def test_links_are_replaced_and_restored(self):
        t, a, b = self.task(self.p), self.milestone(title="A"), self.milestone(title="B")
        i = self.add(milestone_ids=[a], task_ids=[t])
        for wanted in ([b], [], [a, b]):
            with self.subTest(wanted=len(wanted)):
                revision = self.get(i)["revision"]
                self.ok(self.patch(i, milestone_ids=wanted))
                d = self.get(i)
                self.assertEqual([m["id"] for m in d["milestones"]], wanted)
                self.assertEqual((len(d["tasks"]), d["revision"]), (1, revision + 1))
        self.refused(self.patch(i, milestone_ids=[a, a]), "milestone_ids")
        self.refused(self.patch(i, milestone_ids=[t]), "milestone_ids")
        self.refused(self.patch(i, task_ids=[a]), "task_ids")

    def test_project_isolation(self):
        q = self.project("B")
        other = f"/api/v1/projects/{q}"
        i = self.add(decision="Unity")
        self.refused(self.patch(i, task_ids=[self.task(q)]), "task_ids")
        self.refused(self.patch(i, milestone_ids=[self.milestone(q)]), "milestone_ids")
        body = {"question": "x", "decision": "y", "supersedes_id": i, "supersedes_revision": 1}
        self.refused(self.c.post(f"{other}/decisions", json=body), "supersedes_id")
        for r in (
            self.c.get(f"{other}/decisions/{i}"),
            self.c.patch(f"{other}/decisions/{i}", json={"question": "x", "revision": 1}),
            self.c.delete(f"{other}/decisions/{i}", params={"revision": 1}),
            self.c.get("/api/v1/projects/nope/decisions"),
            self.c.post("/api/v1/projects/nope/decisions", json={"question": "x"}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.all_items(f"{other}/decisions"), [])
        self.assertEqual((self.get(i)["status"], self.get(i)["revision"]), ("decided", 1))

    def test_an_archived_project_refuses_decisions(self):
        i = self.add()
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        r = self.c.patch(f"{self.url}/decisions/{i}", json={"decision": "x", "revision": 1})
        self.assertEqual((r.status_code, self.post().status_code), (404, 404))

    def test_the_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["decisions"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["decisions"])

    def test_backup_and_restore_keep_the_chain(self):
        old = self.add(decision="Unity")
        new = self.ok(self.supersede(old, milestone_ids=[self.milestone()]), 201)["id"]
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.archive(new))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual(self.get(old)["superseded_by"]["id"], new)
        self.assertEqual(len(self.get(new)["milestones"]), 1)
