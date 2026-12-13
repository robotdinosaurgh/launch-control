"""LC-09b (D-044): receipt files on expenses, and backups and restores that contain them."""

import base64
import hashlib
import json
import shutil
import sqlite3
import zipfile
from contextlib import closing
from unittest import mock

from support import AppTestCase
from launch_control import migrations, repository, state
from launch_control.services import backups as backup_svc
from launch_control.services import attachments, files, receipts

PDF = b"%PDF-1.7 synthetic receipt"
PNG = b"\x89PNG\r\n\x1a\nsynthetic picture"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ReceiptCase(AppTestCase):
    data_subdir = "data folder ü"

    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"
        self.e = self.expense()

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def expense(self, url=None):
        body = {"date": "2031-05-01", "category": "Art", "amount": "10", "currency": "USD"}
        return self.ok(self.c.post(f"{url or self.url}/expenses", json=body), 201)["id"]

    def post(self, data=PDF, filename="receipt.pdf", expense=None, url=None):
        body = {"filename": filename, "content": base64.b64encode(data).decode()}
        return self.c.post(f"{url or self.url}/expenses/{expense or self.e}/receipts", json=body)

    def add(self, *args, **more):
        return self.ok(self.post(*args, **more), 201)["id"]

    def listed(self):
        return self.ok(self.c.get(f"{self.url}/expenses/{self.e}"))["receipts"]

    def download(self, i):
        return self.c.get(f"{self.url}/receipts/{i}")

    def blobs(self):
        return sorted(f.name for f in (state.DATA / "blobs").glob("*"))


