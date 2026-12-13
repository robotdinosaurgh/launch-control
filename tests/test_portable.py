"""LC-17 (D-066): the project file. A full round trip, separate copies, older and newer files, damaged and hostile ones,
imports that stop halfway, and what must never be in a file. Synthetic data only."""

import base64
import contextlib
import copy
import hashlib
import io
import json
import pathlib
import random
import sqlite3
import subprocess
import sys
import tempfile
import threading
import zipfile
from unittest import mock

from fixtures import full_project as full
from fixtures import synthetic_phase1 as fx
from support import AppTestCase
from launch_control import migrations, repository, state
from launch_control.services import backups, files, portable, portable_rules, projects, uploads

ROOT = pathlib.Path(__file__).resolve().parents[1]
JOINS = ("task_dependencies", "feedback_themes")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(raw):
    """(manifest, data, {blob hash: bytes}) of a project file."""
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries = {n: z.read(n) for n in z.namelist()}
    blobs = {n.removeprefix("blobs/"): v for n, v in entries.items() if n.startswith("blobs/")}
    return json.loads(entries["manifest.json"]), json.loads(entries["data.json"]), blobs


def pack(manifest, data, blobs, *, extra=(), relist=True, raw=None):
    """A project file with a list that fits what is in it, so only the change under test is wrong."""
    raw = raw if raw is not None else json.dumps(data).encode("utf-8")
    if relist:
        found = [{"path": "data.json", "sha256": sha(raw), "size": len(raw)}]
        found += [{"path": f"blobs/{s}", "sha256": s, "size": len(b)} for s, b in blobs.items()]
        manifest = {**manifest, "files": found}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("data.json", raw)
        for s, b in blobs.items():
            z.writestr(f"blobs/{s}", b)
        for name, content in extra:
            z.writestr(name, content)
        z.writestr("manifest.json", json.dumps(manifest))
    return out.getvalue()


class PortableCase(AppTestCase):
    data_subdir = "data folder ü"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def export(self, p, **params):
        r = self.c.get(f"/api/v1/exports/{p}/file", params=params)
        self.assertEqual(r.status_code, 200, r.text[:500])
        return r.content

    def upload(self, raw, part=None):
        x = self.ok(self.c.post("/api/v1/project-imports", json={"size": len(raw)}), 201)
        step = part or x["part_size"]
        for at in range(0, len(raw), step):
            body = {"offset": at, "content": base64.b64encode(raw[at : at + step]).decode()}
            self.ok(self.c.post(f"/api/v1/project-imports/{x['upload_id']}/parts", json=body))
        return x["upload_id"]

    def check(self, raw):
        """(upload ID, answer of the preview)."""
        u = self.upload(raw)
        return u, self.c.post(f"/api/v1/project-imports/{u}/preview", json={})

    def commit(self, u, digest, **body):
        return self.c.post(f"/api/v1/project-imports/{u}/commit", json={"digest": digest, **body})

    def bring(self, raw, **body):
        u, r = self.check(raw)
        return self.ok(self.commit(u, self.ok(r)["digest"], **body), 201)

    def refused(self, raw, *words, status=422):
        """The file is refused with these words, and nothing was written."""
        before = self.dump()
        _, r = self.check(raw)
        self.assertEqual(r.status_code, status, r.text)
        for w in words:
            self.assertIn(w, r.json()["message"])
        self.assertEqual(self.dump(), before)
        return r.json()["message"]

    def dump(self):
        with repository.db() as c:
            return list(c.iterdump())

    def stored(self, p):
        with repository.db() as c:
            return projects.read_project(c, p)

    @contextlib.contextmanager
    def other_computer(self):
        """A fresh, empty data folder."""
        here = state.DATA
        with tempfile.TemporaryDirectory() as tmp:
            state.DATA = pathlib.Path(tmp) / "other folder é"
            try:
                backups.init()
                yield
            finally:
                state.DATA = here


class FullCase(PortableCase):
    """With one project that has rows in every table. It is made once, as a file."""

    @classmethod
    def setUpClass(cls):
        maker = PortableCase("dump")
        maker.setUp()
        try:
            cls.p = full.build(maker.c)
            cls.raw = maker.export(cls.p)
            cls.before = maker.stored(cls.p)
            cls.pages = full.lists(maker.c, cls.p)
        finally:
            maker.doCleanups()
        cls.manifest, cls.data, cls.blobs = unpack(cls.raw)

    def changed(self, change):
        data = copy.deepcopy(self.data)
        change(data["tables"], data)
        return pack(self.manifest, data, self.blobs)


