"""Shared test harness: isolated temporary data directory and an authenticated client."""

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from launch_control import state  # noqa: E402
from launch_control import repository  # noqa: E402
from launch_control import launcher  # noqa: E402
from launch_control.services import session as session_svc  # noqa: E402
from launch_control.services import backups as backup_svc  # noqa: E402
from launch_control.api import app as web  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

# The launcher sets the origin from the bound socket; in-process tests use a fixed placeholder.
launcher.configure_origin(8765)


class AppTestCase(unittest.TestCase):
    data_subdir = "data"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self._saved_data = state.DATA
        self.addCleanup(setattr, state, "DATA", self._saved_data)
        state.DATA = pathlib.Path(self.tmp.name) / self.data_subdir
        backup_svc.init()
        self.c = self.client()
        self.c.headers["origin"] = state.ORIGIN
        session_svc.new_run_secrets()  # the startup token is single use (GA-4)
        self.assertEqual(self.c.post("/api/session", json={"token": state.TOKEN}).status_code, 200)
        self.c.headers["x-csrf"] = state.CSRF

    def client(self):
        c = TestClient(web.app, base_url=state.ORIGIN, raise_server_exceptions=False)
        self.addCleanup(c.close)
        return c

    # Helpers -------------------------------------------------------------
    def project(self, name="P"):
        r = self.c.post("/api/v1/projects", json={"name": name})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def all_items(self, path, **params):
        """Every item of a paginated list, following next_cursor."""
        items, cursor = [], None
        while True:
            r = self.c.get(path, params={**params, **({"cursor": cursor} if cursor else {})})
            self.assertEqual(r.status_code, 200, r.text)
            items += r.json()["items"]
            cursor = r.json()["next_cursor"]
            if cursor is None:
                return items

    def detail(self, p):
        """The whole project, put together from its lists. Tasks are in creation order."""
        r = self.c.get(f"/api/v1/projects/{p}")
        self.assertEqual(r.status_code, 200, r.text)
        out = {"project": r.json(), "tasks": self.all_items(f"/api/v1/projects/{p}/tasks", sort="created")}
        for t in ["milestones", "months", "recurrences", "resources"]:
            out[t] = self.all_items(f"/api/v1/projects/{p}/{t}")
        out["task_dependencies"] = [
            {"task_id": t["id"], "predecessor_id": d["predecessor_id"], "waiver_note": d["waiver_note"]}
            for t in out["tasks"]
            for d in t["dependencies"]
        ]
        return out

    def task(self, p, **body):
        body.setdefault("title", "task")
        r = self.c.post(f"/api/v1/projects/{p}/tasks", json=body)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["id"]

    def get_task(self, p, i):
        r = self.c.get(f"/api/v1/projects/{p}/tasks/{i}")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def patch_task(self, p, i, **body):
        return self.c.patch(f"/api/v1/projects/{p}/tasks/{i}", json=body)

    def full_task_body(self, p, i, **changes):
        """Body that resends every editable field, as the current UI does."""
        t = self.get_task(p, i)
        deps = [d["predecessor_id"] for d in self.detail(p)["task_dependencies"] if d["task_id"] == i]
        keys = [
            "title",
            "description",
            "workstream",
            "priority",
            "status",
            "planning_month",
            "estimate_minutes",
            "acceptance_criteria",
            "completion_note",
            "blocker",
            "pinned_rank",
            "milestone_id",
            "parent_id",
            "revision",
        ]
        body = {k: t[k] for k in keys}
        body["dependencies"] = deps
        body.update(changes)
        return body

    def db_count(self, table):
        with repository.db() as c:
            return c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
