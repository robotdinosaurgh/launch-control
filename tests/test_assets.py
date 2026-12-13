"""LC-10a (D-046): assets, the evidence for their licenses, reviews of their rights, and linked tasks."""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from support import AppTestCase
from launch_control import repository, state
from launch_control.services import assets

TEXT = "Synthetic license. Commercial use allowed. © Künstler".encode()
PDF = b"%PDF-1.7 synthetic license"


class AssetCase(AppTestCase):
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

    def add(self, name="Tileset", url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/assets", json={"name": name, **body}), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/assets/{i}"))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/assets/{i}", json=body)

    def review(self, i, decision="cleared", note="Checked the license text", **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.post(f"{self.url}/assets/{i}/review", json={"decision": decision, "review_note": note, **body})

    def attach(self, i, data=TEXT, filename="LICENSE", url=None):
        body = {"filename": filename, "content": base64.b64encode(data).decode()}
        return self.c.post(f"{url or self.url}/assets/{i}/evidence", json=body)

    def names(self, **params):
        return [a["name"] for a in self.all_items(f"{self.url}/assets", **params)]

    def history(self, i):
        return self.ok(self.c.get(f"{self.url}/assets/{i}/reviews"))["items"]

    def cleared(self, **body):
        i = self.add(license="CC0 1.0", **body)
        self.ok(self.review(i))
        return i


class AssetTests(AssetCase):
    FIELDS = {
        "kind": "Sprite",
        "path_hint": "art/tiles.png",
        "origin": "Asset store",
        "model_version": "2.1",
        "source_url": "https://example.com/tiles?id=1",
        "license": "CC BY 4.0",
        "attribution": "Tiles by Example\nCC BY 4.0",
    }

    def test_roundtrip_and_partial_edit(self):
        i = self.add(**self.FIELDS)
        a = self.get(i)
        self.assertEqual({k: a[k] for k in self.FIELDS}, self.FIELDS)
        self.assertEqual((a["rights_status"], a["evidence"], a["tasks"], a["revision"]), ("unknown", [], [], 1))
        self.assertEqual(self.ok(self.patch(i, kind=None)), {"ok": True, "revision": 2, "reopened": False})
        a = self.get(i)
        self.assertEqual((a["kind"], a["license"]), (None, "CC BY 4.0"))
        self.assertEqual(self.ok(self.patch(i, kind="  "))["revision"], 2, "nothing changed")
        self.assertEqual(self.patch(i, name="x", revision=1).status_code, 409)

    def test_only_spaces_are_not_an_answer(self):
        a = self.get(self.add(name=" Song ", license="  ", origin="\t", source_url=" ", attribution="\n"))
        self.assertEqual(
            [a[k] for k in ("name", "license", "origin", "source_url", "attribution")], ["Song"] + [None] * 4
        )

    def test_refused_values(self):
        for url in (
            "javascript:alert(1)",
            "file:///c:/x",
            "example.com",
            "https://",
            "https://a b",
            "http://[x",
            "//x",
        ):
            with self.subTest(url=url):
                self.refused(self.c.post(f"{self.url}/assets", json={"name": "x", "source_url": url}), "source_url")
        self.refused(self.c.post(f"{self.url}/assets", json={"name": " "}), "name")
        self.refused(self.c.post(f"{self.url}/assets", json={"name": "x", "license": "x" * 501}), "license")
        i = self.add()
        self.refused(self.patch(i, name=None), "name")
        for body in ({"rights_status": "cleared"}, {"review_note": "fine"}):
            self.refused(self.patch(i, **body), next(iter(body)))
            self.refused(self.c.post(f"{self.url}/assets", json={"name": "x", **body}), next(iter(body)))
        self.assertEqual(self.get(i)["rights_status"], "unknown")

    def test_list_puts_open_questions_first_and_filters(self):
        self.cleared(name="Cleared song")
        self.add("Ärmel sprite", origin="AI generated")
        bad = self.add("Borrowed font")
        self.ok(self.review(bad, "not_allowed", "Personal use only"))
        self.assertEqual(self.names(), ["Ärmel sprite", "Borrowed font", "Cleared song"])
        self.assertEqual(self.names(limit=1), self.names())
        self.assertEqual(self.names(unresolved=True), ["Ärmel sprite", "Borrowed font"])
        self.assertEqual(self.names(unresolved=False), ["Cleared song"])
        self.assertEqual(self.names(rights="not_allowed"), ["Borrowed font"])
        self.assertEqual(self.names(q="äRMEL"), ["Ärmel sprite"])
        self.assertEqual(self.names(q="personal"), ["Borrowed font"])
        self.assertEqual(self.names(q="cc0", unresolved=True), [])
        self.assertEqual(self.c.get(f"{self.url}/assets", params={"rights": "fine"}).status_code, 422)

    def test_archive(self):
        i = self.cleared()
        self.assertEqual(self.c.delete(f"{self.url}/assets/{i}", params={"revision": 1}).status_code, 409)
        self.ok(self.c.delete(f"{self.url}/assets/{i}", params={"revision": 2}))
        self.assertEqual(self.names(), [])
        self.assertEqual(self.c.get(f"{self.url}/assets/{i}").status_code, 404)
        self.assertEqual(self.c.patch(f"{self.url}/assets/{i}", json={"revision": 3, "name": "x"}).status_code, 404)
        body = {"decision": "cleared", "review_note": "x", "revision": 3}
        self.assertEqual(self.c.post(f"{self.url}/assets/{i}/review", json=body).status_code, 404)
        self.assertEqual(self.attach(i).status_code, 404)
        tables = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]
        self.assertEqual([a["id"] for a in tables["assets"]], [i])
        last = tables["audit_events"][-1]
        self.assertEqual(
            (last["action"], json.loads(last["detail_json"])["rights_status"]), ("asset.archived", "cleared")
        )

    def test_projects_never_mix(self):
        i = self.cleared()
        e = self.ok(self.attach(i), 201)["id"]
        other = f"/api/v1/projects/{self.project('Other')}"
        self.assertEqual(self.ok(self.c.get(f"{other}/assets"))["total"], 0)
        review = {"decision": "cleared", "review_note": "x", "revision": 3}
        for r in (
            self.c.get(f"{other}/assets/{i}"),
            self.c.patch(f"{other}/assets/{i}", json={"revision": 3, "name": "x"}),
            self.c.delete(f"{other}/assets/{i}", params={"revision": 3}),
            self.c.post(f"{other}/assets/{i}/review", json=review),
            self.c.get(f"{other}/assets/{i}/reviews"),
            self.attach(i, PDF, url=other),
            self.c.get(f"{other}/evidence/{e}"),
            self.c.delete(f"{other}/evidence/{e}", params={"revision": 1}),
        ):
            self.assertEqual(r.status_code, 404, r.request.url)
        self.assertEqual((self.get(i)["name"], self.get(i)["rights_status"]), ("Tileset", "cleared"))
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        for path in ("assets", f"assets/{i}", f"evidence/{e}"):
            self.assertEqual(self.c.get(f"{self.url}/{path}").status_code, 404)