class RoundtripTests(FullCase):
    def test_the_project_has_rows_in_every_table(self):
        self.assertEqual([t for t, found in self.data["tables"].items() if not found], [])
        self.assertEqual(set(self.data["tables"]) | {"projects"}, set(portable_rules.RULES))

    def test_a_fresh_installation_gets_exactly_the_same_project(self):
        u, r = self.check(self.raw)
        v = self.ok(r)
        self.assertEqual(
            (v["name"], v["exists"], v["new_ids"], v["upgraded_from"]), ("Example Game", None, False, None)
        )
        self.assertEqual((v["files"], v["missing_files"], v["timer_running"]), (3, 0, True))
        self.assertEqual(v["counts"]["tasks"], len(self.data["tables"]["tasks"]))
        self.assertEqual(self.db_count("projects"), 0, "a preview writes nothing")
        done = self.ok(self.commit(u, v["digest"]), 201)
        self.assertEqual((done["id"], done["new_ids"]), (self.p, False))
        project, tables = self.stored(self.p)
        was, rows = self.before
        self.assertEqual(project, was)
        added = tables["audit_events"].pop()
        self.assertEqual(
            (added["action"], json.loads(added["detail_json"])["copy_of"]), ("project.file_imported", None)
        )
        self.assertEqual(rows["assets"][0]["path_hint"], full.PATH)
        self.assertEqual(tables["assets"][0].pop("path_hint"), "(folder not exported) hero sprite.png")
        wanted = {**rows, "assets": [{k: v for k, v in rows["assets"][0].items() if k != "path_hint"}]}
        for t in wanted:
            self.assertEqual(tables[t], wanted[t], t)

        pages = full.lists(self.c, self.p)
        for path, page in self.pages.items():
            if path.startswith("/assets"):
                self.assertIn(
                    "(folder not exported) hero sprite.png" if path == "/assets" else "", json.dumps(pages[path])
                )
            elif not path.startswith(("/time", "/reviews/")):  # these count until now
                self.assertEqual(pages[path], page, path)
        receipt = pages["/expenses"]["items"]
        receipt = next(f for e in receipt for f in e["receipts"])
        r = self.c.get(f"/api/v1/projects/{self.p}/receipts/{receipt['id']}")
        self.assertEqual((r.status_code, r.content), (200, full.PDF))
        self.assertRegex(done["backup"], r"^pre-import-")

    def test_a_second_round_gives_the_same_file(self):
        self.bring(self.raw)
        _, data, blobs = unpack(self.export(self.p))
        data["tables"]["audit_events"].pop()
        self.assertEqual(data, self.data)
        self.assertEqual(blobs, self.blobs)

    def test_a_project_that_is_here_is_never_replaced_or_merged(self):
        self.bring(self.raw)
        self.c.patch(
            f"/api/v1/projects/{self.p}", json={"name": "Changed here", "revision": self.before[0]["revision"]}
        )
        before = self.dump()
        u, r = self.check(self.raw)
        v = self.ok(r)
        self.assertEqual((v["exists"], v["new_ids"]), ({"name": "Changed here", "archived": False}, True))
        self.assertEqual(self.commit(u, v["digest"]).status_code, 409)
        self.assertEqual(self.dump(), before)

        done = self.ok(self.commit(u, v["digest"], as_copy=True, name="  Second copy "), 201)
        self.assertNotEqual(done["id"], self.p)
        names = [x["name"] for x in self.all_items("/api/v1/projects")]
        self.assertEqual(names, ["Changed here", "Second copy"])
        self.assertEqual([x for x in self.dump() if x in set(before)], before, "nothing that was here changed")

    def test_a_copy_names_only_itself(self):
        self.bring(self.raw)
        old = self.stored(self.p)
        p = self.bring(self.raw, as_copy=True)["id"]
        project, tables = self.stored(p)
        self.assertEqual({r["project_id"] for found in tables.values() for r in found}, {p})
        known = {r["id"] for found in old[1].values() for r in found if "id" in r} | {self.p}
        here = {r["id"] for found in tables.values() for r in found if "id" in r} | {p}
        self.assertFalse(known & here)
        added = json.loads(tables["audit_events"].pop()["detail_json"])
        old[1]["audit_events"].pop()  # each has its own entry about the import
        self.assertEqual(added["copy_of"], self.p)
        text = json.dumps([project, tables])
        self.assertEqual([i for i in known if i in text], [])
        # The same in every other respect.
        first, second = full.lists(self.c, self.p), full.lists(self.c, p)
        self.assertEqual(list(first), [*self.pages])
        ids = dict(zip(*([r["id"] for t, found in x.items() for r in found if "id" in r] for x in (old[1], tables))))
        ids[self.p] = p
        for path, page in first.items():
            same = path
            text = json.dumps(page)
            for a, b in ids.items():
                same, text = same.replace(a, b), text.replace(a, b)
            if not path.startswith("/time"):
                self.assertEqual(second[same], json.loads(text), path)

    def test_an_id_in_use_elsewhere_gives_new_ones(self):
        def same_task(tables, data):
            data["projects"][0]["id"] = other
            for found in tables.values():
                for r in found:
                    r["project_id"] = other

        other = repository.uid()
        self.bring(self.raw)
        raw = self.changed(same_task)
        manifest, data, blobs = unpack(raw)
        u, r = self.check(pack({**manifest, "project_ids": [other]}, data, blobs))
        v = self.ok(r)
        self.assertEqual((v["exists"], v["new_ids"]), (None, True))
        before = self.stored(self.p)
        done = self.ok(self.commit(u, v["digest"]), 201)
        self.assertNotIn(done["id"], (self.p, other))
        self.assertEqual(self.stored(self.p), before)

    def test_an_archived_project_stays_archived(self):
        self.bring(self.raw)
        revision = self.c.get(f"/api/v1/projects/{self.p}").json()["revision"]
        self.ok(self.c.post(f"/api/v1/projects/{self.p}/archive", json={"revision": revision}))
        raw = self.export(self.p)
        with self.other_computer():
            u, r = self.check(raw)
            v = self.ok(r)
            self.assertTrue(v["archived"])
            self.assertTrue(self.ok(self.commit(u, v["digest"]), 201)["archived"])
            self.assertEqual(self.c.get("/api/v1/projects").json()["items"], [])
        v = self.ok(self.check(raw)[1])
        self.assertEqual(v["exists"], {"name": "Example Game", "archived": True})

    def test_an_imported_project_can_be_worked_on_and_restored(self):
        self.bring(self.raw)
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        child = next(t for t in self.data["tables"]["tasks"] if t["title"] == "Child")
        self.ok(self.patch_task(self.p, child["id"], title="Renamed", revision=child["revision"]))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.assertEqual((v["files"], v["missing_files"]), (3, 0))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual(self.get_task(self.p, child["id"])["title"], "Child")

    def test_nothing_the_rules_let_through_breaks_a_page(self):
        """Every column that may be empty is empty, as far as the rules allow it."""
        with repository.db() as c:
            empty = {
                t: [x[1] for x in c.execute(f"PRAGMA table_info({t})") if not x[3] and not x[5]]
                for t in portable_rules.RULES
            }
        data = copy.deepcopy(self.data)
        for t, columns in empty.items():
            found = data["projects"] if t == "projects" else data["tables"][t]
            for column in columns:
                if portable_rules.RULES[t][column].needed:
                    continue
                kept = [r[column] for r in found]
                for r in found:
                    r[column] = None
                try:
                    portable_rules.check(data["projects"][0], data["tables"])
                except portable_rules.Invalid:
                    for r, v in zip(found, kept):
                        r[column] = v
        raw = pack(self.manifest, data, self.blobs)
        self.bring(raw)
        full.lists(self.c, self.p)


