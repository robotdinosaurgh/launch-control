"""GA-6: completion consistency. Per-edge waivers (F3), POST /tasks/{id}/complete, the reopen rule
(F2, D-004), parent completion (D-005) and audit events."""

import json

from support import AppTestCase
from launch_control import repository


class CompletionCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")

    def rev(self, i):
        return self.get_task(self.p, i)["revision"]

    def status(self, i):
        return self.get_task(self.p, i)["status"]

    def patch(self, i, **body):
        body.setdefault("revision", self.rev(i))
        return self.patch_task(self.p, i, **body)

    def done(self, i, note="ok"):
        r = self.patch(i, status="done", completion_note=note)
        self.assertEqual(r.status_code, 200, r.text)

    def complete(self, i, **body):
        body.setdefault("revision", self.rev(i))
        return self.c.post(f"/api/v1/projects/{self.p}/tasks/{i}/complete", json=body)

    def waiver(self, task, pred):
        return next(
            d["waiver_note"]
            for d in self.detail(self.p)["task_dependencies"]
            if d["task_id"] == task and d["predecessor_id"] == pred
        )

    def audits(self, action=None):
        with repository.db() as c:
            found = [dict(r) for r in c.execute("SELECT * FROM audit_events ORDER BY rowid")]
        for a in found:
            a["detail"] = json.loads(a["detail_json"])
        return [a for a in found if action is None or a["action"] == action]


class WaiverTests(CompletionCase):
    def setUp(self):
        super().setUp()
        self.a = self.task(self.p, title="a")
        self.b = self.task(self.p, title="b", dependencies=[self.a])

    def test_canceled_predecessor_blocks_until_waived(self):
        self.patch(self.a, status="canceled")
        r = self.patch(self.b, status="done", completion_note="ok")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["field_errors"][0]["field"], "dependencies")
        self.assertIn("a", r.json()["message"])
        r = self.patch(self.b, status="done", completion_note="ok", waivers={self.a: "  cut from scope  "})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.waiver(self.b, self.a), "cut from scope")

    def test_waiver_can_be_set_without_completing_and_bumps_the_revision(self):
        r = self.patch(self.b, waivers={self.a: "not needed"})
        self.assertEqual(r.json()["revision"], 2)
        self.assertEqual(self.status(self.b), "not_started")
        [event] = self.audits("dependency.waived")
        self.assertEqual((event["project_id"], event["entity_id"]), (self.p, self.b))
        self.assertEqual(event["detail"], {"predecessor_id": self.a, "waiver_note": "not needed", "previous": None})
        r = self.patch(self.b, waivers={self.a: "not needed"})
        self.assertEqual(r.json()["revision"], 2, "same note: no change")
        self.assertEqual(len(self.audits("dependency.waived")), 1)

    def test_waiver_on_a_new_edge_in_the_same_request(self):
        c = self.task(self.p, title="c")
        r = self.patch(
            self.b,
            dependencies=[self.a, c],
            waivers={c: "external"},
            status="done",
            completion_note="ok",
        )
        self.assertEqual(r.status_code, 422, "a is still unmet")
        self.assertEqual(self.waiver(self.b, self.a), None)
        r = self.patch(
            self.b,
            dependencies=[self.a, c],
            waivers={c: "external", self.a: "later"},
            status="done",
            completion_note="ok",
        )
        self.assertEqual(r.status_code, 200, r.text)

    def test_invalid_waivers(self):
        other = self.task(self.p, title="other")
        cases = [
            ({other: "x"}, "invalid_reference", f"waivers.{other}"),
            ({"missing": "x"}, "invalid_reference", "waivers.missing"),
            ({self.a: "   "}, "validation", f"waivers.{self.a}"),
            ({self.a: "x" * 2001}, "validation", f"waivers.{self.a}"),
            ({self.a: 5}, "validation", f"waivers.{self.a}"),
        ]
        for waivers, code, field in cases:
            with self.subTest(waivers=waivers):
                r = self.patch(self.b, waivers=waivers)
                self.assertEqual((r.status_code, r.json()["code"]), (422, code), r.text)
                self.assertEqual(r.json()["field_errors"][0]["field"], field)
        self.assertEqual(self.patch(self.b, waivers=[]).status_code, 422)
        self.assertEqual(self.rev(self.b), 1)
        self.assertEqual(self.audits(), [])

    def test_clearing_a_waiver_a_done_task_relies_on_is_rejected(self):
        self.patch(self.b, status="done", completion_note="ok", waivers={self.a: "w"})
        r = self.patch(self.b, waivers={self.a: None})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.waiver(self.b, self.a), "w")
        self.done(self.a)
        self.assertEqual(self.patch(self.b, waivers={self.a: None}).status_code, 200)
        self.assertEqual(self.waiver(self.b, self.a), None)
        self.assertEqual(len(self.audits("dependency.waiver_cleared")), 1)

    def test_completion_audit_lists_the_waivers_relied_on(self):
        self.patch(self.b, status="done", completion_note="shipped", waivers={self.a: "w"})
        [event] = self.audits("task.completed")
        self.assertEqual(event["entity_id"], self.b)
        self.assertEqual(
            event["detail"],
            {"via": "edit", "completion_note": "shipped", "waived": [{"predecessor_id": self.a, "waiver_note": "w"}]},
        )