class RightsTests(AssetCase):
    def test_where_it_came_from_is_never_an_approval(self):
        i = self.add(**AssetTests.FIELDS)
        self.ok(self.attach(i), 201)
        self.assertEqual(self.get(i)["rights_status"], "unknown")

    def test_clearing_needs_a_license_and_a_note(self):
        i = self.add()
        self.refused(self.review(i), "decision")
        self.ok(self.patch(i, license="CC0 1.0"))
        self.refused(self.review(i, note="  "), "review_note")
        self.refused(self.review(i, "unknown"), "decision")
        self.assertEqual((self.get(i)["rights_status"], self.history(i)), ("unknown", []))
        self.assertEqual(self.ok(self.review(i)), {"ok": True, "revision": 3, "rights_status": "cleared"})
        self.assertEqual(self.get(i)["review_note"], "Checked the license text")
        # Without a license the other decisions are still possible.
        self.ok(self.review(self.add(), "not_allowed", "No permission"))

    def test_changing_what_was_reviewed_takes_the_clearance_back(self):
        for field, value in (
            ("license", "Proprietary"),
            ("license", None),
            ("origin", "Elsewhere"),
            ("model_version", "3"),
            ("source_url", "https://example.org"),
        ):
            with self.subTest(field=field, value=value):
                i = self.cleared()
                self.assertTrue(self.ok(self.patch(i, **{field: value}))["reopened"])
                self.assertEqual(self.get(i)["rights_status"], "needs_review")
                h = self.history(i)[0]
                self.assertEqual(
                    (h["previous_status"], h["status"], h["changed"]), ("cleared", "needs_review", [field])
                )

    def test_other_changes_keep_it(self):
        i = self.cleared()
        edit = {"name": "New", "kind": "Music", "path_hint": "b", "attribution": "c", "license": "CC0 1.0"}
        self.assertFalse(self.ok(self.patch(i, **edit))["reopened"])
        self.assertEqual(self.get(i)["rights_status"], "cleared")
        bad = self.add(license="X")
        self.ok(self.review(bad, "not_allowed", "no"))
        self.assertFalse(self.ok(self.patch(bad, license="Y"))["reopened"])
        self.assertEqual(self.get(bad)["rights_status"], "not_allowed", "a refusal is never softened by an edit")

    def test_history_keeps_what_each_decision_was_based_on(self):
        i = self.add(license="CC BY 4.0", origin="Store")
        self.ok(self.attach(i), 201)
        self.ok(self.review(i, note="first"))
        self.ok(self.patch(i, license="Proprietary"))
        self.ok(self.review(i, "not_allowed", "second"))
        h = self.history(i)
        self.assertEqual([x["status"] for x in h], ["not_allowed", "needs_review", "cleared"])
        self.assertEqual([x["license"] for x in h], ["Proprietary", None, "CC BY 4.0"])
        self.assertEqual([x["review_note"] for x in h], ["second", None, "first"])
        self.assertEqual((h[2]["evidence"], h[2]["origin"]), (["LICENSE.txt"], "Store"))
        self.assertEqual(self.all_items(f"{self.url}/assets/{i}/reviews", limit=1), h)

    def test_a_review_of_an_older_state_is_refused(self):
        i = self.add(license="CC0 1.0")
        seen = self.get(i)["revision"]
        e = self.ok(self.attach(i), 201)["id"]
        self.assertEqual(self.review(i, revision=seen).status_code, 409, "evidence was added since")
        seen = self.get(i)["revision"]
        self.ok(self.c.delete(f"{self.url}/evidence/{e}", params={"revision": 1}))
        self.assertEqual(self.review(i, revision=seen).status_code, 409, "evidence was removed since")
        self.assertEqual(self.get(i)["rights_status"], "unknown")

    def test_simultaneous_review_and_edit_never_clear_an_unseen_license(self):
        for _ in range(5):
            i = self.add(license="CC0 1.0")
            with ThreadPoolExecutor(2) as pool:
                a = pool.submit(self.review, i, revision=1)
                b = pool.submit(self.patch, i, license="Proprietary", revision=1)
            self.assertEqual(sorted([a.result().status_code, b.result().status_code]), [200, 409])
            now = self.get(i)
            self.assertIn((now["license"], now["rights_status"]), [("CC0 1.0", "cleared"), ("Proprietary", "unknown")])

    def test_a_failure_part_way_changes_nothing(self):
        i = self.cleared()
        with mock.patch.object(assets, "update", side_effect=RuntimeError("stopped")):
            self.assertEqual(self.patch(i, license="Other").status_code, 500)
            self.assertEqual(self.review(i, "not_allowed").status_code, 500)
        self.assertEqual((self.get(i)["rights_status"], len(self.history(i))), ("cleared", 1))


