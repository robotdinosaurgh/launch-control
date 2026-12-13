"""LC-11a (D-049): resources. Text kept as written, versions, search, tags, files, linked tasks, isolation."""

import base64
import json
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from fixtures import synthetic_phase1 as fx
from support import AppTestCase
from launch_control import repository, state
from launch_control.services import resources

# Synthetic. The line ends, tabs and spaces at the ends of lines are part of the text.
TEXT = "\n# Guide Ü \r\n\tcode  \r\n<script>alert(1)</script>\n\n"
NOTE = "Synthetic note. © Künstler".encode()


class ResourceCase(AppTestCase):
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
        self.assertEqual([f["field"].split(".")[0] for f in r.json()["field_errors"]], [field])

    def add(self, title="Store page guide", url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/resources", json={"title": title, **body}), 201)["id"]

    def get(self, i, url=None):
        return self.ok(self.c.get(f"{url or self.url}/resources/{i}"))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/resources/{i}", json=body)

    def listed(self, **params):
        return self.all_items(f"{self.url}/resources", **params)

    def titles(self, **params):
        return [r["title"] for r in self.listed(**params)]

    def texts(self, i):
        """Every kept text, newest first."""
        url = f"{self.url}/resources/{i}/versions"
        return [self.ok(self.c.get(f"{url}/{v['id']}"))["body_markdown"] for v in self.all_items(url, limit=2)]

    def sql(self, sql, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(sql, args)]

    def attach(self, i, name="note.txt", data=NOTE):
        body = {"filename": name, "content": base64.b64encode(data).decode()}
        return self.c.post(f"{self.url}/resources/{i}/files", json=body)


class RecordTests(ResourceCase):
    def test_every_field_is_kept_and_the_text_is_not_touched(self):
        t = self.task(self.p, title="Write the store page")
        body = {"source_url": "https://example.com/guide", "source_date": "2027-02-03", "tags": ["Steam", "Märkte"]}
        r = self.get(self.add(" Guide ", body_markdown=TEXT, task_ids=[t], **body))
        self.assertEqual({k: r[k] for k in body}, body)
        self.assertEqual((r["title"], r["body_markdown"], r["revision"], r["filename"]), ("Guide", TEXT, 1, None))
        self.assertEqual([x["title"] for x in r["tasks"]], ["Write the store page"])

    def test_a_title_is_enough(self):
        r = self.get(self.add())
        self.assertEqual((r["body_markdown"], r["tags"], r["files"], r["tasks"]), (None, [], [], []))

    def test_bad_input_changes_nothing(self):
        i = self.add(tags=["a"])
        bad = [("title", " "), ("title", None), ("body_markdown", 5), ("body_markdown", "x" * 5_000_001)]
        bad += [("source_url", "javascript:alert(1)"), ("source_date", "2027-02-30"), ("source_date", "2027-02")]
        bad += [("tags", v) for v in (None, "a", ["a", "A"], ["a,b"], [" "], ["x" * 51], [str(n) for n in range(21)])]
        bad += [("task_ids", ["nope"]), ("filename", "x.md"), ("tags_json", "[]")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                self.refused(self.c.post(f"{self.url}/resources", json={"title": "x", field: value}), field)
        self.assertEqual(
            (self.get(i)["revision"], self.get(i)["tags"], self.titles()), (1, ["a"], ["Store page guide"])
        )

    def test_partial_update_and_stale_revision(self):
        i = self.add(body_markdown="one", tags=["a"], source_date="2027-01-01")
        self.ok(self.patch(i, title="New"))
        self.ok(self.patch(i, tags=[], source_date=None))
        r = self.get(i)
        self.assertEqual((r["title"], r["tags"], r["source_date"], r["body_markdown"]), ("New", [], None, "one"))
        self.assertEqual(self.patch(i, body_markdown="lost", revision=1).status_code, 409)
        self.assertEqual((self.get(i)["body_markdown"], self.texts(i)), ("one", []))

    def test_archive_keeps_everything_and_hides_it(self):
        i = self.add(body_markdown="one")
        self.ok(self.patch(i, body_markdown="two"))
        v = self.all_items(f"{self.url}/resources/{i}/versions")[0]["id"]
        f = self.ok(self.attach(i), 201)["id"]
        url = f"{self.url}/resources/{i}"
        self.assertEqual(self.c.delete(url, params={"revision": 1}).status_code, 409)
        self.ok(self.c.delete(url, params={"revision": 2}))
        self.assertEqual(self.titles(), [])
        for path in (url, f"{url}/versions", f"{url}/versions/{v}"):
            self.assertEqual(self.c.get(path).status_code, 404, path)
        self.assertEqual(self.patch_archived(i), 404)
        self.assertEqual(self.attach(i).status_code, 404)
        tables = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]
        self.assertEqual(len(tables["resources"]), 1)
        self.assertEqual([x["body_markdown"] for x in tables["resource_versions"]], ["one", "two"])
        self.assertEqual([x["id"] for x in tables["attachments"]], [f])

    def patch_archived(self, i):
        return self.c.patch(f"{self.url}/resources/{i}", json={"title": "x", "revision": 3}).status_code


class VersionTests(ResourceCase):
    def test_every_text_is_kept_newest_first(self):
        i = self.add(body_markdown=TEXT)
        self.assertEqual(self.texts(i), [], "nothing has changed yet")
        for text in ("two", None, "two"):
            self.ok(self.patch(i, body_markdown=text))
        self.assertEqual(self.texts(i), ["two", "", "two", TEXT])
        found = self.all_items(f"{self.url}/resources/{i}/versions")
        self.assertEqual([v["characters"] for v in found], [3, 0, 3, len(TEXT)])
        self.assertRegex(found[0]["saved_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_first_version_has_the_time_the_resource_was_made(self):
        i = self.add(body_markdown="one")
        self.sql("UPDATE resources SET created_at='2026-01-02 03:04:05' WHERE id=?", i)
        self.ok(self.patch(i, body_markdown="two"))
        self.assertEqual(self.all_items(f"{self.url}/resources/{i}/versions")[1]["saved_at"], "2026-01-02T03:04:05Z")

    def test_no_version_without_a_new_text(self):
        i = self.add(body_markdown="one")
        self.ok(self.patch(i, title="Other", tags=["x"], body_markdown="one"))
        empty = self.add("Empty")
        self.ok(self.patch(empty, body_markdown=""))
        self.assertEqual((self.texts(i), self.texts(empty)), ([], []))
        self.ok(self.patch(empty, body_markdown="first"))
        self.assertEqual(self.texts(empty), ["first"], "an empty start is not a version")

    def test_versions_cannot_be_changed(self):
        i = self.add(body_markdown="one")
        self.ok(self.patch(i, body_markdown="two"))
        url = f"{self.url}/resources/{i}/versions/{self.all_items(f'{self.url}/resources/{i}/versions')[0]['id']}"
        for method in ("POST", "PATCH", "PUT", "DELETE"):
            self.assertEqual(self.c.request(method, url, json={}).status_code, 405, method)

    def test_a_failed_save_keeps_neither_text_nor_version(self):
        i = self.add(body_markdown="one")
        with mock.patch.object(resources, "update", side_effect=RuntimeError("disk")):
            self.assertEqual(self.patch(i, body_markdown="two").status_code, 500)
        self.assertEqual((self.get(i)["body_markdown"], self.texts(i)), ("one", []))

    def test_simultaneous_edits_keep_one_text(self):
        i = self.add(body_markdown="start")
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(lambda n: self.patch(i, body_markdown=f"t{n}", revision=1).status_code, range(4)))
        self.assertEqual(sorted(codes), [200, 409, 409, 409])
        self.assertEqual(self.texts(i), [self.get(i)["body_markdown"], "start"])

    def test_the_original_of_an_imported_guide_is_kept(self):
        archive = base64.b64encode(fx.build_archive()).decode()
        digest = self.ok(self.c.post("/api/v1/imports/preview", json={"archive": archive}))["digest"]
        p = self.ok(self.c.post("/api/v1/imports/commit", json={"archive": archive, "digest": digest}), 201)["id"]
        self.url = f"/api/v1/projects/{p}"
        guide = self.get(self.listed()[0]["id"])
        self.ok(self.patch(guide["id"], body_markdown="Rewritten"))
        self.assertEqual(self.texts(guide["id"]), ["Rewritten", guide["body_markdown"]])
        self.assertEqual(self.get(guide["id"])["filename"], guide["filename"])


class SearchTests(ResourceCase):
    def test_search_covers_the_text_fields_and_tags_in_any_case(self):
        self.add("ÉCRAN", body_markdown="Über 50% _done_", tags=["Märkte"], source_url="https://example.com/abc")
        self.add("other")
        for q in ("écran", "ÜBER", "50%", "_done_", "märk", "com/ABC"):
            self.assertEqual(self.titles(q=q), ["ÉCRAN"], q)
        for q in ("%%", '["', self.p):
            self.assertEqual(self.titles(q=q), [], q)

    def test_the_excerpt_is_the_line_that_matches(self):
        long = "a" * 500 + " needle " + "b" * 500
        self.add("Long", body_markdown=f"# Title\n{long}\nneedle again")
        self.add("Short", body_markdown="first\r\n  a Needle here  \r\n")
        self.add("Needle in the title only", body_markdown="nothing")
        a, b, c = (r["excerpt"] for r in self.listed(q="NEEDLE"))
        self.assertTrue(
            a.startswith("…") and a.endswith("…") and " needle " in a and len(a) <= resources.EXCERPT + 2, a
        )
        self.assertEqual((b, c), ("a Needle here", None))
        self.assertEqual([r["excerpt"] for r in self.listed()], [None] * 3)

    def test_lists_do_not_carry_the_text(self):
        self.add(body_markdown="long text")
        self.assertNotIn("body_markdown", self.listed()[0])

    def test_tags_are_counted_and_filter_in_any_case(self):
        self.add("a", tags=["Steam", "law"])
        self.add("b", tags=["steam"])
        gone = self.add("c", tags=["old"])
        self.ok(self.c.delete(f"{self.url}/resources/{gone}", params={"revision": 1}))
        found = self.ok(self.c.get(f"{self.url}/resource-tags"))["items"]
        self.assertEqual(found, [{"tag": "law", "count": 1}, {"tag": "Steam", "count": 2}])
        self.assertEqual((self.titles(tag="STEAM"), self.titles(tag="stea")), (["a", "b"], []))
        self.assertEqual(self.titles(tag="steam", q="law", limit=1), ["a"])

    def test_damaged_tags_do_not_stop_the_list(self):
        i = self.add(tags=["a"])
        for text in ("{", '{"a":1}', "[1,null]"):
            self.sql("UPDATE resources SET tags_json=? WHERE id=?", text, i)
            self.assertEqual((self.listed(q="store")[0]["tags"], self.get(i)["tags"]), ([], []), text)


class FileTests(ResourceCase):
    def test_attach_download_and_remove(self):
        i = self.add()
        f = self.ok(self.attach(i, "..\\notes Ü.html", b"<script>1</script>"), 201)["id"]
        row = self.get(i)["files"][0]
        self.assertEqual((row["id"], row["mime"], row["filename"]), (f, "text/plain", "notes Ü.html.txt"))
        self.assertEqual(self.listed()[0]["files"], [row])
        r = self.c.get(f"{self.url}/resource-files/{f}")
        self.assertEqual((r.status_code, r.content), (200, b"<script>1</script>"))
        self.assertEqual(r.headers["content-type"], "application/octet-stream")
        self.assertTrue(r.headers["content-disposition"].startswith("attachment;"))
        self.refused(self.attach(i, "a.txt", b"<script>1</script>"), "content")
        self.refused(self.attach(i, "a.exe", b"MZ\0\0"), "content")
        self.ok(self.c.delete(f"{self.url}/resource-files/{f}", params={"revision": 1}))
        self.assertEqual(self.get(i)["files"], [])
        self.assertEqual(self.c.get(f"{self.url}/resource-files/{f}").status_code, 404)

    def test_files_of_other_records_are_not_files_of_a_resource(self):
        a = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Tiles"}), 201)["id"]
        body = {"filename": "l.txt", "content": base64.b64encode(NOTE).decode()}
        e = self.ok(self.c.post(f"{self.url}/assets/{a}/evidence", json=body), 201)["id"]
        self.assertEqual(self.c.get(f"{self.url}/resource-files/{e}").status_code, 404)
        self.assertEqual(self.c.delete(f"{self.url}/resource-files/{e}", params={"revision": 1}).status_code, 404)
        f = self.ok(self.attach(self.add()), 201)["id"]
        self.assertEqual(self.c.get(f"{self.url}/evidence/{f}").status_code, 404)

    def test_backup_and_restore_bring_text_versions_and_files_back(self):
        i = self.add(body_markdown=TEXT)
        self.ok(self.patch(i, body_markdown="two"))
        self.ok(self.attach(i), 201)
        before = (self.get(i), self.texts(i))
        made = self.ok(self.c.post("/api/v1/backups", json={}), 201)
        self.assertEqual((made["files"], made["missing_files"]), (1, 0))
        self.ok(self.patch(i, body_markdown="three"))
        for blob in (state.DATA / "attachments").rglob("*"):
            if blob.is_file():
                blob.unlink()
        found = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": made["filename"]}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": found["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual((self.get(i), self.texts(i)), before)
        f = before[0]["files"][0]["id"]
        self.assertEqual(self.c.get(f"{self.url}/resource-files/{f}").content, NOTE)


class IsolationTests(ResourceCase):
    def test_nothing_crosses_projects(self):
        other = f"/api/v1/projects/{self.project('Other')}"
        i = self.add("Mine", body_markdown="one", tags=["secret"])
        self.ok(self.patch(i, body_markdown="two"))
        v = self.all_items(f"{self.url}/resources/{i}/versions")[0]["id"]
        f = self.ok(self.attach(i), 201)["id"]
        second = self.add("Second", body_markdown="x")
        self.assertEqual(self.c.get(f"{self.url}/resources/{second}/versions/{v}").status_code, 404)
        paths = [f"resources/{i}", f"resources/{i}/versions", f"resources/{i}/versions/{v}", f"resource-files/{f}"]
        for path in paths:
            self.assertEqual(self.c.get(f"{other}/{path}").status_code, 404, path)
        body = {"title": "x", "revision": 2}
        self.assertEqual(self.c.patch(f"{other}/resources/{i}", json=body).status_code, 404)
        for path in (paths[0], paths[3]):
            self.assertEqual(self.c.delete(f"{other}/{path}", params={"revision": 2}).status_code, 404, path)
        self.assertEqual(self.ok(self.c.get(f"{other}/resource-tags"))["items"], [])
        self.assertEqual(self.ok(self.c.get(f"{other}/resources", params={"q": "two"}))["items"], [])
        theirs = self.task(other.rsplit("/", 1)[1], title="Theirs")
        self.refused(self.patch(i, task_ids=[theirs]), "task_ids")

    def test_audit_names_the_archived_resource(self):
        i = self.add("Mistake")
        self.ok(self.c.delete(f"{self.url}/resources/{i}", params={"revision": 1}))
        action, detail = self.sql("SELECT action,detail_json FROM audit_events WHERE entity_id=?", i)[0]
        self.assertEqual((action, json.loads(detail)), ("resource.archived", {"title": "Mistake"}))
