"""Characterisation tests for the Gate A alpha.

Green tests pin current *correct* behaviour so refactors (GA-0 reformat,
GA-3 restructure) cannot silently change it.

Tests decorated with @unittest.expectedFailure encode the *desired*
behaviour for defects in docs/reviews/2026-12-08_GateA_technical_review.md.
They are expected to fail today. When a later ticket fixes the defect, the
run reports an "unexpected success", which fails the suite until the
decorator is removed, so a fix can never land unnoticed.
"""

import sqlite3
import threading
from contextlib import closing
import unittest

from support import AppTestCase
from launch_control import state
from launch_control import migrations
from launch_control import repository
from launch_control.services import session as session_svc
from launch_control.services import backups as backup_svc


class SecurityTests(AppTestCase):
    def test_health_needs_no_session(self):
        r = self.client().get("/api/health")
        self.assertEqual(r.json(), {"status": "ok", "version": "0.1.1"})

    def test_rejects_wrong_host_and_origin(self):
        self.assertEqual(self.c.get("/api/v1/projects", headers={"host": "evil.test"}).status_code, 403)
        self.assertEqual(self.c.get("/api/v1/projects", headers={"host": f"localhost:{state.PORT}"}).status_code, 403)
        self.assertEqual(self.c.get("/api/v1/projects", headers={"origin": "https://evil.test"}).status_code, 403)
        self.assertEqual(self.c.get("/", headers={"host": "evil.test"}).status_code, 403)

    def test_api_requires_session_cookie(self):
        self.assertEqual(self.client().get("/api/v1/projects").status_code, 401)

    def test_mutations_require_csrf_and_origin(self):
        self.assertEqual(
            self.c.post("/api/v1/projects", json={"name": "x"}, headers={"x-csrf": "bad"}).status_code, 403
        )
        c = self.client()
        c.cookies.update(self.c.cookies)
        self.assertEqual(
            c.post("/api/v1/projects", json={"name": "x"}, headers={"x-csrf": state.CSRF}).status_code, 403
        )

    def test_bad_startup_token_rejected(self):
        r = self.client().post("/api/session", json={"token": "wrong"}, headers={"origin": state.ORIGIN})
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("set-cookie", r.headers)

    def test_session_cookie_attributes(self):
        session_svc.new_run_secrets()  # GA-4: the token used in setUp cannot be exchanged again
        r = self.client().post("/api/session", json={"token": state.TOKEN}, headers={"origin": state.ORIGIN})
        cookie = r.headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)

    def test_mutations_require_json(self):
        r = self.c.post("/api/v1/projects", content='{"name":"x"}', headers={"content-type": "text/plain"})
        self.assertEqual(r.status_code, 415)

    def test_oversized_body_rejected(self):
        r = self.c.post(
            "/api/v1/projects",
            content=b'{"name":"' + b"x" * 12_000_001 + b'"}',
            headers={"content-type": "application/json"},
        )
        self.assertEqual(r.status_code, 413)

    def test_security_headers_on_static_and_api(self):
        for path in ["/", "/app.js", "/app.css", "/calendar.js", "/calendar.css", "/api/health"]:
            with self.subTest(path=path):
                r = self.c.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertIn("default-src 'self'", r.headers["content-security-policy"])
                self.assertEqual(r.headers["x-content-type-options"], "nosniff")
                self.assertEqual(r.headers["cache-control"], "no-store")

    # F6 fixed in GA-4: startup token must be single use
    def test_startup_token_is_single_use(self):
        r = self.client().post("/api/session", json={"token": state.TOKEN}, headers={"origin": state.ORIGIN})
        self.assertEqual(r.status_code, 403)


class ProjectTests(AppTestCase):
    def test_create_list_edit_with_revision(self):
        p = self.project("Alpha")
        self.assertEqual([x["name"] for x in self.c.get("/api/v1/projects").json()["items"]], ["Alpha"])
        url = f"/api/v1/projects/{p}"
        self.assertEqual(self.c.patch(url, json={"name": "Beta", "revision": 1}).status_code, 200)
        self.assertEqual(self.detail(p)["project"]["name"], "Beta")
        self.assertEqual(self.c.patch(url, json={"name": "Stale", "revision": 1}).status_code, 409)
        # GA-3: a missing revision is a validation error naming the field (was 409 before GA-3).
        self.assertEqual(self.c.patch(url, json={"name": "NoRev"}).status_code, 422)

    def test_validation(self):
        for body in [
            {},
            {"name": ""},
            {"name": "   "},
            {"name": "x" * 501},
            {"name": "x", "preferred_release_month": "2026-13"},
        ]:
            with self.subTest(body=body):
                self.assertEqual(self.c.post("/api/v1/projects", json=body).status_code, 422)

    def test_unknown_project_is_404(self):
        self.assertEqual(self.c.get("/api/v1/projects/nope").status_code, 404)
        self.assertEqual(self.c.post("/api/v1/projects/nope/tasks", json={"title": "x"}).status_code, 404)


class TaskTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")

    def test_validation(self):
        for body in [
            {"title": ""},
            {"title": "x", "priority": "P9"},
            {"title": "x", "status": "done-ish"},
            {"title": "x", "estimate_minutes": -1},
            {"title": "x", "estimate_minutes": True},
            {"title": "x", "estimate_minutes": 1.5},
            {"title": "x", "planning_month": "2026-1"},
            {"title": "x", "dependencies": "not-a-list"},
        ]:
            with self.subTest(body=body):
                self.assertEqual(self.c.post(f"/api/v1/projects/{self.p}/tasks", json=body).status_code, 422)

    def test_dependency_rules(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        self.assertEqual(
            self.patch_task(self.p, a, **self.full_task_body(self.p, a, dependencies=[b])).status_code, 422, "cycle"
        )
        self.assertEqual(
            self.patch_task(self.p, a, **self.full_task_body(self.p, a, dependencies=[a])).status_code, 422, "self"
        )
        r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json={"title": "c", "dependencies": [a, a]})
        self.assertEqual(r.status_code, 422, "duplicate")
        r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json={"title": "c", "dependencies": ["missing"]})
        self.assertEqual(r.status_code, 422, "missing")

    def test_parent_rules(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", parent_id=a)
        self.assertEqual(self.patch_task(self.p, a, **self.full_task_body(self.p, a, parent_id=b)).status_code, 422)
        self.assertEqual(self.patch_task(self.p, a, **self.full_task_body(self.p, a, parent_id=a)).status_code, 422)

    def test_completion_requires_evidence_and_finished_dependencies(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        self.assertEqual(self.patch_task(self.p, a, **self.full_task_body(self.p, a, status="done")).status_code, 422)
        self.assertEqual(
            self.patch_task(
                self.p, a, **self.full_task_body(self.p, a, status="done", completion_note="  ")
            ).status_code,
            422,
        )
        self.assertEqual(
            self.patch_task(
                self.p, b, **self.full_task_body(self.p, b, status="done", completion_note="ok")
            ).status_code,
            422,
        )
        self.assertEqual(
            self.patch_task(
                self.p, a, **self.full_task_body(self.p, a, status="done", completion_note="ok")
            ).status_code,
            200,
        )
        self.assertEqual(
            self.patch_task(
                self.p, b, **self.full_task_body(self.p, b, status="done", completion_note="ok")
            ).status_code,
            200,
        )

    def test_stale_revision_conflict_and_single_winner_under_concurrency(self):
        t = self.task(self.p, title="race")
        results = []

        def write(n):
            results.append(self.patch_task(self.p, t, title=f"w{n}", revision=1).status_code)

        threads = [threading.Thread(target=write, args=(n,)) for n in range(8)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(sorted(results), [200] + [409] * 7)
        self.assertEqual(self.get_task(self.p, t)["revision"], 2)

    def test_cross_project_links_rejected(self):
        q = self.project("B")
        a = self.task(self.p, title="a")
        g = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": "G"}).json()["id"]
        for body in [{"dependencies": [a]}, {"parent_id": a}, {"milestone_id": g}]:
            with self.subTest(body=body):
                r = self.c.post(f"/api/v1/projects/{q}/tasks", json={"title": "x", **body})
                self.assertEqual(r.status_code, 422)
        self.assertEqual(self.detail(q)["tasks"], [])

    def test_cross_project_edit_rejected(self):
        q = self.project("B")
        a = self.task(self.p, title="a")
        r = self.patch_task(q, a, title="hijack", revision=1)
        self.assertEqual(r.status_code, 404)  # GA-3: scoped mismatch is 404
        self.assertEqual(self.get_task(self.p, a)["title"], "a")

    def test_project_detail_is_scoped(self):
        q = self.project("B")
        self.task(self.p, title="mine")
        self.task(q, title="theirs")
        self.assertEqual([t["title"] for t in self.detail(self.p)["tasks"]], ["mine"])

    # F1 fixed in GA-5: PATCH must not erase omitted fields
    def test_partial_patch_preserves_omitted_fields(self):
        t = self.task(
            self.p, title="t", description="keep", acceptance_criteria="AC", estimate_minutes=60, priority="P0"
        )
        self.assertEqual(self.patch_task(self.p, t, title="renamed", revision=1).status_code, 200)
        after = self.get_task(self.p, t)
        self.assertEqual(
            (after["description"], after["acceptance_criteria"], after["estimate_minutes"], after["priority"]),
            ("keep", "AC", 60, "P0"),
        )

    # F1 fixed in GA-5: omitting dependencies must not delete edges
    def test_partial_patch_preserves_dependencies(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        self.patch_task(self.p, b, title="b2", revision=1)
        self.assertEqual(len(self.detail(self.p)["task_dependencies"]), 1)

    # F2 fixed in GA-6 (D-004): reopening a predecessor of done tasks needs a rationale
    def test_reopen_predecessor_of_done_task_requires_rationale(self):
        a = self.task(self.p, title="a")
        b = self.task(self.p, title="b", dependencies=[a])
        self.patch_task(self.p, a, **self.full_task_body(self.p, a, status="done", completion_note="ok"))
        self.patch_task(self.p, b, **self.full_task_body(self.p, b, status="done", completion_note="ok"))
        r = self.patch_task(self.p, a, **self.full_task_body(self.p, a, status="not_started"))
        self.assertEqual(r.status_code, 422)

    # D-005 implemented in GA-6: parent cannot complete while subtasks are open
    def test_parent_cannot_complete_with_open_subtasks(self):
        parent = self.task(self.p, title="parent")
        self.task(self.p, title="child", parent_id=parent)
        r = self.patch_task(self.p, parent, **self.full_task_body(self.p, parent, status="done", completion_note="ok"))
        self.assertEqual(r.status_code, 422)

    # F7 fixed in GA-3: wrong types must be 4xx, never 500
    def test_wrong_types_never_500(self):
        for body in [
            {"title": "x", "description": {"a": 1}},
            {"title": "x", "estimate_minutes": 2**70},
            {"title": "x", "planning_month": 202601},
            {"title": "x", "dependencies": [{"x": 1}]},
            {"title": "x", "pinned_rank": "abc"},
        ]:
            with self.subTest(body=body):
                r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json=body)
                self.assertTrue(400 <= r.status_code < 500, (body, r.status_code))


class MilestoneTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.g = self.c.post(
            f"/api/v1/projects/{self.p}/milestones", json={"title": "G1", "acceptance_criteria": "AC"}
        ).json()["id"]
        self.url = f"/api/v1/projects/{self.p}/milestones/{self.g}"

    def gate(self):
        return self.detail(self.p)["milestones"][0]

    def review(self, **body):
        return self.c.post(f"{self.url}/review", json=body)

    # GA-7: gates pass only through a review, which needs evidence and a note
    def test_pass_requires_evidence_and_review_note(self):
        base = {"decision": "passed", "revision": 1}
        self.assertEqual(self.review(**base).status_code, 422)
        self.assertEqual(self.review(**base, evidence="e").status_code, 422)
        self.assertEqual(self.review(**base, evidence="e", review_note="r").status_code, 200)
        self.assertEqual(self.gate()["status"], "passed")

    def test_patch_cannot_pass_a_gate(self):
        r = self.c.patch(
            self.url, json={"title": "G1", "revision": 1, "status": "passed", "evidence": "e", "review_note": "r"}
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.gate()["status"], "pending")

    def test_invalid_status_rejected(self):
        self.assertEqual(self.c.patch(self.url, json={"title": "G1", "revision": 1, "status": "done"}).status_code, 422)

    def test_cross_project_gate_edit_rejected(self):
        q = self.project("B")
        r = self.c.patch(f"/api/v1/projects/{q}/milestones/{self.g}", json={"title": "x", "revision": 1})
        self.assertEqual(r.status_code, 404)  # GA-3: scoped mismatch is 404
        self.assertEqual(self.gate()["title"], "G1")

    # F18 fixed in GA-3: UI sends null for a blank textarea; create must not fail
    def test_create_milestone_with_null_acceptance_criteria(self):
        r = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": "G2", "acceptance_criteria": None})
        self.assertEqual(r.status_code, 201, r.text)

    # F4 fixed in GA-7: whitespace is not evidence
    def test_whitespace_evidence_rejected(self):
        r = self.review(decision="passed", evidence=" ", review_note=" ", revision=1)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(self.gate()["status"], "pending")

    # Fixed by GA-5 partial PATCH (F1 applied to gates): a passed gate must not be reverted by an edit
    def test_title_edit_does_not_unpass_gate(self):
        self.review(decision="passed", evidence="e", review_note="r", revision=1)
        self.assertEqual(self.c.patch(self.url, json={"title": "G1 renamed", "revision": 2}).status_code, 200)
        self.assertEqual(self.gate()["status"], "passed")

    # F4 fixed in GA-7: gate transitions are audited
    def test_gate_transition_writes_audit_event(self):
        self.review(decision="passed", evidence="e", review_note="r", revision=1)
        self.assertGreater(self.db_count("audit_events"), 0)


LATEST = migrations.load_migrations()[-1].version


class BackupAndDatabaseTests(AppTestCase):
    data_subdir = "données ÄÖ 空白"  # non-ASCII path with spaces

    def test_backup_is_consistent_snapshot_on_non_ascii_path(self):
        self.project("A")
        r = self.c.post("/api/v1/backups", json={})
        self.assertEqual(r.status_code, 201)
        with closing(sqlite3.connect(state.DATA / "backups" / r.json()["filename"])) as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(c.execute("SELECT count(*) FROM projects").fetchone()[0], 1)
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], LATEST)

    def test_init_is_idempotent_and_sets_version(self):
        backup_svc.init()
        with repository.db() as c:
            self.assertEqual(c.execute("PRAGMA user_version").fetchone()[0], LATEST)
            self.assertEqual(c.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(c.execute("PRAGMA journal_mode").fetchone()[0], "wal")

    def test_refuses_newer_schema(self):
        with repository.db() as c:
            c.execute(f"PRAGMA user_version={LATEST + 1}")
        with self.assertRaises(RuntimeError):
            backup_svc.init()


if __name__ == "__main__":
    unittest.main()
