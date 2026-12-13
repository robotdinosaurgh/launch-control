"""GA-3 validation and errors (F7, F8, F18, 404 on scope mismatch, logging without secrets)."""

import asyncio
import logging
import logging.handlers
import pathlib
import tempfile

from support import AppTestCase
from launch_control import state
from launch_control import errors
from launch_control import logs
from launch_control.api import app as web
from launch_control.api import projects as projects_api

ENVELOPE_KEYS = {"code", "message", "field_errors", "request_id"}


class EnvelopeMixin:
    def assert_envelope(self, r, status, code=None):
        self.assertEqual(r.status_code, status, r.text)
        body = r.json()
        self.assertEqual(set(body), ENVELOPE_KEYS, body)
        self.assertIsInstance(body["message"], str)
        self.assertTrue(body["message"])
        self.assertIsInstance(body["field_errors"], list)
        self.assertEqual(body["request_id"], r.headers.get("x-request-id"))
        if code:
            self.assertEqual(body["code"], code)
        self.assertNotIn("Traceback", r.text)
        return body


class EnvelopeTests(EnvelopeMixin, AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")

    def test_validation_error_names_the_field(self):
        r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json={"title": "x", "estimate_minutes": -1})
        body = self.assert_envelope(r, 422, "validation")
        self.assertEqual([e["field"] for e in body["field_errors"]], ["estimate_minutes"])
        self.assertTrue(body["field_errors"][0]["message"])

    def test_nested_field_path(self):
        r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json={"title": "x", "dependencies": ["a", 5]})
        body = self.assert_envelope(r, 422, "validation")
        self.assertIn("dependencies.1", [e["field"] for e in body["field_errors"]])

    def test_malformed_json_is_400(self):
        r = self.c.post("/api/v1/projects", content=b"{not json", headers={"content-type": "application/json"})
        self.assert_envelope(r, 400, "malformed")

    def test_non_object_body_is_400(self):
        for raw in [b"[]", b'"x"', b"null", b""]:
            with self.subTest(raw=raw):
                r = self.c.post("/api/v1/projects", content=raw, headers={"content-type": "application/json"})
                self.assertIn(r.status_code, (400, 422))
                self.assert_envelope(r, r.status_code)

    def test_every_response_has_a_request_id(self):
        ids = {self.c.get("/api/health").headers["x-request-id"] for _ in range(3)}
        self.assertEqual(len(ids), 3)
        self.assertIn("x-request-id", self.c.get("/").headers)

    def test_client_request_id_is_not_trusted(self):
        r = self.c.get("/api/health", headers={"x-request-id": "evil\nline"})
        self.assertNotIn("evil", r.headers["x-request-id"])

    def test_guard_rejections_use_the_envelope(self):
        self.assert_envelope(self.client().get("/api/v1/projects"), 401, "unauthorized")
        self.assert_envelope(self.c.get("/api/v1/projects", headers={"host": "evil.test"}), 403, "forbidden")
        self.assert_envelope(self.c.post("/api/v1/projects", json={"name": "x"}, headers={"x-csrf": "no"}), 403)
        r = self.c.post("/api/v1/projects", content=b"name=x", headers={"content-type": "text/plain"})
        self.assert_envelope(r, 415, "unsupported_media_type")

    def test_business_rule_errors_use_the_envelope(self):
        a = self.task(self.p, title="a")
        r = self.patch_task(self.p, a, **self.full_task_body(self.p, a, status="done"))
        self.assert_envelope(r, 422, "validation")
        self.assert_envelope(self.c.get("/api/v1/projects/nope"), 404, "not_found")

    def test_foreign_reference_is_422_invalid_reference(self):
        q = self.project("B")
        other = self.task(q, title="other")
        r = self.c.post(f"/api/v1/projects/{self.p}/tasks", json={"title": "x", "dependencies": [other]})
        self.assert_envelope(r, 422, "invalid_reference")