class FileTests(FullCase):
    def test_only_what_belongs_in_it(self):
        self.assertEqual(list(self.manifest)[:4], ["format", "version", "exported_at", "project_ids"])
        self.assertEqual((self.manifest["format"], self.manifest["version"]), ("launch-control", 2))
        self.assertEqual((self.manifest["project_ids"], self.manifest["includes_attachments"]), ([self.p], True))
        self.assertEqual((self.data["schema_version"], self.data["database_version"]), (2, 7))
        self.assertEqual(sorted(self.blobs.values()), sorted([full.PDF, full.PNG, full.NOTE]))

    def test_no_secret_folder_or_other_project(self):
        self.bring(self.raw)
        other = self.project("Somebody else's secret")
        self.task(other, title="Not in this file")
        with zipfile.ZipFile(io.BytesIO(self.export(self.p))) as z:
            text = b"\n".join(z.read(n) for n in z.namelist()).decode("utf-8", "replace")
        for secret in (
            state.TOKEN, state.SESSION, state.CSRF, str(state.DATA), state.DATA.name, "synthetic-person", "Game art",
            other, "Somebody else", "Not in this file",
        ):  # fmt: skip
            self.assertNotIn(json.dumps(secret)[1:-1], text)

    def test_folders_of_this_computer_are_left_out(self):
        gone = portable.UNRESOLVED
        for hint, wanted in [
            (None, None),
            ("", ""),
            ("Art/hero.png", "Art/hero.png"),
            ("the blue drive, and/or the NAS", "the blue drive, and/or the NAS"),
            ("https://example.com/a/b", "https://example.com/a/b"),
            (r"D:\Art\hero.png", f"{gone} hero.png"),
            ("d:/Art/hero.png", f"{gone} hero.png"),
            (r"see C:\Users\Jane Doe\hero 2.png", f"see {gone} hero 2.png"),
            (r'"C:\Users\Jane\hero.png"', f'" {gone} hero.png'),
            (r"\\server\share\hero.png", f"{gone} hero.png"),
            ("/home/jane/hero.png", f"{gone} hero.png"),
            ("~/art/hero.png", f"{gone} hero.png"),
            ("file:///C:/Users/jane/hero.png", f"{gone} hero.png"),
            (r"C:\Users\jane", gone),
            ("/home/jane/", gone),
            ("C:\\", gone),
        ]:
            self.assertEqual(portable.without_folder(hint), wanted, hint)

    def test_without_attached_files(self):
        self.bring(self.raw)
        raw = self.export(self.p, with_files=False)
        manifest, _, blobs = unpack(raw)
        self.assertEqual((manifest["includes_attachments"], blobs), (False, {}))
        self.assertEqual(manifest["missing_files"], sorted(self.blobs))
        self.assertEqual(self.ok(self.check(raw)[1])["missing_files"], 0, "this computer has them")
        with self.other_computer():
            u, r = self.check(raw)
            v = self.ok(r)
            self.assertEqual((v["files"], v["missing_files"]), (0, 3))
            self.ok(self.commit(u, v["digest"]), 201)
            e = self.c.get(f"/api/v1/projects/{self.p}/expenses").json()["items"]
            i = next(f["id"] for x in e for f in x["receipts"])
            self.assertEqual(self.c.get(f"/api/v1/projects/{self.p}/receipts/{i}").status_code, 409)

    def test_a_missing_or_damaged_file_is_named_and_does_not_stop_an_export(self):
        self.bring(self.raw)
        files.blob_path(sha(full.PDF)).unlink()
        files.blob_path(sha(full.PNG)).write_bytes(b"changed")
        r = self.c.get(f"/api/v1/exports/{self.p}/file")
        self.assertEqual((r.headers["x-attached-files"], r.headers["x-missing-files"]), ("1", "2"))
        manifest, _, blobs = unpack(r.content)
        self.assertEqual(manifest["missing_files"], sorted([sha(full.PDF), sha(full.PNG)]))
        self.assertEqual(list(blobs), [sha(full.NOTE)])

    def test_file_name_unknown_project_and_session(self):
        p = self.project("Ünïcode / Game")
        r = self.c.get(f"/api/v1/exports/{p}/file")
        self.assertRegex(
            r.headers["content-disposition"],
            r'^attachment; filename="launch-control-unicode-game-\d{8}\.launchcontrol\.zip"$',
        )
        self.assertEqual(self.c.get("/api/v1/exports/nope/file").status_code, 404)
        self.assertEqual(self.c.get(f"/api/v1/exports/{p}/file", headers={"x-csrf": "wrong"}).status_code, 403)
        r = self.c.post("/api/v1/project-imports", json={"size": 1}, headers={"origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_a_project_that_could_not_be_imported_again_says_so(self):
        p = self.project()
        i = self.task(p, title="Damaged")
        with repository.db() as c:
            c.execute("UPDATE tasks SET due_date='soon' WHERE id=?", (i,))
        r = self.c.get(f"/api/v1/exports/{p}/file")
        self.assertEqual(r.status_code, 500)
        self.assertIn("tasks, entry 1: due_date is not a day", r.json()["message"])
        self.assertIn("use a backup", r.json()["message"])

    def test_limits_of_an_export(self):
        self.bring(self.raw)
        with mock.patch.object(portable, "MAX_DATA", 100):
            r = self.c.get(f"/api/v1/exports/{self.p}/file")
            self.assertEqual((r.status_code, "Use a backup" in r.json()["message"]), (413, True))
        with mock.patch.object(portable, "MAX_ARCHIVE", 10_000):
            r = self.c.get(f"/api/v1/exports/{self.p}/file")
            self.assertEqual((r.status_code, "Leave them out" in r.json()["message"]), (413, True))

    def test_every_column_has_a_rule(self):
        with repository.db() as c:
            tables = ["projects", *projects.project_tables(c)]
            for t in tables:
                columns = {r[1] for r in c.execute(f"PRAGMA table_info({t})")}
                self.assertEqual(columns, set(portable_rules.RULES[t]), t)
        self.assertEqual(set(tables), set(portable_rules.RULES))


class VersionTests(PortableCase):
    def made_with(self, version, fill):
        """A project file as a Launch Control with this database version would have made it."""
        with contextlib.closing(sqlite3.connect(":memory:")) as c:
            c.row_factory = sqlite3.Row
            for step in migrations.load_migrations()[:version]:
                for sql in step.statements:
                    c.execute(sql)
            p = repository.uid()
            c.execute("INSERT INTO projects (id,name) VALUES (?,'Older')", (p,))
            fill(c, p)
            project, tables = projects.read_project(c, p)
        data = {"schema_version": 2, "database_version": version, "projects": [project], "tables": tables}
        manifest = {
            "format": "launch-control",
            "version": 2,
            "exported_at": "2026-12-01T10:00:00Z",
            "project_ids": [p],
            "includes_attachments": True,
            "missing_files": [],
        }
        return p, pack(manifest, data, {})

    def test_every_older_version_is_upgraded(self):
        for version in range(1, 7):
            with self.subTest(version=version):

                def fill(c, p):
                    c.execute("UPDATE projects SET actual_release_date='2031-06-01'")
                    c.execute("INSERT INTO tasks (id,project_id,title) VALUES (?,?,'Kept')", (repository.uid(), p))

                p, raw = self.made_with(version, fill)
                u, r = self.check(raw)
                v = self.ok(r)
                self.assertEqual(v["upgraded_from"], version)
                self.ok(self.commit(u, v["digest"]), 201)
                x = self.c.get(f"/api/v1/projects/{p}").json()
                # As for a workspace of that version (D-062).
                self.assertEqual((x["planned_release_date"], x["actual_release_date"]), ("2031-06-01", None))
                self.assertEqual([t["title"] for t in self.detail(p)["tasks"]], ["Kept"])

    def test_columns_must_be_those_of_the_version(self):
        _, raw = self.made_with(1, lambda c, p: None)
        manifest, data, _ = unpack(raw)
        self.refused(pack(manifest, {**data, "database_version": 7}, {}), "projects does not have the fields")

    def test_newer_files_are_refused(self):
        _, raw = self.made_with(7, lambda c, p: None)
        manifest, data, _ = unpack(raw)
        newer = pack({**manifest, "version": 3}, data, {})
        self.assertNotIn("damaged", self.refused(newer, "newer Launch Control"))
        newer = pack(manifest, {**data, "database_version": 8}, {})
        self.assertNotIn("damaged", self.refused(newer, "newer Launch Control", "v8", "v7"))
        for version in (1, "2", None, 2.5, True):
            self.refused(pack({**manifest, "version": version}, data, {}), "not supported")
        for version in (0, -1, "7", None, True):
            self.refused(pack(manifest, {**data, "database_version": version}, {}), "which version")

    def test_other_files_get_a_hint(self):
        self.refused(fx.build_archive(), "Import Phase I ZIP")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("manifest.json", json.dumps({"format": "launch-control-backup", "version": 1}))
        self.refused(out.getvalue(), "backup of a whole workspace")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("photo.png", b"x")
        self.refused(out.getvalue(), "not a Launch Control project file")
        for raw in (b"not a ZIP", b"PK\x03\x04", b"\0" * 100):
            self.refused(raw, "not a readable ZIP")


class DamagedFileTests(FullCase):
    def test_a_file_that_was_cut_off(self):
        for part in (0.1, 0.5, 0.9, 0.999):
            self.refused(self.raw[: int(len(self.raw) * part)], "not a readable ZIP")

    def test_changed_bytes_are_found_or_do_not_matter(self):
        """One byte at a time, anywhere. Some bytes of a ZIP, such as the time of an entry, say nothing."""
        before, rnd, found = self.dump(), random.Random(17), 0
        good = portable.read(io.BytesIO(self.raw))
        for _ in range(400):
            at = rnd.randrange(len(self.raw))
            raw = bytearray(self.raw)
            raw[at] ^= 1 << rnd.randrange(8)
            try:
                a = portable.read(io.BytesIO(bytes(raw)))
            except portable.ApiError as e:
                self.assertEqual(e.status, 422, e.message)
                found += 1
            else:
                self.assertEqual((a.project, a.tables, a.blobs), (good.project, good.tables, good.blobs), at)
        self.assertGreater(found, 350)
        self.assertEqual(self.dump(), before)

    def test_entries_that_do_not_belong(self):
        for name in (
            "../evil.txt", "../../blobs/" + "0" * 64, "/etc/evil", "C:\\evil.exe", "C:/evil.exe", "blobs/../evil",
            "blobs/evil.exe", "data.json/evil", "resources/a.md", "blobs/" + "a" * 64, "blobs/", "evil\\..\\x",
        ):  # fmt: skip
            with self.subTest(name=name):
                self.refused(pack(self.manifest, self.data, self.blobs, extra=[(name, b"evil")]), "does not belong")
        outside = {p.name for p in state.DATA.parent.iterdir()}
        self.assertEqual(outside, {state.DATA.name})

    def test_listed_paths_that_do_not_belong(self):
        for path in ("../evil.txt", "C:\\evil", "blobs/../x", "blobs/" + "b" * 64):
            manifest = copy.deepcopy(self.manifest)
            manifest["files"].append({"path": path, "sha256": "a" * 64, "size": 4})
            raw = pack(
                manifest, self.data, self.blobs, relist=False, raw=self.original("data.json"), extra=[(path, b"evil")]
            )
            self.refused(raw, "does not belong")

    def original(self, name):
        with zipfile.ZipFile(io.BytesIO(self.raw)) as z:
            return z.read(name)

    def test_links_passwords_and_repeated_entries(self):
        link = zipfile.ZipInfo("blobs/" + "a" * 64)
        link.external_attr = 0o120777 << 16
        self.refused(pack(self.manifest, self.data, self.blobs, extra=[(link, b"/etc/passwd")]), "not packed")
        with self.assertWarns(UserWarning):
            twice = pack(self.manifest, self.data, self.blobs, extra=[("data.json", b"{}")])
        self.refused(twice, "twice")
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_LZMA) as z:
            z.writestr("manifest.json", b"{}")
        self.refused(packed.getvalue(), "not packed")

    def test_bombs_are_not_unpacked(self):
        huge = b"0" * 30_000_000
        listed = [{"path": "data.json", "sha256": sha(huge), "size": 1_000}]
        raw = pack({**self.manifest, "files": listed}, None, {}, relist=False, raw=huge)
        self.assertLess(len(raw), 100_000)
        self.refused(raw, "does not match its checksum")
        for size in (portable.MAX_DATA + 1, 10**15, -1):
            listed = [{"path": "data.json", "sha256": sha(huge), "size": size}]
            self.refused(pack({**self.manifest, "files": listed}, None, {}, relist=False, raw=huge), "too large")
        with mock.patch.object(portable, "MAX_TOTAL", 1_000):
            self.refused(self.raw, "too large when unpacked")
        with mock.patch.object(portable, "MAX_ENTRIES", 3):
            self.refused(self.raw, "too many entries")

    def test_lists_that_do_not_fit(self):
        good = self.manifest
        raw = self.original("data.json")
        cases = [
            ({**good, "files": good["files"][:-1]}, "does not belong"),
            ({**good, "files": [x for x in good["files"] if x["path"] != "data.json"]}, "does not belong"),
            ({**good, "files": [*good["files"], good["files"][0]]}, "not valid"),
            ({**good, "files": [{**good["files"][0], "sha256": "0" * 64}, *good["files"][1:]]}, "checksum"),
            ({**good, "files": None}, "not valid"),
            ({**good, "files": [{"path": ["x"]}]}, "not valid"),
            ({**good, "exported_at": "yesterday"}, "not valid"),
            ({**good, "missing_files": ["../x"]}, "not valid"),
            ({**good, "missing_files": ["a" * 64]}, "which attached files are missing"),
            ({**good, "project_ids": [repository.uid()]}, "another project"),
            ({**good, "format": "zip"}, "not a Launch Control project file"),
            ([], "cannot be read"),
        ]
        for manifest, words in cases:
            with self.subTest(words=words):
                self.refused(pack(manifest, None, self.blobs, relist=False, raw=raw), words)
        missing = dict(list(self.blobs.items())[1:])
        self.refused(pack(good, None, missing, relist=False, raw=raw), "is not in it")
        self.refused(pack(good, self.data, missing), "which attached files are missing")
        extra = {**self.blobs, sha(b"%PDF-more"): b"%PDF-more"}
        self.refused(pack(good, self.data, extra), "no record refers to")

    def test_data_that_is_not_json(self):
        text = json.dumps(self.data)
        for raw in (
            b"", b"[]", b"null", b"\xff\xfe", text[:-1].encode(), text.replace('"projects"', '"projects": 1, "projects"').encode(),
            text.replace('"minutes_worked": 600', '"minutes_worked": NaN').encode(), b"[" * 200_000,
        ):  # fmt: skip
            self.refused(pack(self.manifest, None, self.blobs, raw=raw), "its data cannot be read")


class HostileDataTests(FullCase):
    """The list of the file fits its content in each case: somebody made it on purpose."""

    def refuse(self, words, change):
        with self.subTest(words=words):
            self.refused(self.changed(change), words)

    def first(self, table, column, value, words):
        def change(tables, data):
            found = data["projects"] if table == "projects" else tables[table]
            self.assertNotEqual(found[0][column], value)
            found[0][column] = value

        self.refuse(words, change)

    def test_values(self):
        for table, column, value, words in [
            ("assets", "source_url", "javascript:alert(1)", "source_url is not a web address"),
            ("posts", "url", "file:///C:/x", "url is not a web address"),
            ("feedback", "url", "data:text/html,x", "url is not a web address"),
            ("tasks", "status", "finished", "cannot be stored"),
            ("milestones", "status", "finished", "status is not one of"),
            ("tasks", "due_date", "2031-02-30", "due_date is not a day"),
            ("tasks", "due_date", "2031-2-3", "due_date is not a day"),
            ("tasks", "due_date", "9999-01-01", "due_date is not a day"),
            ("tasks", "planning_month", "2031-13", "planning_month is not a month"),
            ("tasks", "created_at", "now", "created_at is not a time"),
            ("tasks", "revision", 0, "revision is not a whole number"),
            ("tasks", "revision", "many", "revision is not a whole number"),
            ("tasks", "estimate_minutes", 1.5, "estimate_minutes is not a whole number"),
            ("tasks", "id", "../../x", "refers to another one"),
            ("risks", "status", None, "status is not one of"),
            ("risks", "likelihood", 6, "cannot be stored"),
            ("expenses", "amount_minor", 10**18, "amount_minor is not a whole number"),
            ("expenses", "amount_minor", 10**30, "cannot be stored"),
            ("expenses", "original_currency", None, "needs that currency"),
            ("projects", "currency", "XAU", "currency is not a currency"),
            ("projects", "settings_json", "[]", "settings_json is not a JSON object"),
            ("projects", "settings_json", "{", "settings_json cannot be read"),
            ("projects", "platforms_json", '[1]', "platforms_json is not a list of texts"),
            ("projects", "name", None, "cannot be stored"),
            ("projects", "name", "\ud800", "cannot be stored"),
            ("projects", "name", ["x"], "a value of the wrong kind"),
            ("projects", "name", True, "a value of the wrong kind"),
            ("metrics", "value", "1e400", "value is not a number"),
            ("events", "start_date", None, "either days or times"),
            ("posts", "timezone", "Europe/Berlin", "a planned time needs a time zone, and a planned day has none"),
            ("playtests", "tester_code", None, "needs the code of its tester"),
            ("time_sessions", "duration_minutes", None, "the time worked is missing"),
            ("attachments", "mime", "text/html", "mime is not a kind of file"),
            ("attachments", "mime", "image/png", "not safe"),
            ("attachments", "filename", "..\\run.pdf", "not safe"),
            ("attachments", "filename", "run.exe", "not safe"),
            ("attachments", "size_bytes", 1, "size that its record says"),
            ("attachments", "sha256", "../x", "sha256 is not a checksum"),
            ("audit_events", "detail_json", '{"a": NaN}', "detail_json cannot be read"),
        ]:  # fmt: skip
            self.first(table, column, value, words)

    def test_stored_json(self):
        def edit(table, column, test, change):
            def apply(tables, data):
                r = next(r for r in tables[table] if r[column] and test(r))
                value = json.loads(r[column])
                change(value)
                r[column] = json.dumps(value)

            return apply

        any_row = lambda r: True  # noqa: E731
        # These are spread over the record that the page shows, so another field could pass for its ID or text.
        self.refuse("its results have a field", edit("posts", "results_json", any_row, lambda v: v.update(id="x")))
        self.refuse("its result has a field", edit("analyses", "result_json", lambda r: r["provider"] == "manual", lambda v: v.update(original_text="x")))  # fmt: skip
        self.refuse("cannot be read", edit("analyses", "result_json", lambda r: r["provider"] != "manual", lambda v: v.update(id="x")))  # fmt: skip
        self.refuse("cannot be read", edit("posts", "results_json", any_row, lambda v: v.update(views=-1)))
        self.refuse("its stored spent cannot be read", edit("weekly_reviews", "snapshot_json", any_row, lambda v: v["figures"].update(spent=1)))  # fmt: skip
        self.refuse("when they were taken", edit("weekly_reviews", "snapshot_json", any_row, lambda v: v.pop("finished_at")))  # fmt: skip
        reviewed = lambda r: r["action"] == "milestone.reviewed"  # noqa: E731
        self.refuse("its stored status cannot be read", edit("audit_events", "detail_json", reviewed, lambda v: v.update(status="x")))  # fmt: skip
        github = lambda r: r["source_namespace"].startswith("github:")  # noqa: E731
        self.refuse("cannot be read", edit("imports", "source_json", github, lambda v: v.pop("seen")))

    def test_references(self):
        other = self.project("Other")
        theirs = self.task(other, title="Theirs")

        def put(table, n=0, **values):
            return lambda tables, data: tables[table][n].update(values)

        unknown = "refers to another one that is not in it"
        self.refuse(unknown, put("tasks", project_id=other))
        self.refuse(unknown, put("tasks", parent_id=theirs))
        self.refuse(unknown, put("task_dependencies", predecessor_id=theirs))
        self.refuse(unknown, put("resource_versions", resource_id=repository.uid()))
        self.refuse("links to a record that is not in the file", put("entity_links", to_id=theirs))
        self.refuse("links to a record that is not in the file", put("entity_links", to_type="secret"))
        self.refuse("belongs to the report it names", lambda t, d: next(a for a in t["analyses"] if a["provider"] == "manual").update(external_id="x"))  # fmt: skip
        self.refuse("the release gate is not in the file", lambda t, d: d["projects"][0].update(settings_json=json.dumps({"release_gate_id": theirs})))  # fmt: skip
        self.refuse("or a record twice", lambda t, d: t["risks"].append(t["risks"][0]))

    def test_circles(self):
        def parents(tables, data):
            a, b = tables["tasks"][:2]
            a["parent_id"], b["parent_id"] = b["id"], a["id"]

        def itself(tables, data):
            tables["decisions"][0]["supersedes_id"] = tables["decisions"][0]["id"]

        def needs(tables, data):
            edge = tables["task_dependencies"][0]
            swapped = {**edge, "task_id": edge["predecessor_id"], "predecessor_id": edge["task_id"]}
            tables["task_dependencies"].append(swapped)

        self.refuse("parent_id goes round in a circle", parents)
        self.refuse("supersedes_id goes round in a circle", itself)
        self.refuse("dependency cycle", needs)

    def test_tables_and_projects(self):
        self.refuse("its tables are not", lambda t, d: t.pop("risks"))
        self.refuse("its tables are not", lambda t, d: t.update(sqlite_master=[]))
        self.refuse("risks is not a list", lambda t, d: t.update(risks={}))
        self.refuse("does not have the fields", lambda t, d: t["risks"][0].update({"id) VALUES (1);--": 1}))
        self.refuse("does not have the fields", lambda t, d: t["risks"].append(None))
        self.refuse("it has no project", lambda t, d: d.update(projects=None))
        self.refuse("several projects", lambda t, d: d["projects"].append({**d["projects"][0], "id": repository.uid()}))
        self.refuse("several projects", lambda t, d: d.update(projects=[]))

    def test_an_attached_file_that_is_not_what_it_says(self):
        html = b"<script>alert(1)</script>"
        data, blobs = copy.deepcopy(self.data), dict(self.blobs)
        receipt = next(a for a in data["tables"]["attachments"] if a["mime"] == "application/pdf")
        del blobs[receipt["sha256"]]
        receipt.update(sha256=sha(html), size_bytes=len(html))
        blobs[sha(html)] = html
        self.refused(pack(self.manifest, data, blobs), "is not what its record says")


class InterruptedTests(FullCase):
    def test_a_failure_anywhere_imports_nothing(self):
        other = self.project("Was here")
        u, r = self.check(self.raw)
        digest = self.ok(r)["digest"]
        before = self.dump()
        real = portable._insert

        def stop_at(table):
            def insert(c, t, columns, found):
                if t == table and state.DATA.exists() and c.execute("PRAGMA database_list").fetchone()[2]:
                    raise sqlite3.OperationalError("database or disk is full")
                return real(c, t, columns, found)

            return insert

        for what, patch in {
            "first rows": mock.patch.object(portable, "_insert", stop_at("projects")),
            "last rows": mock.patch.object(portable, "_insert", stop_at("weekly_reviews")),
            "backup": mock.patch.object(backups, "backup", side_effect=OSError(28, "disk full")),
            "files": mock.patch.object(files, "store", side_effect=OSError(28, "disk full")),
        }.items():
            with self.subTest(what=what), patch:
                r = self.commit(u, digest)
                self.assertEqual(r.status_code, 500, r.text)
                self.assertEqual(self.dump(), before)
        # The same preview still works once the trouble is over.
        self.ok(self.commit(u, digest), 201)
        self.assertEqual({x["id"] for x in self.all_items("/api/v1/projects")}, {other, self.p})
        self.assertEqual(self.commit(u, digest).status_code, 404, "the file is gone after the import")

    def test_a_process_that_is_killed_during_an_import(self):
        self.project("Was here")
        before = self.dump()
        path = pathlib.Path(self.tmp.name) / "project.zip"
        path.write_bytes(self.raw)
        script = pathlib.Path(self.tmp.name) / "crash.py"
        script.write_text(CRASH_SCRIPT, encoding="utf-8")
        args = [sys.executable, str(script), str(ROOT), str(state.DATA), str(path)]
        done = subprocess.run(args, timeout=60, capture_output=True, text=True)
        self.assertEqual(done.returncode, 9, done.stderr)
        self.assertEqual(self.dump(), before)
        with repository.db() as c:
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.bring(self.raw)
        full.lists(self.c, self.p)

    def test_what_changed_since_the_preview(self):
        u, r = self.check(self.raw)
        digest = self.ok(r)["digest"]
        path = pathlib.Path(self.tmp.name) / "same.zip"
        path.write_bytes(self.raw)
        portable.commit(path, digest, False, None)  # the same project arrives in another way
        before = self.dump()
        r = self.commit(u, digest, as_copy=True)
        self.assertEqual((r.status_code, "Check the file again" in r.json()["message"]), (409, True))
        self.assertEqual(self.commit(u, "0" * 64).status_code, 409)
        self.assertEqual(self.dump(), before)

    def test_two_imports_at_the_same_time_add_it_once(self):
        u, r = self.check(self.raw)
        digest, codes = self.ok(r)["digest"], []
        threads = [threading.Thread(target=lambda: codes.append(self.commit(u, digest).status_code)) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(codes), [201, 404, 404, 404])
        self.assertEqual(self.db_count("projects"), 1)


class UploadTests(FullCase):
    def staged(self):
        folder = state.DATA / "import-staging"
        return list(folder.iterdir()) if folder.exists() else []

    def part(self, u, offset, data):
        body = {"offset": offset, "content": base64.b64encode(data).decode()}
        return self.c.post(f"/api/v1/project-imports/{u}/parts", json=body)

    def test_small_parts(self):
        u = self.upload(self.raw, part=1_000)
        self.ok(self.c.post(f"/api/v1/project-imports/{u}/preview", json={}))

    def test_parts_out_of_order_twice_or_too_many(self):
        u = self.ok(self.c.post("/api/v1/project-imports", json={"size": 10}), 201)["upload_id"]
        self.assertEqual(self.c.post(f"/api/v1/project-imports/{u}/preview", json={}).status_code, 409)
        self.assertEqual(self.ok(self.part(u, 0, b"12345")), {"received": 5})
        for offset, data in ((0, b"12345"), (6, b"1"), (5, b"123456")):
            self.assertEqual(self.part(u, offset, data).status_code, 409)
        self.assertEqual(self.commit(u, "x").status_code, 409, "it is not complete")
        self.assertEqual(self.ok(self.part(u, 5, b"67890")), {"received": 10})
        body = {"offset": 0, "content": "not base64!"}
        self.assertEqual(self.c.post(f"/api/v1/project-imports/{u}/parts", json=body).status_code, 422)

    def test_sizes(self):
        for size, status in ((0, 422), (-1, 422), ("5", 422), (uploads.MAX_ARCHIVE + 1, 413)):
            self.assertEqual(self.c.post("/api/v1/project-imports", json={"size": size}).status_code, status, size)
        with mock.patch.object(uploads, "PART", 3):
            u = self.ok(self.c.post("/api/v1/project-imports", json={"size": 10}), 201)["upload_id"]
            self.assertEqual(self.part(u, 0, b"1234").status_code, 413)
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=10)):
            self.assertEqual(self.c.post("/api/v1/project-imports", json={"size": 10}).status_code, 409)

    def test_one_file_at_a_time_and_none_is_left_behind(self):
        first, r = self.check(self.raw)
        self.ok(r)
        second = self.upload(self.raw)
        self.assertEqual(len(self.staged()), 1)
        self.assertEqual(self.c.post(f"/api/v1/project-imports/{first}/preview", json={}).status_code, 404)
        self.assertEqual(self.c.delete(f"/api/v1/project-imports/{first}").status_code, 404)
        self.ok(self.c.delete(f"/api/v1/project-imports/{second}"))
        self.assertEqual(self.staged(), [])
        self.bring(self.raw)
        self.assertEqual(self.staged(), [])
        self.upload(self.raw)
        backups.init()  # the next start
        self.assertEqual(self.staged(), [])

    def test_where_the_data_is(self):
        x = self.ok(self.c.get("/api/v1/storage"))
        self.assertEqual(pathlib.Path(x["data_folder"]), state.DATA.resolve())
        self.assertEqual(pathlib.Path(x["backups_folder"]), (state.DATA / "backups").resolve())
        self.assertEqual(x["database_version"], 7)


# Stops without any cleanup once every row is written and before the transaction ends.
CRASH_SCRIPT = """
import io, os, pathlib, sys
sys.path.insert(0, sys.argv[1])
from launch_control import state
state.DATA = pathlib.Path(sys.argv[2])
from launch_control.services import files, portable
path = pathlib.Path(sys.argv[3])
real = files.store
def store(data):
    real(data)
    os._exit(9)
files.store = store
portable.commit(path, portable.preview(path)["digest"], False, None)
"""


if __name__ == "__main__":
    import unittest

    unittest.main()
