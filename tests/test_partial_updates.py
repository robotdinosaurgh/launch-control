"""GA-5: partial PATCH (F1), dependency add/remove endpoints and the O(V+E) cycle check (F9)."""

import threading
import time

from support import AppTestCase
from launch_control import errors
from launch_control import repository
from launch_control.services import tasks as task_svc


def edges(c, p):
    return sorted((d["task_id"], d["predecessor_id"]) for d in c.detail(p)["task_dependencies"])


class PartialTaskPatchTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.a = self.task(self.p, title="a")
        self.t = self.task(
            self.p,
            title="t",
            description="keep",
            workstream="Art",
            priority="P0",
            planning_month="2027-01",
            estimate_minutes=60,
            acceptance_criteria="AC",
            blocker="waiting",
            pinned_rank=3,
            dependencies=[self.a],
        )

    def test_only_supplied_keys_are_written(self):
        before = self.get_task(self.p, self.t)
        r = self.patch_task(self.p, self.t, pinned_rank=1, revision=1)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json(), {"ok": True, "revision": 2})
        after = self.get_task(self.p, self.t)
        changed = {k for k in before if before[k] != after[k]}
        self.assertEqual(changed - {"updated_at"}, {"pinned_rank", "revision"})
        self.assertEqual(after["pinned_rank"], 1)
        self.assertEqual(edges(self, self.p), [(self.t, self.a)])

    def test_explicit_null_clears_a_nullable_field(self):
        self.assertEqual(
            self.patch_task(self.p, self.t, description=None, planning_month="", revision=1).status_code, 200
        )
        after = self.get_task(self.p, self.t)
        self.assertIsNone(after["description"])
        self.assertIsNone(after["planning_month"])
        self.assertEqual(after["acceptance_criteria"], "AC")

    def test_null_for_a_required_field_is_rejected_and_nothing_changes(self):
        for body in [{"title": None}, {"priority": None}, {"status": None}, {"dependencies": None}]:
            with self.subTest(body=body):
                r = self.patch_task(self.p, self.t, revision=1, **body)
                self.assertEqual(r.status_code, 422, r.text)
                self.assertEqual(r.json()["field_errors"][0]["field"], next(iter(body)))
        self.assertEqual(self.get_task(self.p, self.t)["revision"], 1)

    def test_revision_only_patch_is_a_no_op(self):
        r = self.patch_task(self.p, self.t, revision=1)
        self.assertEqual(r.json(), {"ok": True, "revision": 1})
        self.assertEqual(self.get_task(self.p, self.t)["revision"], 1)
        self.assertEqual(self.patch_task(self.p, self.t, revision=7).status_code, 409)

    def test_stale_revision_is_checked_before_business_rules(self):
        self.assertEqual(self.patch_task(self.p, self.t, title="t2", revision=1).status_code, 200)
        r = self.patch_task(self.p, self.t, status="done", revision=1)  # would also be 422 (no evidence)
        self.assertEqual(r.status_code, 409)

    def test_full_ui_body_still_works(self):
        r = self.patch_task(self.p, self.t, **self.full_task_body(self.p, self.t, title="renamed"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.get_task(self.p, self.t)["title"], "renamed")
        self.assertEqual(edges(self, self.p), [(self.t, self.a)])

    def test_dependencies_key_sets_the_exact_predecessor_set(self):
        b = self.task(self.p, title="b")
        r = self.patch_task(self.p, self.t, dependencies=[b], revision=1)
        self.assertEqual(r.json()["revision"], 2, "an edge-only change still bumps the revision")
        self.assertEqual(edges(self, self.p), [(self.t, b)])
        self.patch_task(self.p, self.t, dependencies=[], revision=2)
        self.assertEqual(edges(self, self.p), [])

    def test_unchanged_edges_keep_their_waiver_note(self):
        with repository.db() as c:
            c.execute("UPDATE task_dependencies SET waiver_note='agreed' WHERE task_id=?", (self.t,))
        b = self.task(self.p, title="b")
        self.patch_task(self.p, self.t, dependencies=[self.a, b], revision=1)
        notes = {d["predecessor_id"]: d["waiver_note"] for d in self.detail(self.p)["task_dependencies"]}
        self.assertEqual(notes, {self.a: "agreed", b: None})

    def test_resending_the_same_dependencies_does_not_bump_the_revision(self):
        r = self.patch_task(self.p, self.t, dependencies=[self.a], revision=1)
        self.assertEqual(r.json()["revision"], 1)

    def test_failed_patch_rolls_back_edge_changes(self):
        b = self.task(self.p, title="b")
        r = self.patch_task(self.p, self.t, dependencies=[b], parent_id=self.t, revision=1)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(edges(self, self.p), [(self.t, self.a)])
        self.assertEqual(self.get_task(self.p, self.t)["revision"], 1)

    def test_patch_cycle_is_rejected_with_the_field_named(self):
        r = self.patch_task(self.p, self.a, dependencies=[self.t], revision=1)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["field_errors"][0]["field"], "dependencies")
        self.assertEqual(edges(self, self.p), [(self.t, self.a)])

    def test_patch_unknown_or_foreign_predecessor_is_invalid_reference(self):
        q = self.project("B")
        other = self.task(q, title="other")
        for deps in [["missing"], [other]]:
            with self.subTest(deps=deps):
                r = self.patch_task(self.p, self.t, dependencies=deps, revision=1)
                self.assertEqual((r.status_code, r.json()["code"]), (422, "invalid_reference"))
        self.assertEqual(edges(self, self.p), [(self.t, self.a)])


class PartialPatchCompletionTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.a = self.task(self.p, title="a")
        self.b = self.task(self.p, title="b", dependencies=[self.a])

    def done(self, i, rev):
        r = self.patch_task(self.p, i, status="done", completion_note="ok", revision=rev)
        self.assertEqual(r.status_code, 200, r.text)

    def test_status_alone_can_complete_when_evidence_is_stored(self):
        self.patch_task(self.p, self.a, completion_note="shipped", revision=1)
        self.assertEqual(self.patch_task(self.p, self.a, status="done", revision=2).status_code, 200)

    def test_completion_rules_still_apply(self):
        self.assertEqual(self.patch_task(self.p, self.a, status="done", revision=1).status_code, 422)
        self.assertEqual(
            self.patch_task(self.p, self.b, status="done", completion_note="ok", revision=1).status_code, 422
        )

    def test_evidence_cannot_be_blanked_on_a_done_task(self):
        self.done(self.a, 1)
        for note in [None, "  "]:
            with self.subTest(note=note):
                r = self.patch_task(self.p, self.a, completion_note=note, revision=2)
                self.assertEqual(r.status_code, 422)

    def test_unfinished_predecessor_cannot_be_added_to_a_done_task(self):
        self.done(self.a, 1)
        c = self.task(self.p, title="c")
        r = self.patch_task(self.p, self.a, dependencies=[c], revision=2)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])

    def test_unrelated_edit_of_a_done_task_is_not_blocked(self):
        """A done task whose predecessor was reopened (F2, GA-6) can still be renamed or re-ranked."""
        self.done(self.a, 1)
        self.done(self.b, 1)
        with repository.db() as c:
            c.execute("UPDATE tasks SET status='in_progress' WHERE id=?", (self.a,))
        r = self.patch_task(self.p, self.b, title="b renamed", pinned_rank=2, revision=2)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.get_task(self.p, self.b)["status"], "done")


class PartialProjectAndMilestoneTests(AppTestCase):
    def setUp(self):
        super().setUp()
        r = self.c.post(
            "/api/v1/projects", json={"name": "A", "studio": "S", "engine": "E", "preferred_release_month": "2027-05"}
        )
        self.p = r.json()["id"]
        self.purl = f"/api/v1/projects/{self.p}"
        self.g = self.c.post(f"{self.purl}/milestones", json={"title": "G", "acceptance_criteria": "AC"}).json()["id"]
        self.gurl = f"{self.purl}/milestones/{self.g}"

    def proj(self):
        return self.detail(self.p)["project"]

    def gate(self):
        return self.detail(self.p)["milestones"][0]

    def test_project_patch_writes_only_supplied_keys(self):
        r = self.c.patch(self.purl, json={"engine": None, "revision": 1})
        self.assertEqual(r.json(), {"ok": True, "revision": 2})
        p = self.proj()
        self.assertEqual(
            (p["name"], p["studio"], p["engine"], p["preferred_release_month"]), ("A", "S", None, "2027-05")
        )
        self.assertEqual(self.c.patch(self.purl, json={"name": None, "revision": 2}).status_code, 422)
        self.assertEqual(self.c.patch(self.purl, json={"name": "B", "revision": 1}).status_code, 409)

    def review(self, **body):
        return self.c.post(f"{self.gurl}/review", json=body)

    def test_milestone_patch_writes_only_supplied_keys(self):
        self.review(decision="passed", evidence="e", review_note="r", revision=1)
        self.assertEqual(self.c.patch(self.gurl, json={"target_month": "2027-02", "revision": 2}).status_code, 200)
        g = self.gate()
        self.assertEqual(
            (g["title"], g["acceptance_criteria"], g["status"], g["evidence"], g["review_note"]),
            ("G", "AC", "passed", "e", "r"),
        )

    def test_patch_cannot_change_review_fields(self):
        """GA-7: status, evidence and review note change only through a review."""
        self.review(decision="passed", evidence="e", review_note="r", revision=1)
        for body in [{"evidence": None}, {"review_note": ""}, {"status": "pending"}]:
            with self.subTest(body=body):
                r = self.c.patch(self.gurl, json={**body, "revision": 2})
                self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, next(iter(body))))
        self.assertEqual(self.gate()["evidence"], "e")
        r = self.c.patch(
            self.gurl, json={"title": "G", "status": "passed", "evidence": "e", "review_note": "r", "revision": 2}
        )
        self.assertEqual(r.status_code, 200, "unchanged review fields may be resent")

    def test_null_title_or_status_rejected(self):
        for body in [{"title": None}, {"status": None}]:
            with self.subTest(body=body):
                self.assertEqual(self.c.patch(self.gurl, json={**body, "revision": 1}).status_code, 422)

    def test_imported_passed_gate_without_evidence_can_be_renamed(self):
        """Imports can create passed gates without evidence; renaming must not be blocked by that."""
        with repository.db() as c:
            c.execute("UPDATE milestones SET status='passed' WHERE id=?", (self.g,))
        self.assertEqual(self.c.patch(self.gurl, json={"title": "G renamed", "revision": 1}).status_code, 200)


class DependencyEndpointTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.a = self.task(self.p, title="a")
        self.b = self.task(self.p, title="b")
        self.url = f"/api/v1/projects/{self.p}/tasks/{self.b}/dependencies"

    def add(self, pred, rev=1, url=None):
        return self.c.post(url or self.url, json={"predecessor_id": pred, "revision": rev})

    def remove(self, pred, rev, url=None, **kw):
        return self.c.delete(f"{url or self.url}/{pred}", params={"revision": rev}, **kw)

    def test_add_and_remove(self):
        r = self.add(self.a)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json(), {"task_id": self.b, "predecessor_id": self.a, "revision": 2})
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])
        r = self.remove(self.a, 2)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["revision"], 3)
        self.assertEqual(edges(self, self.p), [])
        self.assertEqual(self.get_task(self.p, self.b)["revision"], 3)

    def test_add_leaves_task_fields_and_other_edges_alone(self):
        c = self.task(self.p, title="c")
        self.add(self.a)
        self.add(c, rev=2)
        self.assertEqual(edges(self, self.p), sorted([(self.b, self.a), (self.b, c)]))
        self.assertEqual(self.get_task(self.p, self.b)["title"], "b")

    def test_add_rejections(self):
        q = self.project("B")
        other = self.task(q, title="other")
        self.add(self.a)
        cases = [
            (self.a, 2, 422, "invalid_reference"),  # already a predecessor
            (self.b, 2, 422, "validation"),  # itself
            ("missing", 2, 422, "invalid_reference"),
            (other, 2, 422, "invalid_reference"),  # another project's task
            (self.a, 1, 409, "conflict"),  # stale
        ]
        for pred, rev, status, code in cases:
            with self.subTest(pred=pred, rev=rev):
                r = self.add(pred, rev)
                self.assertEqual((r.status_code, r.json()["code"]), (status, code), r.text)
                if status == 422:
                    self.assertEqual(r.json()["field_errors"][0]["field"], "predecessor_id")
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])
        self.assertEqual(self.get_task(self.p, self.b)["revision"], 2)

    def test_add_cycle_rejected_and_nothing_written(self):
        c = self.task(self.p, title="c", dependencies=[self.b])
        self.add(self.a)  # c -> b -> a
        r = self.add(c, url=f"/api/v1/projects/{self.p}/tasks/{self.a}/dependencies")
        self.assertEqual(r.status_code, 422)
        self.assertIn("cycle", r.json()["message"].lower())
        self.assertEqual(edges(self, self.p), sorted([(c, self.b), (self.b, self.a)]))
        self.assertEqual(self.get_task(self.p, self.a)["revision"], 1)

    def test_add_unfinished_predecessor_to_done_task_rejected(self):
        self.patch_task(self.p, self.b, status="done", completion_note="ok", revision=1)
        self.assertEqual(self.add(self.a, rev=2).status_code, 422)
        self.assertEqual(edges(self, self.p), [])

    def test_scope_and_existence(self):
        q = self.project("B")
        self.assertEqual(self.add(self.a, url=f"/api/v1/projects/{q}/tasks/{self.b}/dependencies").status_code, 404)
        self.assertEqual(self.add(self.a, url=f"/api/v1/projects/{self.p}/tasks/nope/dependencies").status_code, 404)
        self.assertEqual(self.add(self.a, url=f"/api/v1/projects/nope/tasks/{self.b}/dependencies").status_code, 404)
        self.add(self.a)
        self.assertEqual(
            self.remove(self.a, 2, url=f"/api/v1/projects/{q}/tasks/{self.b}/dependencies").status_code, 404
        )
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])

    def test_body_and_revision_validation(self):
        for body in [
            {"predecessor_id": self.a},
            {"predecessor_id": self.a, "revision": "1"},
            {"predecessor_id": 5, "revision": 1},
            {"predecessor_id": self.a, "revision": 1, "x": 1},
        ]:
            with self.subTest(body=body):
                self.assertEqual(self.c.post(self.url, json=body).status_code, 422)
        self.add(self.a)
        self.assertEqual(self.c.delete(f"{self.url}/{self.a}").status_code, 422)
        for rev in ["abc", "0", "1.5"]:
            with self.subTest(rev=rev):
                self.assertEqual(self.remove(self.a, rev).status_code, 422)
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])

    def test_remove_missing_edge_or_stale_revision(self):
        self.assertEqual(self.remove(self.a, 1).status_code, 404)
        self.add(self.a)
        self.assertEqual(self.remove(self.a, 1).status_code, 409)
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])

    def test_endpoints_need_session_csrf_and_origin(self):
        self.add(self.a)
        anon = self.client()
        self.assertEqual(anon.post(self.url, json={"predecessor_id": self.a, "revision": 2}).status_code, 401)
        self.assertEqual(self.remove(self.a, 2, headers={"x-csrf": "wrong"}).status_code, 403)
        self.assertEqual(self.remove(self.a, 2, headers={"origin": "http://evil.test"}).status_code, 403)
        self.assertEqual(edges(self, self.p), [(self.b, self.a)])

    def test_concurrent_opposite_edges_cannot_form_a_cycle(self):
        for n in range(5):
            with self.subTest(round=n):
                x = self.task(self.p, title=f"x{n}")
                y = self.task(self.p, title=f"y{n}")
                results = []

                def go(task, pred):
                    url = f"/api/v1/projects/{self.p}/tasks/{task}/dependencies"
                    results.append(self.add(pred, url=url).status_code)

                threads = [threading.Thread(target=go, args=pair) for pair in [(x, y), (y, x)]]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(sorted(results), [201, 422])
                with repository.db() as c:
                    task_svc.graph(c, self.p)  # raises on a cycle