class EvidenceTests(AssetCase):
    def test_roundtrip_of_a_license_text(self):
        i = self.add()
        e = self.ok(self.attach(i), 201)["id"]
        (f,) = self.get(i)["evidence"]
        one = {"id": e, "filename": "LICENSE.txt", "mime": "text/plain", "size_bytes": len(TEXT), "revision": 1}
        self.assertEqual(f, one)
        r = self.c.get(f"{self.url}/evidence/{e}")
        self.assertEqual((r.status_code, r.content), (200, TEXT))
        self.assertEqual(r.headers["content-type"], "application/octet-stream")
        self.assertIn('attachment; filename="LICENSE.txt"', r.headers["content-disposition"])

    def test_what_is_accepted(self):
        i = self.add()
        for data in (b"MZ\x90\x00", b"PK\x03\x04", b"a\x00b", b"\xff\xfea\x00", b"  \n", b"\x1b[31m"):
            with self.subTest(data=data):
                self.refused(self.attach(i, data), "content")
        self.ok(self.attach(i, PDF, "a.txt"), 201)
        self.ok(self.attach(i, b"<html><script>alert(1)</script>", "page.html"), 201)
        self.assertEqual([f["filename"] for f in self.get(i)["evidence"]], ["a.txt.pdf", "page.html.txt"])
        self.refused(self.attach(i, PDF), "content")
        with mock.patch.object(assets, "MAX_EVIDENCE", 2):
            self.assertIn("At most 2 evidence files", self.attach(i, b"third").json()["message"])

    def test_removing_evidence_takes_the_clearance_back(self):
        i = self.add(license="CC0 1.0")
        e = self.ok(self.attach(i), 201)["id"]
        self.ok(self.review(i))
        self.assertEqual(self.c.delete(f"{self.url}/evidence/{e}", params={"revision": 2}).status_code, 409)
        self.assertEqual(self.get(i)["rights_status"], "cleared")
        self.assertTrue(self.ok(self.c.delete(f"{self.url}/evidence/{e}", params={"revision": 1}))["reopened"])
        a = self.get(i)
        self.assertEqual((a["rights_status"], a["evidence"]), ("needs_review", []))
        self.assertEqual(self.history(i)[0]["changed"], ["evidence"])
        self.assertEqual(self.history(i)[1]["evidence"], ["LICENSE.txt"])
        self.assertEqual(self.c.get(f"{self.url}/evidence/{e}").status_code, 404)
        self.ok(self.attach(i), 201)  # it can be attached again

    def test_receipts_and_evidence_are_kept_apart(self):
        i = self.add()
        e = self.ok(self.attach(i, PDF), 201)["id"]
        self.assertEqual(self.c.get(f"{self.url}/receipts/{e}").status_code, 404)
        self.assertEqual(self.c.delete(f"{self.url}/receipts/{e}", params={"revision": 1}).status_code, 404)
        body = {"date": "2031-05-01", "category": "Art", "amount": "10", "currency": "USD"}
        x = self.ok(self.c.post(f"{self.url}/expenses", json=body), 201)["id"]
        file = {"filename": "r.txt", "content": base64.b64encode(TEXT).decode()}
        self.refused(self.c.post(f"{self.url}/expenses/{x}/receipts", json=file), "content")
        file["content"] = base64.b64encode(PDF).decode()
        r = self.ok(self.c.post(f"{self.url}/expenses/{x}/receipts", json=file), 201)["id"]
        self.assertEqual(self.c.get(f"{self.url}/evidence/{r}").status_code, 404)
        self.assertEqual([f["id"] for f in self.get(i)["evidence"]], [e])

    def test_backup_and_restore_bring_evidence_back(self):
        i = self.add(license="CC0 1.0")
        e = self.ok(self.attach(i), 201)["id"]
        self.ok(self.review(i))
        made = self.ok(self.c.post("/api/v1/backups", json={}), 201)
        self.assertEqual((made["files"], made["missing_files"]), (1, 0))
        for f in (state.DATA / "blobs").iterdir():
            f.unlink()
        self.assertEqual(self.c.get(f"{self.url}/evidence/{e}").status_code, 409)
        self.ok(self.patch(i, name="Later", license="Other"))
        found = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": made["filename"]}))
        body = {"restore_id": found["restore_id"], "confirm": "RESTORE"}
        self.ok(self.c.post("/api/v1/restore/commit", json=body))
        self.assertEqual(self.c.get(f"{self.url}/evidence/{e}").content, TEXT)
        self.assertEqual((self.get(i)["name"], self.get(i)["rights_status"]), ("Tileset", "cleared"))