class CompleteEndpointTests(CompletionCase):
    def setUp(self):
        super().setUp()
        self.a = self.task(self.p, title="a")
        self.b = self.task(self.p, title="b", dependencies=[self.a])

    def test_complete(self):
        self.patch(self.a, completion_note="stored evidence")
        r = self.complete(self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"ok": True, "revision": 3})
        t = self.get_task(self.p, self.a)
        self.assertEqual((t["status"], t["completion_note"]), ("done", "stored evidence"))
        [event] = self.audits("task.completed")
        self.assertEqual(event["detail"]["via"], "complete")

    def test_null_note_uses_the_stored_note(self):
        self.patch(self.a, completion_note="stored")
        self.assertEqual(self.complete(self.a, completion_note=None).status_code, 200)
        self.assertEqual(self.get_task(self.p, self.a)["completion_note"], "stored")

    def test_complete_with_note_and_waivers_in_one_request(self):
        r = self.complete(self.b, completion_note="done anyway", waivers={self.a: "deferred to v2"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.waiver(self.b, self.a), "deferred to v2")
        self.assertEqual(self.get_task(self.p, self.b)["completion_note"], "done anyway")

    def test_complete_is_all_or_nothing(self):
        c = self.task(self.p, title="c")
        self.patch(self.b, dependencies=[self.a, c])
        rev = self.rev(self.b)
        r = self.complete(self.b, completion_note="x", waivers={self.a: "w"})  # c still unmet
        self.assertEqual(r.status_code, 422)
        self.assertIn("c", r.json()["message"])
        self.assertEqual(
            (self.status(self.b), self.rev(self.b), self.waiver(self.b, self.a)), ("not_started", rev, None)
        )
        self.assertEqual(self.audits(), [])

    def test_complete_rejections(self):
        self.assertEqual(self.complete(self.a).json()["field_errors"][0]["field"], "completion_note")
        for body in [{"completion_note": "  "}, {"completion_note": "x", "status": "done"}, {"revision": "1"}]:
            with self.subTest(body=body):
                self.assertEqual(self.complete(self.a, **body).status_code, 422)
        self.assertEqual(self.c.post(f"/api/v1/projects/{self.p}/tasks/{self.a}/complete", json={}).status_code, 422)
        self.assertEqual(self.complete(self.a, completion_note="x", revision=9).status_code, 409)
        q = self.project("B")
        r = self.c.post(f"/api/v1/projects/{q}/tasks/{self.a}/complete", json={"completion_note": "x", "revision": 1})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.complete(self.a, completion_note="x").status_code, 200)
        r = self.complete(self.a, completion_note="again")
        self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "status"))

    def test_complete_needs_session_csrf_and_origin(self):
        url = f"/api/v1/projects/{self.p}/tasks/{self.a}/complete"
        body = {"completion_note": "x", "revision": 1}
        self.assertEqual(self.client().post(url, json=body).status_code, 401)
        self.assertEqual(self.c.post(url, json=body, headers={"x-csrf": "wrong"}).status_code, 403)
        self.assertEqual(self.c.post(url, json=body, headers={"origin": "http://evil.test"}).status_code, 403)
        self.assertEqual(self.status(self.a), "not_started")