class TypeFuzzTests(EnvelopeMixin, AppTestCase):
    """Every field, wrong type or out of range: always 4xx with the envelope, never 500."""

    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.t = self.task(self.p, title="t")
        self.g = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": "G", "acceptance_criteria": "a"})
        self.g = self.g.json()["id"]

    def check(self, method, url, bodies):
        for body in bodies:
            with self.subTest(url=url, body=body):
                r = self.c.request(method, url, json=body)
                self.assertTrue(400 <= r.status_code < 500, (body, r.status_code, r.text))
                self.assertNotIn(r.status_code, (404, 405), "the route must exist for this to test validation")
                self.assert_envelope(r, r.status_code)

    def test_tasks(self):
        long = "x" * 20_001
        bad = [
            {"title": None},
            {"title": 5},
            {"title": ""},
            {"title": "   "},
            {"title": "x" * 501},
            {"description": {"a": 1}},
            {"description": long},
            {"workstream": "x" * 101},
            {"workstream": 3},
            {"priority": "P9"},
            {"priority": None},
            {"status": "finished"},
            {"status": 1},
            {"planning_month": 202601},
            {"planning_month": "2026-13"},
            {"planning_month": "2026-1"},
            {"planning_month": "٢٠٢٦-٠١"},  # Arabic-Indic digits
            {"estimate_minutes": 2**70},
            {"estimate_minutes": -1},
            {"estimate_minutes": 1.5},
            {"estimate_minutes": True},
            {"estimate_minutes": "5"},
            {"acceptance_criteria": []},
            {"completion_note": long},
            {"blocker": "x" * 2001},
            {"pinned_rank": "abc"},
            {"pinned_rank": 1.5},
            {"pinned_rank": 10**9},
            {"milestone_id": {}},
            {"milestone_id": "x" * 65},
            {"parent_id": 5},
            {"dependencies": [{"x": 1}]},
            {"dependencies": "abc"},
            {"dependencies": ["a", "a"]},
            {"dependencies": ["d"] * 501},
            {"bogus": 1},
        ]
        url = f"/api/v1/projects/{self.p}/tasks"
        self.check("POST", url, [{"title": "x", **b} for b in bad])
        edit = {**self.full_task_body(self.p, self.t)}
        self.check("PATCH", f"{url}/{self.t}", [{**edit, **b} for b in bad] + [{**edit, "revision": "1"}])

    def test_projects(self):
        bad = [
            {"name": None},
            {"name": ""},
            {"name": {}},
            {"name": "x" * 501},
            {"studio": {}},
            {"studio": "x" * 201},
            {"engine": 5},
            {"preferred_release_month": "May"},
            {"bogus": 1},
        ]
        self.check("POST", "/api/v1/projects", [{"name": "n", **b} for b in bad])
        self.check("PATCH", f"/api/v1/projects/{self.p}", [{"name": "n", "revision": 1, **b} for b in bad])

    def test_milestones(self):
        bad = [
            {"title": None},
            {"title": 1},
            {"acceptance_criteria": 5},
            {"target_month": "2026-00"},
            {"status": "done"},
            {"evidence": {}},
            {"review_note": ["x"]},
            {"bogus": 1},
        ]
        url = f"/api/v1/projects/{self.p}/milestones"
        self.check("POST", url, [{"title": "g", **b} for b in bad])
        self.check("PATCH", f"{url}/{self.g}", [{"title": "g", "revision": 1, **b} for b in bad])

    def test_import_and_session(self):
        bad = [{"archive": 5}, {"archive": "e30=", "clone": "yes"}, {"archive": "e30=", "x": 1}, {}]
        self.check("POST", "/api/v1/imports/preview", [*bad, {"archive": "e30=", "commit": True}])
        digest = {"digest": "0" * 64}
        commit = [{**b, **digest} for b in bad] + [{"archive": "e30="}, {"archive": "e30=", "digest": 5}]
        self.check("POST", "/api/v1/imports/commit", commit)
        anon = self.client()
        for body in [{"token": 5}, {"token": "x" * 1000}, {}, {"token": "t", "x": 1}]:
            with self.subTest(body=body):
                r = anon.post("/api/session", json=body, headers={"origin": state.ORIGIN})
                self.assertTrue(400 <= r.status_code < 500, r.text)
                self.assert_envelope(r, r.status_code)

    def test_valid_ui_shaped_bodies_still_accepted(self):
        """The UI sends every form field, null for blanks and numbers as JSON numbers."""
        url = f"/api/v1/projects/{self.p}/tasks"
        body = {
            "title": "UI",
            "description": None,
            "workstream": None,
            "priority": "P0",
            "status": "in_progress",
            "planning_month": "2026-05",
            "estimate_minutes": 90,
            "acceptance_criteria": None,
            "completion_note": None,
            "blocker": None,
            "pinned_rank": None,
            "milestone_id": None,
            "parent_id": None,
            "dependencies": [self.t],
        }
        r = self.c.post(url, json=body)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self.c.post(url, json={**body, "planning_month": ""}).status_code, 201)
        r = self.c.post(
            "/api/v1/projects", json={"name": "P", "studio": None, "engine": None, "preferred_release_month": None}
        )
        self.assertEqual(r.status_code, 201, r.text)