class LinkedTaskTests(AssetCase):
    def linked(self, i):
        return [t["title"] for t in self.get(i)["tasks"]]

    def test_link_unlink_and_link_again(self):
        a, b = self.task(self.p, title="a"), self.task(self.p, title="b")
        i = self.add(task_ids=[b, a])
        self.assertEqual(self.get(i)["tasks"][0], {"id": a, "external_id": None, "title": "a", "status": "not_started"})
        self.assertEqual(self.linked(i), ["a", "b"])
        self.assertEqual(self.ok(self.patch(i, task_ids=[a, b]))["revision"], 1, "the same links are no change")
        self.assertEqual(self.ok(self.patch(i, task_ids=[a]))["revision"], 2)
        self.ok(self.patch(i, name="other fields leave links alone"))
        self.assertEqual(self.linked(i), ["a"])
        self.ok(self.patch(i, task_ids=[b]))
        self.assertEqual(self.linked(i), ["b"])
        self.assertEqual(self.db_count("entity_links"), 2)

    def test_linking_keeps_a_clearance(self):
        i = self.cleared()
        self.assertFalse(self.ok(self.patch(i, task_ids=[self.task(self.p)]))["reopened"])
        self.assertEqual(self.get(i)["rights_status"], "cleared")

    def test_only_tasks_of_this_project(self):
        mine = self.task(self.p)
        theirs = self.task(self.project("Other"))
        i = self.add(task_ids=[mine])
        for wanted in ([theirs], [mine, "nope"], [mine, mine], [i]):
            with self.subTest(wanted=wanted):
                self.refused(self.patch(i, name="changed", task_ids=wanted), "task_ids")
                self.refused(self.c.post(f"{self.url}/assets", json={"name": "x", "task_ids": wanted}), "task_ids")
        self.assertEqual((self.get(i)["name"], self.linked(i), self.db_count("assets")), ("Tileset", ["task"], 1))

    def test_the_link_to_an_archived_task_is_kept(self):
        a, b = self.task(self.p, title="a"), self.task(self.p, title="b")
        i = self.add(task_ids=[a, b])

        def archived(value):
            with repository.db() as c:
                c.execute("UPDATE tasks SET archived_at=? WHERE id=?", (value, a))

        archived("2031-01-01")
        self.assertEqual(self.linked(i), ["b"])
        self.ok(self.patch(i, task_ids=[]))
        archived(None)
        self.assertEqual(self.linked(i), ["a"])


if __name__ == "__main__":
    import unittest

    unittest.main()