class ParentCompletionTests(CompletionCase):
    """D-005: a parent cannot be done while any subtask is open (not done, not canceled)."""

    def setUp(self):
        super().setUp()
        self.parent = self.task(self.p, title="parent")
        self.kids = [self.task(self.p, title=f"kid{n}", parent_id=self.parent) for n in range(3)]

    def test_open_subtask_blocks_both_paths(self):
        r = self.patch(self.parent, status="done", completion_note="ok")
        self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "status"))
        self.assertIn("kid0", r.json()["message"])
        self.assertEqual(self.complete(self.parent, completion_note="ok").status_code, 422)

    def test_done_canceled_or_archived_subtasks_do_not_block(self):
        self.done(self.kids[0])
        self.patch(self.kids[1], status="canceled")
        with repository.db() as c:
            c.execute("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id=?", (self.kids[2],))
        self.assertEqual(self.complete(self.parent, completion_note="ok").status_code, 200)

    def test_grandchildren_are_checked_through_their_parent(self):
        grandkid = self.task(self.p, title="grandkid", parent_id=self.kids[0])
        self.assertEqual(self.patch(self.kids[0], status="done", completion_note="ok").status_code, 422)
        self.done(grandkid)
        self.done(self.kids[0])


class DoneParentTests(CompletionCase):
    """D-028 (independent review M1): no edit may leave a done parent with an open subtask. Creating or
    moving an open task under a done parent, and reopening or uncanceling a subtask of one, are refused;
    the parent is reopened first. Nothing is changed and nothing is audited on refusal."""

    def setUp(self):
        super().setUp()
        self.parent = self.task(self.p, title="Parent P")
        self.done(self.parent)

    def tasks(self):
        return {t["id"]: t for t in self.detail(self.p)["tasks"]}

    def assert_refused(self, r, field):
        self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, field), r.text)
        self.assertIn("Parent P", r.json()["message"])

    def test_creating_an_open_subtask_is_refused(self):
        before = self.tasks()
        for status in ("not_started", "in_progress", "blocked"):
            r = self.c.post(
                f"/api/v1/projects/{self.p}/tasks", json={"title": "kid", "parent_id": self.parent, "status": status}
            )
            self.assert_refused(r, "parent_id")
        self.assertEqual(self.tasks(), before)

    def test_creating_a_done_or_canceled_subtask_is_allowed(self):
        self.task(self.p, title="kid1", parent_id=self.parent, status="done", completion_note="ok")
        self.task(self.p, title="kid2", parent_id=self.parent, status="canceled")

    def test_moving_an_open_task_under_a_done_parent_is_refused(self):
        kid = self.task(self.p, title="kid")
        before = self.get_task(self.p, kid)
        self.assert_refused(self.patch(kid, parent_id=self.parent), "parent_id")
        self.assertEqual(self.get_task(self.p, kid), before)

    def test_moving_a_closed_task_under_a_done_parent_is_allowed(self):
        a = self.task(self.p, title="a", status="done", completion_note="ok")
        b = self.task(self.p, title="b", status="canceled")
        self.assertEqual(self.patch(a, parent_id=self.parent).status_code, 200)
        self.assertEqual(self.patch(b, parent_id=self.parent).status_code, 200)

    def test_moving_and_completing_in_one_request_is_allowed(self):
        kid = self.task(self.p, title="kid")
        r = self.patch(kid, parent_id=self.parent, status="done", completion_note="ok")
        self.assertEqual(r.status_code, 200, r.text)

    def test_reopening_or_uncanceling_a_subtask_is_refused(self):
        kid = self.task(self.p, title="kid", parent_id=self.parent, status="done", completion_note="ok")
        gone = self.task(self.p, title="gone", parent_id=self.parent, status="canceled")
        self.assert_refused(self.patch(kid, status="in_progress"), "status")
        self.assert_refused(self.patch(gone, status="not_started"), "status")
        self.assertEqual((self.status(kid), self.status(gone)), ("done", "canceled"))
        self.assertEqual(self.audits("task.reopened"), [])

    def test_done_subtask_can_be_canceled(self):
        kid = self.task(self.p, title="kid", parent_id=self.parent, status="done", completion_note="ok")
        self.assertEqual(self.patch(kid, status="canceled").status_code, 200)

    def test_reopening_the_parent_first_allows_the_subtask(self):
        kid = self.task(self.p, title="kid", parent_id=self.parent, status="done", completion_note="ok")
        self.assertEqual(self.patch(self.parent, status="in_progress").status_code, 200)
        self.assertEqual(self.patch(kid, status="in_progress").status_code, 200)
        self.task(self.p, title="new kid", parent_id=self.parent)  # asserts 200

    def test_existing_inconsistent_rows_do_not_block_unrelated_edits(self):
        """Data from before this rule (or an import) may already hold an open subtask under a done parent;
        edits that do not open the subtask or move it are not refused."""
        kid = self.task(self.p, title="kid", status="done", completion_note="ok")
        self.patch(kid, parent_id=self.parent)
        with repository.db() as c:
            c.execute("UPDATE tasks SET status='not_started' WHERE id=?", (kid,))
        self.assertEqual(self.patch(kid, title="renamed").status_code, 200)
        self.assertEqual(self.patch(kid, status="in_progress").status_code, 200)