class ScopeAndRevisionTests(EnvelopeMixin, AppTestCase):
    def setUp(self):
        super().setUp()
        self.p, self.q = self.project("A"), self.project("B")
        self.t = self.task(self.p, title="t")

    def test_task_in_other_project_is_404_and_unchanged(self):
        r = self.patch_task(self.q, self.t, title="hijack", revision=1)
        self.assert_envelope(r, 404, "not_found")
        self.assertEqual(self.get_task(self.p, self.t)["title"], "t")

    def test_missing_records_are_404(self):
        self.assert_envelope(self.patch_task(self.p, "nope", title="x", revision=1), 404, "not_found")
        url = f"/api/v1/projects/{self.p}/milestones/nope"
        self.assert_envelope(self.c.patch(url, json={"title": "x", "revision": 1}), 404, "not_found")
        self.assert_envelope(self.c.patch("/api/v1/projects/nope", json={"name": "x", "revision": 1}), 404)

    def test_gate_in_other_project_is_404(self):
        g = self.c.post(f"/api/v1/projects/{self.p}/milestones", json={"title": "G"}).json()["id"]
        r = self.c.patch(f"/api/v1/projects/{self.q}/milestones/{g}", json={"title": "x", "revision": 1})
        self.assert_envelope(r, 404, "not_found")

    def test_stale_revision_is_409(self):
        self.assertEqual(self.patch_task(self.p, self.t, **self.full_task_body(self.p, self.t)).status_code, 200)
        r = self.patch_task(self.p, self.t, **self.full_task_body(self.p, self.t, revision=1))
        self.assert_envelope(r, 409, "conflict")

    def test_missing_revision_is_422_naming_revision(self):
        r = self.c.patch(f"/api/v1/projects/{self.p}", json={"name": "x"})
        body = self.assert_envelope(r, 422, "validation")
        self.assertEqual([e["field"] for e in body["field_errors"]], ["revision"])

    def test_blank_milestone_criteria_from_the_ui(self):
        """F18: the UI sends null for an empty textarea, on create and on edit."""
        url = f"/api/v1/projects/{self.p}/milestones"
        r = self.c.post(url, json={"title": "G", "acceptance_criteria": None, "target_month": None})
        self.assertEqual(r.status_code, 201, r.text)
        g = r.json()["id"]
        r = self.c.patch(f"{url}/{g}", json={"title": "G", "acceptance_criteria": None, "revision": 1})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.detail(self.p)["milestones"][0]["acceptance_criteria"], "")


def asgi_post(headers, body_chunks):
    """Drive the ASGI app directly; returns (status, body, receive_calls)."""
    calls = []
    sent = {}
    chunks = list(body_chunks)

    async def receive():
        calls.append(1)
        if chunks:
            return {"type": "http.request", "body": chunks.pop(0), "more_body": bool(chunks)}
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            sent["status"] = message["status"]
        elif message["type"] == "http.response.body":
            sent["body"] = sent.get("body", b"") + message.get("body", b"")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/session",
        "raw_path": b"/api/session",
        "query_string": b"",
        "root_path": "",
        "client": ("127.0.0.1", 5000),
        "server": ("127.0.0.1", state.PORT),
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
    }
    asyncio.run(web.app(scope, receive, send))
    return sent["status"], sent.get("body", b""), len(calls)


