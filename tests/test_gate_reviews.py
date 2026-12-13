"""GA-7: gate reviews (F4). POST /milestones/{id}/review, the append-only review history, trimmed
evidence rules, PATCH no longer changing gate state, and plan-ordered milestones."""

import datetime
import json
import threading

from support import AppTestCase
from launch_control import repository


class GateCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.g = self.gate_id("G1", acceptance_criteria="AC")
        self.url = f"/api/v1/projects/{self.p}/milestones/{self.g}"

    def gate_id(self, title, **body):
        r = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": title, **body})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def gate(self, i=None):
        return next(g for g in self.detail(self.p)["milestones"] if g["id"] == (i or self.g))

    def review(self, url=None, **body):
        body.setdefault("revision", self.gate()["revision"])
        return self.c.post(f"{url or self.url}/review", json=body)

    def history(self, url=None):
        r = self.c.get(f"{url or self.url}/reviews")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["items"]

    def audit_count(self):
        return self.db_count("audit_events")


class ReviewTests(GateCase):
    def test_pass(self):
        r = self.review(decision="passed", evidence="  build 42 playtest  ", review_note=" meets AC ")
        self.assertEqual(r.status_code, 200, r.text)
        today = datetime.date.today().isoformat()
        self.assertEqual(r.json(), {"ok": True, "revision": 2, "status": "passed", "actual_date": today})
        g = self.gate()
        self.assertEqual(
            (g["status"], g["evidence"], g["review_note"], g["actual_date"]),
            ("passed", "build 42 playtest", "meets AC", today),
        )

    def test_every_decision_needs_a_note(self):
        for decision in ["pending", "ready_for_review", "passed", "deferred", "failed"]:
            for note in [None, "", "   "]:
                with self.subTest(decision=decision, note=note):
                    body = {"decision": decision, "evidence": "e"}
                    if note is not None:
                        body["review_note"] = note
                    r = self.review(**body)
                    self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "review_note"))
        self.assertEqual((self.gate()["status"], self.gate()["revision"], self.audit_count()), ("pending", 1, 0))

    def test_pass_needs_real_evidence(self):
        for evidence in [None, " \t\n "]:
            with self.subTest(evidence=evidence):
                body = {"decision": "passed", "review_note": "r"}
                if evidence is not None:
                    body["evidence"] = evidence
                self.assertEqual(self.review(**body).status_code, 422)
        self.assertEqual(self.gate()["status"], "pending")

    def test_stored_evidence_is_used_when_omitted(self):
        self.review(decision="ready_for_review", evidence="captured", review_note="ready")
        self.assertEqual(self.review(decision="passed", review_note="approved").status_code, 200)
        self.assertEqual(self.gate()["evidence"], "captured")

    def test_null_evidence_from_a_blank_form_field_keeps_the_stored_evidence(self):
        r = self.review(decision="deferred", evidence=None, review_note="later")
        self.assertEqual(r.status_code, 200, r.text)
        r = self.review(decision="passed", evidence=None, review_note="r")
        self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "evidence"))
        self.review(decision="ready_for_review", evidence="e", review_note="ready")
        self.assertEqual(self.review(decision="passed", evidence=None, review_note="ok").status_code, 200)
        self.assertEqual(self.gate()["evidence"], "e")

    def test_defer_and_fail_record_a_rationale_without_evidence(self):
        for decision in ["deferred", "failed"]:
            with self.subTest(decision=decision):
                r = self.review(decision=decision, review_note=f"{decision}: art not final")
                self.assertEqual(r.status_code, 200, r.text)
                self.assertEqual(self.gate()["review_note"], f"{decision}: art not final")

    def test_actual_date_follows_passing(self):
        self.review(decision="passed", evidence="e", review_note="r")
        with repository.db() as c:
            c.execute("UPDATE milestones SET actual_date='2026-01-15' WHERE id=?", (self.g,))
        self.review(decision="passed", evidence="e2", review_note="re-reviewed")
        self.assertEqual(self.gate()["actual_date"], "2026-01-15", "a re-review keeps the first pass date")
        self.review(decision="failed", review_note="regression")
        self.assertIsNone(self.gate()["actual_date"])

    def test_rejections_change_nothing(self):
        cases = [
            ({"decision": "done", "review_note": "r"}, 422),
            ({"decision": "passed", "review_note": "r", "evidence": "e", "status": "passed"}, 422),
            ({"decision": "passed", "review_note": "r", "evidence": "x" * 20_001}, 422),
            ({"decision": "passed", "review_note": 5, "evidence": "e"}, 422),
            ({"decision": "passed", "review_note": "r", "evidence": "e", "revision": "1"}, 422),
            ({"decision": "passed", "review_note": "r", "evidence": "e", "revision": 9}, 409),
        ]
        for body, status in cases:
            with self.subTest(body=body):
                self.assertEqual(self.review(**body).status_code, status)
        self.assertEqual(
            self.c.post(f"{self.url}/review", json={"decision": "passed", "review_note": "r"}).status_code, 422
        )
        self.assertEqual((self.gate()["status"], self.gate()["revision"], self.audit_count()), ("pending", 1, 0))

    def test_scope(self):
        q = self.project("B")
        body = {"decision": "deferred", "review_note": "r", "revision": 1}
        for url in [
            f"/api/v1/projects/{q}/milestones/{self.g}",
            f"/api/v1/projects/{self.p}/milestones/nope",
            f"/api/v1/projects/nope/milestones/{self.g}",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.c.post(f"{url}/review", json=body).status_code, 404)
                self.assertEqual(self.c.get(f"{url}/reviews").status_code, 404)
        self.assertEqual(self.gate()["status"], "pending")

    def test_needs_session_csrf_and_origin(self):
        body = {"decision": "deferred", "review_note": "r", "revision": 1}
        self.assertEqual(self.client().post(f"{self.url}/review", json=body).status_code, 401)
        self.assertEqual(self.client().get(f"{self.url}/reviews").status_code, 401)
        self.assertEqual(self.c.post(f"{self.url}/review", json=body, headers={"x-csrf": "no"}).status_code, 403)
        self.assertEqual(
            self.c.post(f"{self.url}/review", json=body, headers={"origin": "http://evil.test"}).status_code, 403
        )
        self.assertEqual(self.gate()["status"], "pending")

    def test_concurrent_reviews_have_one_winner(self):
        results = []

        def go(decision):
            body = {"decision": decision, "evidence": "e", "review_note": decision, "revision": 1}
            results.append(self.c.post(f"{self.url}/review", json=body).status_code)

        threads = [threading.Thread(target=go, args=(d,)) for d in ["passed", "failed", "deferred", "passed"]]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [200, 409, 409, 409])
        self.assertEqual(len(self.history()), 1)