class ReceiptTests(ReceiptCase):
    def test_roundtrip(self):
        i = self.add(filename="Rechnung März.pdf")
        r = self.download(i)
        self.assertEqual((r.status_code, r.content), (200, PDF))
        self.assertEqual(r.headers["content-type"], "application/octet-stream")
        self.assertEqual(r.headers["x-content-type-options"], "nosniff")
        self.assertEqual(
            r.headers["content-disposition"],
            "attachment; filename=\"Rechnung M_rz.pdf\"; filename*=UTF-8''Rechnung%20M%C3%A4rz.pdf",
        )
        one = {"id": i, "filename": "Rechnung März.pdf", "mime": "application/pdf", "size_bytes": len(PDF)}
        self.assertEqual(self.listed(), [{**one, "revision": 1}])
        self.assertEqual(self.ok(self.c.get(f"{self.url}/expenses"))["items"][0]["receipts"], self.listed())
        self.assertEqual(self.blobs(), [sha(PDF)])

    def test_the_content_decides_what_a_file_is(self):
        for data in (b"<html><script>alert(1)</script>", b"<svg xmlns='x'/>", b"MZ\x90\x00", b"PK\x03\x04", b"text"):
            with self.subTest(data=data):
                self.assertEqual(self.post(data, "receipt.pdf").status_code, 422)
        self.assertFalse((state.DATA / "blobs").exists(), "a refused file is not stored")
        for name, shown in (
            ("invoice.exe", "invoice.exe.pdf"),
            ("..\\..\\evil/../x.PDF", "x.PDF"),
            ('a"b\r\nSet-Cookie: x.pdf', "a_b__Set-Cookie_ x.pdf"),
            ("...", "receipt.pdf"),
            ("x" * 400 + ".pdf", "x" * 150 + ".pdf"),
        ):
            with self.subTest(name=name):
                self.assertEqual(attachments.safe_name(name, "application/pdf", "receipt"), shown)

    def test_size_and_encoding_limits(self):
        url = f"{self.url}/expenses/{self.e}/receipts"
        for content in ("%%%", "YQ", "", "é"):
            self.assertEqual(self.c.post(url, json={"filename": "a.pdf", "content": content}).status_code, 422)
        with mock.patch.object(files, "MAX_FILE", 100):
            self.assertIn("too large", self.post(PDF + b"x" * 100).json()["message"])
            self.add(PDF.ljust(100))
        with mock.patch.object(receipts, "MAX_RECEIPTS", 1):
            self.assertIn("At most 1", self.post(PNG).json()["message"])

    def test_the_largest_allowed_file_fits_in_a_request(self):
        i = self.add(PDF.ljust(files.MAX_FILE))
        self.assertEqual(len(self.download(i).content), files.MAX_FILE)

    def test_the_same_file_is_stored_once(self):
        self.add()
        self.assertIn("already attached", self.post().json()["message"])
        self.add(expense=self.expense())
        self.assertEqual(self.blobs(), [sha(PDF)])

    def test_remove_keeps_the_file(self):
        i = self.add()
        url = f"{self.url}/receipts/{i}"
        self.assertEqual(self.c.delete(url, params={"revision": 2}).status_code, 409)
        self.ok(self.c.delete(url, params={"revision": 1}))
        self.assertEqual(self.c.delete(url, params={"revision": 2}).status_code, 404)
        self.assertEqual((self.listed(), self.download(i).status_code), ([], 404))
        self.assertEqual(self.blobs(), [sha(PDF)])
        self.add()  # it can be attached again

    def test_projects_never_mix(self):
        i = self.add()
        other = f"/api/v1/projects/{self.project('Other')}"
        self.assertEqual(self.c.get(f"{other}/receipts/{i}").status_code, 404)
        self.assertEqual(self.c.delete(f"{other}/receipts/{i}", params={"revision": 1}).status_code, 404)
        self.assertEqual(self.post(PNG, url=other).status_code, 404)
        self.assertEqual(self.post(PNG, expense="nope").status_code, 404)
        self.ok(self.c.delete(f"{self.url}/expenses/{self.e}", params={"revision": 1}))
        self.assertEqual(self.post(PNG).status_code, 404, "an archived expense takes no receipts")

    def test_a_missing_or_changed_file_is_never_sent(self):
        i = self.add()
        path = files.blob_path(sha(PDF))
        path.write_bytes(PDF + b"!")
        self.assertEqual(self.download(i).status_code, 409)
        path.unlink()
        self.assertEqual(self.download(i).status_code, 409)
        self.add(expense=self.expense())  # the same file again repairs it
        self.assertEqual(self.download(i).content, PDF)

    def test_a_failed_write_leaves_nothing(self):
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            self.assertEqual(self.post().status_code, 500)
        self.assertEqual((self.listed(), self.blobs()), ([], []))
        left = files.blob_path(sha(PDF)).with_name("x.partial")
        left.write_bytes(b"half")  # as after a crash
        backup_svc.init()
        self.assertFalse(left.exists())

    def test_the_export_says_which_files_it_does_not_hold(self):
        self.assertEqual(self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["files_not_included"], [])
        self.add()
        self.assertEqual(self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["files_not_included"], [sha(PDF)])


