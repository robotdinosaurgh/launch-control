import unittest, tempfile, pathlib, sys, base64, os, sqlite3

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from launch_control import state
from launch_control import launcher
from launch_control.services import session as session_svc
from launch_control.services import backups as backup_svc
from launch_control.api import app as web
from fastapi.testclient import TestClient

# Same fixed placeholder origin as tests/support.py, so this file also runs on its own
# (for example the private archive check with LC_PHASE1_ZIP).
launcher.configure_origin(8765)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        state.DATA = pathlib.Path(self.tmp.name)
        backup_svc.init()
        self.c = TestClient(web.app, base_url=state.ORIGIN)
        self.c.headers["origin"] = state.ORIGIN
        session_svc.new_run_secrets()  # the startup token is single use (GA-4)
        self.c.post("/api/session", json={"token": state.TOKEN})
        self.c.headers["x-csrf"] = state.CSRF

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def project(self, n):
        return self.c.post("/api/v1/projects", json={"name": n}).json()["id"]

    def test_security(self):
        self.assertEqual(self.c.get("/api/v1/projects", headers={"host": "evil.test"}).status_code, 403)
        self.assertEqual(
            self.c.post("/api/v1/projects", json={"name": "x"}, headers={"x-csrf": "bad"}).status_code, 403
        )
        self.assertEqual(self.c.get("/api/v1/projects", headers={"origin": "https://evil.test"}).status_code, 403)

    def test_tasks(self):
        p = self.project("A")
        q = self.project("B")
        url = f"/api/v1/projects/{p}/tasks"
        a = self.c.post(url, json={"title": "a"}).json()["id"]
        b = self.c.post(url, json={"title": "b", "dependencies": [a]}).json()["id"]
        self.assertEqual(
            self.c.patch(url + "/" + a, json={"title": "a", "revision": 1, "dependencies": [b]}).status_code, 422
        )
        self.assertEqual(
            self.c.post(f"/api/v1/projects/{q}/tasks", json={"title": "foreign", "dependencies": [a]}).status_code, 422
        )
        self.assertEqual(
            self.c.patch(
                url + "/" + a, json={"title": "a", "revision": 1, "status": "done", "completion_note": "verified"}
            ).status_code,
            200,
        )
        self.assertEqual(self.c.patch(url + "/" + a, json={"title": "a", "revision": 1}).status_code, 409)
        self.assertEqual(self.c.get(f"/api/v1/projects/{p}/tasks").json()["total"], 2)

    def test_import(self):
        path = os.environ.get("LC_PHASE1_ZIP")
        if not path:
            self.skipTest("Set LC_PHASE1_ZIP to private Phase I archive")
        archive = base64.b64encode(pathlib.Path(path).read_bytes()).decode()
        url = "/api/v1/imports/preview"
        r = self.c.post(url, json={"archive": archive})
        self.assertEqual(r.status_code, 200, r.text)
        v = r.json()
        self.assertEqual(v["counts"], {"tasks": 67, "milestones": 9, "months": 19, "recurring_tasks": 5})
        self.assertEqual(v["resources"], 8)
        self.assertEqual(self.c.get("/api/v1/projects").json()["items"], [])
        r = self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": v["digest"]})
        self.assertEqual(r.status_code, 201, r.text)
        tasks = self.c.get(f"/api/v1/projects/{r.json()['id']}/tasks").json()  # 67 tasks fit on one page
        self.assertEqual((len(tasks["items"]), tasks["total"], tasks["next_cursor"]), (67, 67, None))
        self.assertEqual(sum(len(t["dependencies"]) for t in tasks["items"]), 76)
        self.assertTrue(self.c.post(url, json={"archive": archive}).json()["duplicate"])

    def test_backup(self):
        self.project("A")
        r = self.c.post("/api/v1/backups", json={})
        self.assertEqual(r.status_code, 201)
        c = sqlite3.connect(state.DATA / "backups" / r.json()["filename"])
        self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(c.execute("SELECT count(*) FROM projects").fetchone()[0], 1)
        c.close()


if __name__ == "__main__":
    unittest.main()