class CycleCheckScaleTests(AppTestCase):
    """F9: the review measured 1.13 s for one save in a 3,000-task chain (about 12 s at 10,000)."""

    N = 10_000

    def setUp(self):
        super().setUp()
        self.p = self.project("Big")
        self.ids = [f"t{n:05d}" for n in range(self.N)]
        with repository.db() as c:
            c.executemany("INSERT INTO tasks (id,project_id,title) VALUES (?,?,?)", [(i, self.p, i) for i in self.ids])
            c.executemany(
                "INSERT INTO task_dependencies (project_id,task_id,predecessor_id) VALUES (?,?,?)",
                [(self.p, self.ids[n + 1], self.ids[n]) for n in range(self.N - 1)],
            )

    def timed(self, call):
        started = time.perf_counter()
        r = call()
        return r, time.perf_counter() - started

    def test_graph_is_linear_on_a_long_chain(self):
        with repository.db() as c:
            _, took = self.timed(lambda: task_svc.graph(c, self.p))
        self.assertLess(took, 1.0)

    def test_graph_detects_a_cycle_closed_at_the_end_of_a_long_chain(self):
        with repository.db() as c:
            c.execute("INSERT INTO task_dependencies VALUES (?,?,?,NULL)", (self.p, self.ids[0], self.ids[-1]))
            with self.assertRaises(errors.ApiError):
                task_svc.graph(c, self.p)
            c.rollback()

    def test_cycle_through_the_whole_chain_rejected_quickly(self):
        head, tail = self.ids[0], self.ids[-1]
        r, took = self.timed(lambda: self.patch_task(self.p, head, dependencies=[tail], revision=1))
        self.assertEqual(r.status_code, 422)
        self.assertLess(took, 3.0)
        r, took = self.timed(
            lambda: self.c.post(
                f"/api/v1/projects/{self.p}/tasks/{head}/dependencies", json={"predecessor_id": tail, "revision": 1}
            )
        )
        self.assertEqual(r.status_code, 422)
        self.assertLess(took, 3.0)

    def test_saving_one_task_in_a_long_chain_is_fast(self):
        mid = self.ids[self.N // 2]
        r, took = self.timed(lambda: self.patch_task(self.p, mid, title="renamed", revision=1))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertLess(took, 1.0)
        r, took = self.timed(lambda: self.patch_task(self.p, mid, dependencies=[self.ids[0], self.ids[1]], revision=2))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertLess(took, 3.0)