class BackupTests(ReceiptCase):
    def backup(self):
        return self.ok(self.c.post("/api/v1/backups", json={}), 201)

    def folder(self):
        return state.DATA / "backups"

    def preview(self, name):
        return self.c.post("/api/v1/restore/preview", json={"filename": name})

    def restore(self, name):
        rid = self.ok(self.preview(name))["restore_id"]
        return self.c.post("/api/v1/restore/commit", json={"restore_id": rid, "confirm": "RESTORE"})

    def lose_files(self):
        shutil.rmtree(state.DATA / "blobs")

    def test_without_receipts_a_backup_stays_one_database_file(self):
        made = self.backup()
        self.assertRegex(made["filename"], r"\.sqlite$")
        self.assertEqual((made["files"], made["missing_files"]), (0, 0))

    def test_a_backup_brings_the_files_back_on_an_empty_computer(self):
        i = self.add()
        removed = self.add(PNG, "photo.png")
        self.ok(self.c.delete(f"{self.url}/receipts/{removed}", params={"revision": 1}))
        made = self.backup()
        self.assertRegex(made["filename"], r"^manual-\d{8}-\d{6}-[0-9a-f]{8}\.zip$")
        self.assertEqual((made["files"], made["missing_files"]), (2, 0), "also those of removed receipts")
        self.assertEqual([f.name for f in self.folder().iterdir()], [made["filename"]], "no partial files")
        self.assertIn(made["filename"], [b["filename"] for b in self.ok(self.c.get("/api/v1/backups"))["items"]])
        self.lose_files()
        self.ok(self.c.delete(f"{self.url}/expenses/{self.e}", params={"revision": 1}))
        seen = self.ok(self.preview(made["filename"]))
        self.assertEqual((seen["files"], seen["missing_files"]), (2, 0))
        self.assertFalse((state.DATA / "blobs").exists(), "a preview adds nothing")
        rollback = self.ok(self.restore(made["filename"]))["rollback_backup"]
        self.assertEqual(self.download(i).content, PDF)
        self.assertEqual(self.blobs(), sorted([sha(PDF), sha(PNG)]))
        self.assertEqual(list((state.DATA / "restore-staging").iterdir()), [])
        self.assertTrue(rollback.endswith(".zip"))

    def test_an_extracted_backup_is_a_working_data_folder(self):
        i = self.add()
        name = self.backup()["filename"]
        with zipfile.ZipFile(self.folder() / name) as z:
            z.extractall(state.DATA.parent / "copy")
        with mock.patch.object(state, "DATA", state.DATA.parent / "copy"):
            backup_svc.init()
            self.assertEqual(self.download(i).content, PDF)

    def test_a_missing_file_does_not_stop_the_backup_and_is_reported(self):
        self.add()
        self.add(PNG, "photo.png")
        files.blob_path(sha(PNG)).write_bytes(b"damaged")
        made = self.backup()
        self.assertEqual((made["files"], made["missing_files"]), (1, 1))
        seen = self.ok(self.preview(made["filename"]))
        self.assertEqual((seen["files"], seen["missing_files"]), (2, 1))
        self.add(PNG, "photo.png", expense=self.expense())  # the current data has it now
        self.assertEqual(self.ok(self.preview(made["filename"]))["missing_files"], 0)

    def test_every_kind_of_backup_has_the_files(self):
        self.add()
        with mock.patch.object(state, "DAILY_BACKUPS", True), mock.patch.object(backup_svc, "_daily_checked", None):
            self.assertTrue(backup_svc.daily_backup().endswith(".zip"))
        with closing(sqlite3.connect(state.DATA / "workspace.sqlite")) as c:
            name = migrations.pre_migration_backup(c, c.execute("PRAGMA user_version").fetchone()[0], 99)
        self.assertRegex(name, r"^pre-migration-v\d+-to-v99-.*\.zip$")
        self.assertEqual(files.contents(self.folder() / name), {"files": 1, "missing_files": 0})
        self.assertEqual(len(self.ok(self.c.get("/api/v1/backups"))["items"]), 2)

    def test_a_failed_pack_leaves_no_backup(self):
        self.add()
        with mock.patch.object(zipfile.ZipFile, "testzip", return_value="blobs/x"):
            self.assertEqual(self.c.post("/api/v1/backups", json={}).status_code, 500)
        self.assertEqual(list(self.folder().iterdir()), [])

    def rebuilt(self, change, names=None):
        """The backup with its entries passed through `change`, under a new valid name."""
        source = self.folder() / self.backup()["filename"]
        with zipfile.ZipFile(source) as z:
            entries = {n: z.read(n) for n in z.namelist()}
        manifest = json.loads(entries["manifest.json"])
        extra = change(entries, manifest) or []
        if "manifest.json" in entries:
            entries["manifest.json"] = json.dumps(manifest).encode()
        target = self.folder() / "manual-20260101-000000-deadbeef.zip"
        with zipfile.ZipFile(target, "w") as z:
            for n, data in [*entries.items(), *extra]:
                z.writestr(n, data)
        return target.name

    def test_changed_backups_are_refused(self):
        self.add()
        blob = files.BLOBS + sha(PDF)

        def both(entries, manifest, name):
            entries[name] = b"x"
            manifest["files"].append({"path": name, "sha256": sha(b"x"), "size": 1})

        def set_size(size):
            return lambda e, m: m["files"][0].update(size=size)

        changes = {
            "changed file": lambda e, m: e.update({blob: PDF[:-1] + b"!"}),
            "file removed": lambda e, m: e.pop(blob) and None,
            "unlisted file": lambda e, m: e.update({"extra": b"x"}),
            "path outside": lambda e, m: both(e, m, "../../evil"),
            "wrong name": lambda e, m: both(e, m, "blobs/" + "0" * 64),
            "no manifest": lambda e, m: e.pop("manifest.json") and None,
            "no database": lambda e, m: (e.pop("workspace.sqlite"), m["files"].pop(0)) and None,
            "larger than listed": set_size(10),
            "smaller than listed": set_size(10**7),
            "negative size": set_size(-1),
            "too large for the disk": set_size(10**18),
            "newer version": lambda e, m: m.update(version=2),
            "other format": lambda e, m: m.update(format="x"),
            "manifest of another shape": lambda e, m: m.update(files=3),
        }
        before = self.ok(self.c.get(f"{self.url}/expenses"))
        for what, change in changes.items():
            with self.subTest(what=what):
                r = self.preview(self.rebuilt(change))
                self.assertEqual(r.status_code, 422, r.text)
                self.assertEqual(list((state.DATA / "restore-staging").iterdir()), [])
        for junk in (b"", b"x" * 5000, b"PK\x05\x06" + b"\0" * 18):
            name = "manual-20260102-000000-deadbeef.zip"
            (self.folder() / name).write_bytes(junk)
            self.assertEqual(self.preview(name).status_code, 422)
        self.assertEqual(self.ok(self.c.get(f"{self.url}/expenses")), before)
        self.assertEqual(self.blobs(), [sha(PDF)])
        self.assertEqual(self.ok(self.preview(self.rebuilt(lambda e, m: None)))["files"], 1, "unchanged is accepted")

    def test_a_repeated_entry_is_refused(self):
        self.add()
        with self.assertWarns(UserWarning):
            name = self.rebuilt(lambda e, m: [("workspace.sqlite", b"other")])
        self.assertEqual(self.preview(name).status_code, 422)

    def test_if_the_files_cannot_be_restored_nothing_changes(self):
        self.add()
        name = self.backup()["filename"]
        later = self.expense()
        self.lose_files()
        with mock.patch.object(files, "store", side_effect=OSError("disk full")):
            r = self.restore(name)
        self.assertEqual(r.status_code, 500)
        self.assertIn("nothing was changed", r.json()["message"])
        self.assertEqual(self.c.get(f"{self.url}/expenses/{later}").status_code, 200)

    def test_a_rollback_backup_with_files_can_be_put_back(self):
        self.add()
        rollback = backup_svc.write_backup("pre-restore")
        with repository.db() as c:
            c.execute("UPDATE expenses SET vendor='changed'")
        with closing(sqlite3.connect(state.DATA / "workspace.sqlite")) as live:
            backup_svc.put_back(live, rollback)
        self.assertIsNone(self.ok(self.c.get(f"{self.url}/expenses/{self.e}"))["vendor"])
        self.assertEqual(list(backup_svc.staging_dir().iterdir()), [])

    def test_restoring_an_older_backup_keeps_newer_files(self):
        old = self.backup()["filename"]
        i = self.add()
        rollback = self.ok(self.restore(old))["rollback_backup"]
        self.assertEqual((self.listed(), self.blobs()), ([], [sha(PDF)]))
        self.ok(self.restore(rollback))
        self.assertEqual(self.download(i).content, PDF)