class HistoryTests(GateCase):
    def test_history_is_append_only_and_newest_first(self):
        self.assertEqual(self.history(), [])
        self.review(decision="ready_for_review", evidence="draft", review_note="ready")
        self.review(decision="failed", review_note="crash on boot")
        self.review(decision="passed", evidence="fixed build", review_note="approved")
        items = self.history()
        self.assertEqual(
            [(i["previous_status"], i["status"]) for i in items],
            [("failed", "passed"), ("ready_for_review", "failed"), ("pending", "ready_for_review")],
        )
        self.assertEqual(
            items[1], {**items[1], "evidence": "draft", "review_note": "crash on boot", "actual_date": None}
        )
        self.assertEqual(items[0]["evidence"], "fixed build")
        for i in items:
            self.assertRegex(i["at"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_later_edits_do_not_rewrite_history(self):
        self.review(decision="passed", evidence="e", review_note="r")
        self.c.patch(self.url, json={"title": "G1 renamed", "acceptance_criteria": "new AC", "revision": 2})
        self.review(decision="passed", evidence="e2", review_note="r2")
        self.assertEqual([i["review_note"] for i in self.history()], ["r2", "r"])
        self.assertEqual(self.history()[1]["evidence"], "e")

    def test_history_is_per_gate_and_per_project(self):
        other = self.gate_id("G2")
        self.review(decision="deferred", review_note="later")
        self.assertEqual(self.history(f"/api/v1/projects/{self.p}/milestones/{other}"), [])
        with repository.db() as c:
            detail = json.loads(c.execute("SELECT detail_json FROM audit_events").fetchone()[0])
            row = c.execute("SELECT project_id,entity_type,entity_id,action FROM audit_events").fetchone()
        self.assertEqual(tuple(row), (self.p, "milestone", self.g, "milestone.reviewed"))
        self.assertEqual(detail["previous_status"], "pending")


class PatchAndCreateTests(GateCase):
    def test_create_cannot_set_review_fields(self):
        for body in [{"status": "passed"}, {"evidence": "e"}, {"review_note": "r"}]:
            with self.subTest(body=body):
                r = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": "X", **body})
                self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, next(iter(body))))
        self.assertEqual(len(self.detail(self.p)["milestones"]), 1)
        old_ui = {
            "title": "Y",
            "acceptance_criteria": None,
            "target_month": None,
            "status": "pending",
            "evidence": None,
            "review_note": None,
        }
        self.assertEqual(self.c.post(f"/api/v1/projects/{self.p}/milestones", json=old_ui).status_code, 201)

    def test_patch_cannot_change_state_but_edits_planning_fields(self):
        for body in [{"status": "passed"}, {"status": "deferred"}, {"evidence": "e"}, {"review_note": "r"}]:
            with self.subTest(body=body):
                r = self.c.patch(self.url, json={**body, "revision": 1})
                self.assertEqual(r.status_code, 422)
                self.assertIn("review", r.json()["message"].lower())
        r = self.c.patch(self.url, json={"acceptance_criteria": "AC2", "target_month": "2027-03", "revision": 1})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.audit_count(), 0)


class OrderTests(GateCase):
    def test_milestones_are_in_plan_order(self):
        late = self.gate_id("late", target_month="2027-09")
        early = self.gate_id("early", target_month="2027-02")
        unscheduled = self.gate_id("unscheduled")
        same_month = self.gate_id("same month, created later", target_month="2027-02")
        order = [g["id"] for g in self.detail(self.p)["milestones"]]
        self.assertEqual(order, [early, same_month, late, self.g, unscheduled])