class BodySizeTests(AppTestCase):
    base = {"host": f"127.0.0.1:{8765}", "origin": "http://127.0.0.1:8765", "content-type": "application/json"}

    def test_declared_oversize_is_rejected_before_reading(self):
        status, body, reads = asgi_post({**self.base, "content-length": str(errors.MAX_BODY + 1)}, [b"{}"])
        self.assertEqual(status, 413)
        self.assertEqual(reads, 0, "body must not be read")
        self.assertIn(b'"too_large"', body)

    def test_missing_content_length_is_411(self):
        status, body, reads = asgi_post(dict(self.base), [b'{"token":', b'"x"}'])
        self.assertEqual(status, 411)
        self.assertEqual(reads, 0)

    def test_invalid_content_length_is_400(self):
        for value in ["abc", "-1", "1e3"]:
            with self.subTest(value=value):
                status, _, reads = asgi_post({**self.base, "content-length": value}, [b"{}"])
                self.assertEqual(status, 400)
                self.assertEqual(reads, 0)

    def test_normal_body_still_works(self):
        status, _, _ = asgi_post({**self.base, "content-length": "13"}, [b'{"token":"x"}'])
        self.assertEqual(status, 403)  # reached the handler: wrong token


class UnexpectedErrorAndLogTests(EnvelopeMixin, AppTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.logs = pathlib.Path(tmp.name) / "logs"
        logs.configure_logging(self.logs)
        self.addCleanup(logs.close_logging)

    def log_text(self):
        for h in logs.log.handlers:
            h.flush()
        return (self.logs / "launch-control.log").read_text(encoding="utf-8")

    def test_unexpected_exception_is_500_envelope_and_logged_without_secrets(self):
        saved = projects_api.rows

        def boom(*a, **k):
            raise RuntimeError(f"boom {state.TOKEN} {state.CSRF} {state.SESSION} at {state.DATA / 'x.sqlite'}")

        projects_api.rows = boom
        self.addCleanup(setattr, projects_api, "rows", saved)
        r = self.c.get("/api/v1/projects")
        body = self.assert_envelope(r, 500, "internal")
        for secret in (state.TOKEN, state.CSRF, state.SESSION, "boom", str(state.DATA)):
            self.assertNotIn(secret, r.text)
        log = self.log_text()
        self.assertIn(body["request_id"], log)
        self.assertIn("RuntimeError", log)
        self.assertIn("boom", log)
        for secret in (state.TOKEN, state.CSRF, state.SESSION, str(state.DATA)):
            self.assertNotIn(secret, log)
        self.assertIn("<data>", log)

    def test_requests_are_logged_without_bodies_queries_or_tokens(self):
        self.client().post("/api/session", json={"token": state.TOKEN}, headers={"origin": state.ORIGIN})
        self.c.post("/api/v1/projects", json={"name": "Secret Project Name"})
        self.c.get("/api/v1/projects?q=private-query")
        log = self.log_text()
        self.assertIn("POST /api/v1/projects 201", log)
        self.assertIn("GET /api/v1/projects 200", log)
        for leaked in (state.TOKEN, state.CSRF, state.SESSION, "Secret Project Name", "private-query"):
            self.assertNotIn(leaked, log)

    def test_log_rotates(self):
        handler = next(h for h in logs.log.handlers if isinstance(h, logging.handlers.RotatingFileHandler))
        self.assertGreater(handler.maxBytes, 0)
        self.assertGreater(handler.backupCount, 0)
        handler.maxBytes = 2000
        for _ in range(60):
            self.c.get("/api/health")
        self.log_text()
        self.assertTrue((self.logs / "launch-control.log.1").exists())


if __name__ == "__main__":
    import unittest

    unittest.main()