class ReopenTests(CompletionCase):
    """F2 / D-004: reopening a task that done tasks rely on needs a rationale; dependents are listed, not changed."""

    def setUp(self):
        super().setUp()
        self.a = self.task(self.p, title="a")
        self.b = self.task(self.p, title="b", dependencies=[self.a])
        self.done(self.a)
        self.done(self.b)

    def test_reopen_without_rationale_is_rejected_and_names_the_dependents(self):
        for status in ["not_started", "in_progress", "blocked", "canceled"]:
            with self.subTest(status=status):
                r = self.patch(self.a, status=status)
                self.assertEqual(r.status_code, 422)
                body = r.json()
                self.assertEqual(body["field_errors"][0]["field"], "rationale")
                self.assertIn("b", body["message"])
        self.assertEqual((self.status(self.a), self.rev(self.a)), ("done", 2))
        self.assertEqual(self.audits("task.reopened"), [])

    def test_reopen_with_rationale(self):
        r = self.patch(self.a, status="in_progress", rationale="  regression found  ")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["affected_dependents"], [{"id": self.b, "title": "b"}])
        self.assertEqual(self.status(self.a), "in_progress")
        self.assertEqual(self.status(self.b), "done", "dependents are never silently changed")
        [event] = self.audits("task.reopened")
        self.assertEqual(
            event["detail"],
            {"status": "in_progress", "rationale": "regression found", "affected_dependents": [self.b]},
        )

    def test_reopen_without_done_dependents_needs_no_rationale_but_is_audited(self):
        self.patch(self.a, rationale="x", status="not_started")
        self.assertEqual(self.patch(self.b, status="not_started").status_code, 200)
        event = self.audits("task.reopened")[-1]
        self.assertEqual(event["detail"], {"status": "not_started", "rationale": None, "affected_dependents": []})

    def test_waived_or_archived_dependents_are_not_affected(self):
        with repository.db() as c:
            c.execute("UPDATE task_dependencies SET waiver_note='w' WHERE task_id=?", (self.b,))
        self.assertEqual(self.patch(self.a, status="not_started").status_code, 200)
        c2 = self.task(self.p, title="c2", dependencies=[self.a])
        self.done(self.a)
        self.done(c2)
        with repository.db() as c:
            c.execute("UPDATE tasks SET archived_at=CURRENT_TIMESTAMP WHERE id=?", (c2,))
        self.assertEqual(self.patch(self.a, status="not_started").status_code, 200)

    def test_rationale_is_only_for_reopening(self):
        for body in [{"title": "a2", "rationale": "why"}, {"status": "not_started", "rationale": "   "}]:
            with self.subTest(body=body):
                r = self.patch(self.a, **body)
                self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "rationale"))
        self.assertEqual(self.status(self.a), "done")

    def test_unrelated_edit_of_a_done_predecessor_needs_no_rationale(self):
        self.assertEqual(self.patch(self.a, title="a renamed", pinned_rank=1).status_code, 200)
        self.assertEqual(self.audits("task.reopened"), [])


class AuditTests(CompletionCase):
    def test_create_as_done_is_audited(self):
        t = self.task(self.p, title="t", status="done", completion_note="imported by hand")
        [event] = self.audits("task.completed")
        self.assertEqual((event["entity_type"], event["entity_id"], event["detail"]["via"]), ("task", t, "create"))

    def test_audit_text_is_stored_as_given(self):
        a = self.task(self.p, title="a")
        self.patch(a, status="done", completion_note='Évidence ✓ "quoted"')
        self.assertEqual(self.audits("task.completed")[0]["detail"]["completion_note"], 'Évidence ✓ "quoted"')

    def test_failed_requests_leave_no_audit(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        self.patch(b, status="done", completion_note="x")
        self.patch(b, status="done", waivers={a: "w"})  # no completion note: 422, waiver rolled back
        self.assertEqual(self.waiver(b, a), None)
        self.assertEqual(self.audits(), [])
