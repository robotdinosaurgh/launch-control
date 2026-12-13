"""LC-13a (D-055): issues. Closing with a verification, duplicates, evidence files, and the release gate's check."""

import json
import threading

from support import AppTestCase
from launch_control import repository


class IssueCase(AppTestCase):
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
        self.assertEqual([f["field"] for f in r.json()["field_errors"]], [field] if field else [])
        return r.json()["message"]

    def add(self, title="Save is lost", url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/issues", json={"title": title, **body}), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/issues/{i}"))

    def patch(self, i, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/issues/{i}", json=body)

    def remove(self, i):
        return self.c.delete(f"{self.url}/issues/{i}", params={"revision": self.get(i)["revision"]})

    def titles(self, **params):
        return [x["title"] for x in self.all_items(f"{self.url}/issues", **params)]

    def audits(self, prefix="issue."):
        with repository.db() as c:
            found = c.execute("SELECT action,detail_json FROM audit_events ORDER BY rowid").fetchall()
        return [(r[0], json.loads(r[1])) for r in found if r[0].startswith(prefix)]


class RecordTests(IssueCase):
    def test_every_field_is_kept_and_text_is_trimmed(self):
        t = self.task(self.p, title="Fix autosave")
        body = {
            "severity": "critical",
            "status": "in_progress",
            "reproduction": "1. Start a run\n2. Quit “hard” ",
            "expected": "The run continues",
            "actual": "The run is gone",
            "build": "0.4.1-ü",
            "platform": "Windows 11",
        }
        x = self.get(self.add(**body, task_ids=[t]))
        self.assertEqual({k: x[k] for k in body}, {**body, "reproduction": "1. Start a run\n2. Quit “hard”"})
        self.assertEqual([v["title"] for v in x["tasks"]], ["Fix autosave"])
        self.assertEqual((x["unresolved"], x["duplicate_of"], x["duplicates"], x["evidence"]), (True, None, [], []))

    def test_a_title_is_enough_and_nothing_is_assumed(self):
        x = self.get(self.add())
        self.assertEqual((x["severity"], x["status"], x["verification"]), ("unrated", "open", None))

    def test_bad_input_changes_nothing(self):
        i = self.add()
        bad = [("severity", "blocker"), ("severity", None), ("status", "closed"), ("status", None), ("title", " ")]
        bad += [("build", "x" * 501), ("actual", "x" * 20_001), ("unresolved", False), ("evidence", [])]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                if field != "title":
                    self.refused(self.c.post(f"{self.url}/issues", json={"title": "x", field: value}), field)
        self.assertEqual((self.get(i)["revision"], self.titles(), self.audits()), (1, ["Save is lost"], []))

    def test_stale_and_simultaneous_edits(self):
        i, got = self.add(), []
        threads = [
            threading.Thread(target=lambda s=s: got.append(self.patch(i, severity=s, revision=1).status_code))
            for s in ("critical", "major", "minor")
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [200, 409, 409])
        self.assertEqual(len(self.audits()), 1)
        self.assertEqual(self.c.delete(f"{self.url}/issues/{i}", params={"revision": 1}).status_code, 409)


class ClosingTests(IssueCase):
    def test_closing_needs_a_verification_and_reopening_clears_it(self):
        i = self.add(severity="critical", status="needs_verification")
        for status in ("verified", "will_not_fix", "not_a_defect"):
            with self.subTest(status=status):
                self.refused(self.patch(i, status=status), "verification")
                self.refused(self.patch(i, status=status, verification=" \n"), "verification")
        self.assertEqual(self.audits(), [])
        self.ok(self.patch(i, status="verified", verification="Ten runs on build 0.4.2"))
        self.refused(self.patch(i, verification=None), "verification")
        self.refused(self.patch(i, status="open"), "verification")
        self.ok(self.patch(i, status="open", verification=None))
        x = self.get(i)
        self.assertEqual((x["status"], x["verification"], x["unresolved"]), ("open", None, True))
        before = self.audits()[1][1]["before"]
        self.assertEqual(before, {"status": "verified", "verification": "Ten runs on build 0.4.2"})

    def test_only_a_verified_fix_or_no_defect_is_resolved(self):
        for status, unresolved in [
            ("open", True),
            ("in_progress", True),
            ("needs_verification", True),
            ("will_not_fix", True),
            ("verified", False),
            ("not_a_defect", False),
        ]:
            with self.subTest(status=status):
                closed = status in ("verified", "will_not_fix", "not_a_defect")
                i = self.add(status, status=status, verification="why" if closed else None)
                self.assertIs(self.get(i)["unresolved"], unresolved)
        self.assertEqual(self.titles(unresolved=False), ["verified", "not_a_defect"])

    def test_only_the_judgement_is_audited(self):
        i = self.add(severity="minor")
        self.ok(self.patch(i, build="2", severity="minor"))
        self.ok(self.patch(i, severity="major", actual="worse"))
        change = {"before": {"severity": "minor"}, "after": {"severity": "major"}}
        self.assertEqual(self.audits(), [("issue.assessed", change)])


class DuplicateTests(IssueCase):
    def test_a_duplicate_stays_and_is_counted_through_its_original(self):
        a = self.add("original", severity="major")
        b = self.add("copy", severity="minor", duplicate_id=a, reproduction="Another way")
        x, y = self.get(a), self.get(b)
        self.assertEqual([d["id"] for d in x["duplicates"]], [b])
        self.assertEqual((y["duplicate_of"]["title"], y["unresolved"]), ("original", False))
        self.assertEqual(y["reproduction"], "Another way")
        self.assertEqual(self.titles(), ["original", "copy"])
        self.assertEqual((self.titles(unresolved=True), self.titles(duplicate=True)), (["original"], ["copy"]))
        self.assertEqual(self.titles(status="open"), ["original"])
        self.ok(self.patch(b, duplicate_id=""))
        self.assertIs(self.get(b)["unresolved"], True)
        self.assertEqual(self.get(a)["duplicates"], [])
        self.assertEqual(self.audits()[0][1]["before"], {"duplicate_id": a})

    def test_no_loops_chains_or_foreign_originals(self):
        a, b, d = self.add("a"), self.add("b"), self.add("d")
        foreign = self.add("theirs", f"/api/v1/projects/{self.project('B')}")
        archived = self.add("archived")
        self.ok(self.remove(archived))
        self.ok(self.patch(b, duplicate_id=a))
        for i, original in ((a, a), (a, b), (d, b), (a, d), (d, foreign), (d, archived), (d, "nope")):
            with self.subTest(i=self.get(i)["title"], original=original):
                self.refused(self.patch(i, duplicate_id=original), "duplicate_id")
        self.assertEqual((self.get(a)["duplicate_id"], self.get(d)["revision"]), (None, 1))

    def test_a_duplicate_cannot_hide_a_worse_severity(self):
        a = self.add("original", severity="minor")
        self.refused(
            self.c.post(f"{self.url}/issues", json={"title": "x", "severity": "critical", "duplicate_id": a}),
            "duplicate_id",
        )
        b = self.add("copy", severity="critical")
        self.assertIn("raise its severity first", self.refused(self.patch(b, duplicate_id=a), "duplicate_id"))
        self.ok(self.patch(a, severity="critical"))
        self.ok(self.patch(b, duplicate_id=a))
        unrated = self.add("unrated")
        self.ok(self.patch(self.add("also unrated"), duplicate_id=unrated))
        c = self.add("small", severity="trivial")
        self.refused(self.patch(c, duplicate_id=unrated), "duplicate_id")
        d = self.add("no severity yet", duplicate_id=a)
        self.ok(self.patch(a, severity="major"))
        self.refused(self.patch(d, severity="critical"), "severity")
        self.ok(self.patch(b, build="3"))  # its severity was not touched

    def test_an_original_is_kept_while_it_has_duplicates(self):
        a = self.add("original")
        b = self.add("copy", duplicate_id=a)
        self.refused(self.remove(a), None, 409)
        self.ok(self.remove(b))
        self.assertEqual(self.get(a)["duplicates"], [])
        self.ok(self.remove(a))

    def test_linking_two_issues_to_each_other_at_once_makes_no_loop(self):
        for n in range(5):
            ids = [self.add(f"{k}{n}") for k in "ab"]
            threads = [
                threading.Thread(target=lambda x=x, y=y: self.patch(x, duplicate_id=y, revision=1))
                for x, y in (ids, ids[::-1])
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(sum(self.get(i)["duplicate_id"] is not None for i in ids), 1)


class ListTests(IssueCase):
    def test_order_and_filters(self):
        original = self.add("minor", severity="minor", platform="STEAM Deck ÜBER")
        self.add("unrated")
        self.add("verified critical", severity="critical", status="verified", verification="checked")
        self.add("trivial", severity="trivial", status="needs_verification")
        self.add("copy", severity="trivial", duplicate_id=original)
        self.add("critical, stays", severity="critical", status="will_not_fix", verification="one in a million")
        self.add("major", severity="major")
        order = ["critical, stays", "major", "minor", "trivial", "unrated", "verified critical", "copy"]
        for limit in (1, 3, 100):
            with self.subTest(limit=limit):
                self.assertEqual(self.titles(limit=limit), order)
        for params, want in [
            ({"severity": "critical"}, ["critical, stays", "verified critical"]),
            ({"severity": "critical", "unresolved": True}, ["critical, stays"]),
            ({"severity": "unrated", "unresolved": True}, ["unrated"]),
            ({"status": "needs_verification"}, ["trivial"]),
            ({"duplicate": False, "severity": "trivial"}, ["trivial"]),
            ({"q": "über"}, ["minor"]),
            ({"q": "million"}, ["critical, stays"]),
            ({"q": "nothing like it"}, []),
        ]:
            with self.subTest(params=params):
                self.assertEqual(self.titles(**params), want)
        self.assertEqual(self.c.get(f"{self.url}/issues", params={"severity": "worst"}).status_code, 422)


class FileTests(IssueCase):
    LOG = {"filename": "../crash.log", "content": "Y3Jhc2g="}

    def test_files_are_kept_and_only_served_for_issues(self):
        i = self.add()
        f = self.ok(self.c.post(f"{self.url}/issues/{i}/files", json=self.LOG), 201)["id"]
        kept = self.get(i)["evidence"][0]
        self.assertEqual((kept["filename"], kept["mime"]), ("crash.log.txt", "text/plain"))
        r = self.c.get(f"{self.url}/issue-files/{f}")
        self.assertEqual((r.status_code, r.content), (200, b"crash"))
        self.assertTrue(r.headers["content-disposition"].startswith("attachment;"))
        for path in ("evidence", "receipts", "resource-files"):
            self.assertEqual(self.c.get(f"{self.url}/{path}/{f}").status_code, 404, path)
        other = f"/api/v1/projects/{self.project('B')}"
        self.assertEqual(self.c.get(f"{other}/issue-files/{f}").status_code, 404)
        self.assertEqual(self.c.post(f"{other}/issues/{i}/files", json=self.LOG).status_code, 404)
        self.ok(self.c.delete(f"{self.url}/issue-files/{f}", params={"revision": 1}))
        self.assertEqual(self.get(i)["evidence"], [])

    def test_other_files_are_refused(self):
        i = self.add()
        self.refused(self.c.post(f"{self.url}/issues/{i}/files", json={**self.LOG, "content": "AAEC"}), "content")


class ScopeTests(IssueCase):
    def test_links_to_tasks(self):
        a, b = self.task(self.p, title="A"), self.task(self.p, title="B")
        i = self.add(task_ids=[a])
        self.ok(self.patch(i, task_ids=[b]))
        self.ok(self.patch(i, build="2"))
        self.assertEqual([t["id"] for t in self.get(i)["tasks"]], [b])
        foreign = self.task(self.project("B"))
        self.refused(self.patch(i, task_ids=[foreign]), "task_ids")

    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        i = self.add()
        for r in (
            self.c.get(f"{other}/issues/{i}"),
            self.c.patch(f"{other}/issues/{i}", json={"title": "x", "revision": 1}),
            self.c.delete(f"{other}/issues/{i}", params={"revision": 1}),
            self.c.post("/api/v1/projects/nope/issues", json={"title": "x"}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.all_items(f"{other}/issues"), [])
        self.assertEqual(self.get(i)["revision"], 1)

    def test_archiving_keeps_the_row_and_an_archived_project_refuses(self):
        i = self.add(severity="major")
        self.ok(self.remove(i))
        self.assertEqual(self.c.get(f"{self.url}/issues/{i}").status_code, 404)
        action, detail = self.audits()[0]
        self.assertEqual((action, detail["title"], detail["severity"]), ("issue.archived", "Save is lost", "major"))
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["issues"]
        self.assertEqual([r["id"] for r in exported], [i])
        j = self.add()
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/issues/{j}", json={"build": "1", "revision": 1}).status_code, 404)

    def test_backup_and_restore_keep_issues_and_files(self):
        a = self.add("original", severity="critical")
        b = self.add("copy", duplicate_id=a)
        f = self.ok(self.c.post(f"{self.url}/issues/{a}/files", json=FileTests.LOG), 201)["id"]
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch(b, duplicate_id=None))
        self.ok(self.patch(a, severity="minor"))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual((self.get(a)["severity"], self.get(b)["duplicate_id"]), ("critical", a))
        self.assertEqual(self.c.get(f"{self.url}/issue-files/{f}").content, b"crash")


class GateTests(IssueCase):
    """The same rules as for assets (test_release_gate.py), with a reason of its own."""

    def setUp(self):
        super().setUp()
        self.g = self.ok(self.c.post(f"{self.url}/milestones", json={"title": "Release"}), 201)["id"]
        self.choose(self.g)

    def choose(self, gate):
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"release_gate_id": gate, "revision": rev}))

    def gate(self):
        return next(g for g in self.all_items(f"{self.url}/milestones") if g["id"] == self.g)

    def review(self, decision="passed", **body):
        full = {"decision": decision, "evidence": "e", "review_note": "r", "revision": self.gate()["revision"], **body}
        return self.c.post(f"{self.url}/milestones/{self.g}/review", json=full)

    def seen(self):
        return {x["id"]: x["revision"] for x in self.all_items(f"{self.url}/issues", severity="critical")}

    def history(self):
        return self.ok(self.c.get(f"{self.url}/milestones/{self.g}/reviews"))["items"]

    def test_only_a_resolved_critical_issue_lets_the_gate_pass(self):
        i = self.add(severity="critical")
        for status in ("open", "in_progress", "needs_verification", "will_not_fix"):
            with self.subTest(status=status):
                note = "rare" if status == "will_not_fix" else None
                self.ok(self.patch(i, status=status, verification=note))
                message = self.refused(self.review(), "issue_reason")
                self.assertIn(f"“Save is lost” ({status.replace('_', ' ')})", message)
        self.assertEqual((self.gate()["status"], self.history()), ("pending", []))
        self.ok(self.patch(i, status="verified", verification="Checked on 1.0"))
        self.ok(self.review())
        self.assertEqual((self.history()[0]["issue_reason"], self.history()[0]["critical_issues"]), (None, []))

    def test_lesser_unrated_duplicate_and_foreign_issues_do_not_stop_it(self):
        for severity in ("unrated", "major", "minor", "trivial"):
            self.add(severity, severity=severity)
        self.add("theirs", f"/api/v1/projects/{self.project('B')}", severity="critical")
        fixed = self.add("fixed", severity="critical", status="verified", verification="checked")
        self.add("old report", severity="critical", duplicate_id=fixed)
        self.ok(self.review())

    def test_a_reason_covers_what_was_seen_and_is_kept(self):
        i = self.add(severity="critical")
        before = self.seen()
        self.add("Crash", severity="critical", status="will_not_fix", verification="one driver")
        message = self.refused(self.review(issue_reason="ok", accepted_issues=before), None, 409)
        self.assertIn("“Crash” (will not fix)", message)
        self.assertNotIn("Save is lost", message)
        before = self.seen()
        self.ok(self.patch(i, actual="It is worse than we thought"))
        self.refused(self.review(issue_reason="ok", accepted_issues=before), None, 409)
        self.assertEqual((self.gate()["status"], self.history()), ("pending", []))
        self.ok(self.review(issue_reason=" Day-one patch ", accepted_issues=self.seen()))
        self.ok(self.patch(i, title="Renamed"))
        item = self.history()[0]
        self.assertEqual((item["issue_reason"], item["asset_reason"]), ("Day-one patch", None))
        self.assertEqual(
            [(x["title"], x["status"]) for x in item["critical_issues"]],
            [("Save is lost", "open"), ("Crash", "will_not_fix")],
        )

    def test_assets_and_issues_each_need_their_own_reason(self):
        self.add(severity="critical")
        a = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Tiles"}), 201)["id"]
        assets = {"asset_reason": "own art soon", "accepted_assets": {a: 1}}
        issues = {"issue_reason": "patch", "accepted_issues": self.seen()}
        self.refused(self.review(**issues), "asset_reason")
        self.refused(self.review(**assets), "issue_reason")
        self.ok(self.review(**assets, **issues))
        item = self.history()[0]
        self.assertEqual((item["asset_reason"], item["issue_reason"]), ("own art soon", "patch"))
        self.assertEqual((len(item["unresolved_assets"]), len(item["critical_issues"])), (1, 1))

    def test_a_reason_that_is_not_needed_is_refused(self):
        self.refused(self.review(issue_reason="why"), "issue_reason")
        self.add(severity="critical")
        self.refused(self.review("deferred", issue_reason="why"), "issue_reason")
        self.ok(self.review("deferred"))
        self.choose(None)
        self.refused(self.review(issue_reason="why"), "issue_reason")
        self.ok(self.review())

    def test_adding_a_critical_issue_at_the_same_time_ends_cleanly(self):
        for n in range(5):
            self.ok(self.review("pending"))
            got = {}
            body = {"decision": "passed", "evidence": "e", "review_note": "r", "revision": self.gate()["revision"]}
            url = f"{self.url}/milestones/{self.g}/review"
            threads = [
                threading.Thread(target=lambda: got.update(gate=self.c.post(url, json=body).status_code)),
                threading.Thread(target=lambda: got.update(issue=self.add(f"New {n}", severity="critical"))),
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertIn((got["gate"], self.gate()["status"]), [(200, "passed"), (422, "pending")])
            self.ok(self.remove(got["issue"]))
