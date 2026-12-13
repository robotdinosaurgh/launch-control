"""LC-16b (D-065): a file exported from GitHub. What goes where, changes on either side, conflicts, hostile files."""

import base64
import json
import threading
from unittest import mock

from fixtures.github_export import REPO, closed, issue, milestone, pages, pull
from support import AppTestCase
from launch_control import repository, state
from launch_control.services import backups, github

RULES = {"labels": {"bug": "issue"}, "others": "task", "milestones": "import", "closed": "import"}
LATER = "2031-03-01T10:00:00Z"
LAST = "2031-04-01T10:00:00Z"
TOKEN = "ghp_" + "a1B2" * 9


class GithubCase(AppTestCase):
    data_subdir = "data folder ü"

    def setUp(self):
        super().setUp()
        self.p = self.project()
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field=None, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual({f["field"].split(".")[0] for f in r.json()["field_errors"]}, {field} if field else set())
        return r.json()["message"]

    @staticmethod
    def body(entries, rules):
        raw = entries if isinstance(entries, bytes) else pages(entries)
        return {"content": base64.b64encode(raw).decode(), "rules": rules}

    def check(self, *entries, rules=RULES, raw=None, url=None):
        return self.c.post(f"{url or self.url}/github-import/preview", json=self.body(raw or list(entries), rules))

    def commit(self, preview, *entries, take=(), rules=RULES, url=None):
        body = {**self.body(list(entries), rules), "digest": preview["digest"], "take": list(take)}
        return self.c.post(f"{url or self.url}/github-import/commit", json=body)

    def bring(self, *entries, take=(), rules=RULES):
        v = self.ok(self.check(*entries, rules=rules))
        return self.ok(self.commit(v, *entries, take=take, rules=rules), 201)

    def all(self, what):
        return {x["external_id"]: x for x in self.all_items(f"{self.url}/{what}")}

    def edit(self, what, item, **body):
        x = self.all(what)[item]
        return self.ok(self.c.patch(f"{self.url}/{what}/{x['id']}", json={**body, "revision": x["revision"]}))

    def sql(self, sql, *args):
        with repository.db() as c:
            return [tuple(r) for r in c.execute(sql, args).fetchall()]

    def stored(self):
        tables = ("issues", "tasks", "milestones", "imports", "audit_events")
        return [self.sql(f"SELECT * FROM {t} ORDER BY rowid") for t in tables]

    def fields(self, preview):
        return {
            f"{x['item']}:{f['name']}": (f["here"], f["github"], f["changed_here"], f["suggested"])
            for x in preview["changes"]
            for f in x["fields"]
        }


class FirstImportTests(GithubCase):
    def test_without_rules_the_answer_says_what_is_in_the_file(self):
        entries = [issue(1), issue(2, labels=("bug", "ui")), issue(3, labels=()), pull(4), milestone(1)]
        v = self.ok(self.check(*entries, rules=None))
        self.assertEqual(v["labels"], [{"name": "bug", "issues": 2}, {"name": "ui", "issues": 1}])
        self.assertEqual((v["repository"], v["issues"], v["milestones"], v["pull_requests"]), (REPO, 3, 1, 1))
        self.assertEqual((v["rules"], v["digest"], v["new"], v["changes"]), (None, None, [], []))

    def test_the_preview_changes_nothing_and_the_import_does_exactly_that(self):
        alpha = milestone(1)
        entries = [issue(1), issue(2, "Draw the map", labels=(), milestone=alpha), pull(3, milestone=milestone(9))]
        before = self.stored()
        v = self.ok(self.check(*entries))
        self.assertEqual(self.stored(), before)
        self.assertEqual(
            [(x["item"], x["type"], x["status"], x["milestone"]) for x in v["new"]],
            [("M1", "milestone", "pending", None), ("#1", "issue", "open", None), ("#2", "task", "not_started", "M1")],
        )
        self.assertEqual([x["target_date"] for x in v["new"]], ["2031-04-30", None, None])
        done = self.ok(self.commit(v, *entries), 201)
        self.assertEqual((done["issues"], done["tasks"], done["milestones"], done["updated"]), (1, 1, 1, 0))
        self.assertTrue(done["backup"].startswith("pre-import-"))
        x, t, m = self.all("issues")["#1"], self.all("tasks")["#2"], self.all("milestones")["M1"]
        self.assertEqual((x["title"], x["severity"], x["status"]), ("Map has no legend", "unrated", "open"))
        self.assertEqual(x["reproduction"], "Open the map.\nThere is no legend.")
        self.assertEqual(x["source_namespace"], f"github:{REPO}")
        self.assertEqual((t["title"], t["milestone_id"], t["status"]), ("Draw the map", m["id"], "not_started"))
        self.assertEqual((m["target_date"], m["target_month"], m["status"]), ("2031-04-30", "2031-04", "pending"))
        self.assertEqual(m["acceptance_criteria"], "Playable from start to end")

    def test_closed_on_github_is_not_verified_here(self):
        entries = [
            issue(1, **closed()),
            issue(2, **closed("not_planned")),
            issue(3, **closed("duplicate")),
            issue(4, labels=(), **closed()),
            issue(5, labels=(), **closed("not_planned")),
            milestone(1, **closed(None)),
        ]
        v = self.ok(self.check(*entries))
        self.assertIn("only a review can pass it", v["new"][0]["notes"][0])
        self.ok(self.commit(v, *entries), 201)
        issues, tasks = self.all("issues"), self.all("tasks")
        self.assertEqual((issues["#1"]["status"], issues["#1"]["unresolved"]), ("needs_verification", True))
        self.assertIsNone(issues["#1"]["verification"])
        self.assertEqual(issues["#2"]["verification"], "Closed on GitHub as not planned on 2031-02-01.")
        self.assertEqual((issues["#3"]["status"], issues["#3"]["unresolved"]), ("will_not_fix", True))
        self.assertIn("as a duplicate", issues["#3"]["verification"])
        self.assertEqual(tasks["#4"]["status"], "done")
        self.assertEqual(tasks["#4"]["completion_note"], "Closed on GitHub on 2031-02-01.")
        self.assertEqual(tasks["#5"]["status"], "canceled")
        self.assertEqual(self.all("milestones")["M1"]["status"], "pending")
        done = self.sql("SELECT count(*) FROM audit_events WHERE action='task.completed'")
        self.assertEqual(done, [(0,)], "old work does not count as done in this week")

    def test_the_rules_decide_and_what_is_left_out_says_why(self):
        rules = {
            "labels": {"bug": "issue", "idea": "task", "question": "leave_out"},
            "others": "leave_out",
            "milestones": "leave_out",
            "closed": "leave_out",
        }
        entries = [
            issue(1, labels=("bug", "ui")),
            issue(2, labels=("bug", "idea")),
            issue(3, labels=("question",)),
            issue(4, labels=("ui",)),
            issue(5, **closed()),
            issue(6, labels=("idea",), milestone=milestone(1)),
        ]
        v = self.ok(self.check(*entries, rules=rules))
        self.assertEqual(
            [(x["item"], x["type"], x["milestone"]) for x in v["new"]], [("#1", "issue", None), ("#6", "task", None)]
        )
        self.assertEqual(
            {x["item"]: x["reason"] for x in v["left_out"]},
            {
                "M1": "Milestones are left out",
                "#2": "Its labels say different things: bug, idea",
                "#3": "The label question is left out",
                "#4": "None of its labels was chosen",
                "#5": "It is closed on GitHub",
            },
        )

    def test_only_what_is_needed_is_kept(self):
        """No account, and no token that somebody pasted into an issue: not in the data, the log or an export."""
        entries = [issue(1, f"Key {TOKEN}", body=f"Use github_pat_{'x1_' * 12} or {TOKEN}.")]
        v = self.ok(self.check(*entries))
        self.assertIn("Revoke that token", v["new"][0]["notes"][0])
        self.assertNotIn(TOKEN, json.dumps(v))
        self.ok(self.commit(v, *entries), 201)
        x = self.all("issues")["#1"]
        self.assertEqual(x["title"], "Key [removed: GitHub token]")
        self.assertEqual(x["reproduction"], "Use [removed: GitHub token] or [removed: GitHub token].")
        export = self.c.get(f"/api/v1/exports/{self.p}")
        self.assertEqual(export.status_code, 200)
        texts = {"export": export.content, "database": repr(self.stored()).encode()}
        texts |= {str(f): f.read_bytes() for f in state.DATA.rglob("*") if f.is_file()}
        for name, text in texts.items():
            for secret in (TOKEN, "github_pat_x1", "synthetic-person"):
                with self.subTest(name=name, secret=secret):
                    self.assertNotIn(secret.encode(), text)

    def test_a_token_in_a_label_is_not_shown_or_kept(self):
        entries = [issue(1, labels=("bug", TOKEN))]
        v = self.ok(self.check(*entries))
        self.assertNotIn(TOKEN, json.dumps(v))

    def test_a_long_text_is_cut_and_says_so(self):
        v = self.ok(self.check(issue(1, body="ä" * 30_000)))
        self.assertIn("longer than 20000", v["new"][0]["notes"][0])
        self.bring(issue(1, body="ä" * 30_000))
        text = self.all("issues")["#1"]["reproduction"]
        self.assertEqual(len(text), 20_000)
        self.assertTrue(text.endswith("[The rest of this text is on GitHub.]"))
        self.edit("issues", "#1", severity="minor", reproduction=text)  # the form still takes it
        self.assertEqual(self.ok(self.check(issue(1, body="ä" * 30_000)))["unchanged"], 1)


class AgainTests(GithubCase):
    def setUp(self):
        super().setUp()
        self.first = [issue(1), issue(2, "Draw the map", labels=()), milestone(1)]
        self.bring(*self.first)

    def test_the_same_file_again_changes_nothing(self):
        v = self.ok(self.check(*self.first))
        self.assertEqual((v["new"], v["changes"], v["unchanged"], v["kept"]), ([], [], 3, 0))
        before = self.stored()
        self.assertIn("nothing new", self.refused(self.commit(v, *self.first)))
        self.assertEqual(self.stored(), before)

    def test_the_rules_of_the_last_import_are_remembered(self):
        v = self.ok(self.check(*self.first, rules=None))
        self.assertEqual((v["rules"], v["unchanged"]), (RULES, 3))

    def test_a_change_only_on_github_is_suggested_but_needs_the_choice(self):
        new = [issue(1, "The map has no legend", **{**closed(), "updated_at": LATER})]
        v = self.ok(self.check(*new))
        self.assertEqual(
            self.fields(v),
            {
                "#1:title": ("Map has no legend", "The map has no legend", False, True),
                "#1:status": ("open", "needs_verification", False, True),
            },
        )
        self.assertEqual(self.ok(self.commit(v, *new, take=["#1:title"]), 201)["updated"], 1)
        x = self.all("issues")["#1"]
        self.assertEqual((x["title"], x["status"]), ("The map has no legend", "open"), "only what was chosen")
        # What was not chosen is settled: it comes back only if GitHub changes it once more.
        v = self.ok(self.check(*new))
        self.assertEqual((v["changes"], v["kept"], v["unchanged"]), ([], 1, 0))

    def test_a_change_only_here_is_kept_without_a_question(self):
        self.edit("issues", "#1", title="Mine", status="in_progress")
        self.edit("tasks", "#2", description="My plan")
        v = self.ok(self.check(*self.first))
        self.assertEqual((v["changes"], v["kept"], v["unchanged"]), ([], 2, 1))
        # Work in progress is still open, so a newer state of GitHub has nothing to say about it.
        v = self.ok(self.check(issue(1, updated_at=LATER)))
        self.assertEqual((v["changes"], v["kept"]), ([], 1))

    def test_a_conflict_shows_both_sides_and_keeps_mine_unless_i_choose(self):
        self.edit("issues", "#1", title="Mine")
        new = [issue(1, "Theirs", updated_at=LATER)]
        v = self.ok(self.check(*new))
        self.assertEqual(self.fields(v), {"#1:title": ("Mine", "Theirs", True, False)})
        self.assertEqual(self.ok(self.commit(v, *new), 201)["updated"], 0)
        self.assertEqual(self.all("issues")["#1"]["title"], "Mine")
        newest = [issue(1, "Theirs again", updated_at=LAST)]
        v = self.ok(self.check(*newest))
        self.assertEqual(self.fields(v)["#1:title"], ("Mine", "Theirs again", True, False))
        self.ok(self.commit(v, *newest, take=["#1:title"]), 201)
        self.assertEqual(self.all("issues")["#1"]["title"], "Theirs again")
        self.assertEqual(self.ok(self.check(*newest))["unchanged"], 1)

    def test_the_same_change_on_both_sides_is_no_conflict(self):
        self.edit("issues", "#1", title="Better title", status="verified", verification="Checked in build 5")
        v = self.ok(self.check(issue(1, "Better title", **{**closed(), "updated_at": LATER})))
        self.assertEqual((v["changes"], v["unchanged"]), ([], 1), "verified is also completed on GitHub")

    def test_a_deadline_is_never_suggested(self):
        new = [milestone(1, "Alpha 1", due_on="2031-06-15T07:00:00Z", updated_at=LATER)]
        v = self.ok(self.check(*new))
        self.assertEqual(self.fields(v)["M1:target_date"], ("2031-04-30", "2031-06-15", False, False))
        self.assertTrue(self.fields(v)["M1:title"][3])
        self.ok(self.commit(v, *new, take=["M1:title", "M1:target_date"]), 201)
        m = self.all("milestones")["M1"]
        self.assertEqual((m["title"], m["target_date"], m["target_month"]), ("Alpha 1", "2031-06-15", "2031-06"))
        gone = [milestone(1, "Alpha 1", due_on=None, description=None, updated_at=LAST)]
        v = self.ok(self.check(*gone))
        self.ok(self.commit(v, *gone, take=["M1:target_date", "M1:text"]), 201)
        m = self.all("milestones")["M1"]
        self.assertEqual((m["target_date"], m["target_month"], m["acceptance_criteria"]), (None, "2031-06", ""))

    def test_a_milestone_counted_from_the_release_keeps_its_day(self):
        self.edit("milestones", "M1", relative_days=-30, target_date=None, target_month=None)
        v = self.ok(self.check(milestone(1, due_on="2031-06-15T07:00:00Z", updated_at=LATER)))
        self.assertEqual(v["changes"], [])

    def test_a_status_from_github_follows_the_rules_of_the_app(self):
        sub = self.task(self.p, title="Sub", parent_id=self.all("tasks")["#2"]["id"])
        new = [issue(2, "Draw the map", labels=(), **closed(day="2031-05-01")), issue(1, "Other", updated_at=LATER)]
        v = self.ok(self.check(*new))
        before = self.stored()
        says = self.refused(self.commit(v, *new, take=["#1:title", "#2:status"]), "take")
        self.assertIn("#2 “Draw the map” cannot be changed: Finish or cancel the open subtasks first", says)
        self.assertEqual(self.stored(), before, "all of it or nothing")
        self.patch_task(self.p, sub, status="canceled", revision=1)
        self.ok(self.commit(v, *new, take=["#1:title", "#2:status"]), 201)
        t = self.all("tasks")["#2"]
        self.assertEqual((t["status"], t["completion_note"]), ("done", "Closed on GitHub on 2031-05-01."))
        # Opened again on GitHub.
        self.bring(issue(2, "Draw the map", labels=(), updated_at="2031-06-01T10:00:00Z"), take=["#2:status"])
        self.assertEqual(self.all("tasks")["#2"]["status"], "not_started")

    def test_reopened_on_github_clears_the_verification(self):
        self.bring(issue(1, **{**closed("not_planned"), "updated_at": LATER}), take=["#1:status"])
        self.assertEqual(self.all("issues")["#1"]["status"], "will_not_fix")
        self.bring(issue(1, updated_at=LAST), take=["#1:status"])
        x = self.all("issues")["#1"]
        self.assertEqual((x["status"], x["verification"]), ("open", None))

    def test_a_note_of_how_it_was_checked_is_not_lost_unseen(self):
        """Taking "open" from GitHub drops the verification, so the preview says so first."""
        self.edit("issues", "#1", status="verified", verification="Checked in build 5")
        shut = issue(1, **closed())
        self.assertEqual(self.ok(self.check(shut))["changes"], [])
        self.bring(shut, issue(9))
        v = self.ok(self.check(issue(1, updated_at=LATER)))
        self.assertEqual(self.fields(v)["#1:status"][:2], ("verified", "open"))
        self.assertIn("Checked in build 5", v["changes"][0]["notes"][0])

    def test_an_item_stays_what_it_is(self):
        """Other rules or labels never make a second record of it."""
        rules = {**RULES, "labels": {}, "others": "issue", "closed": "leave_out"}
        v = self.ok(self.check(issue(1, labels=()), issue(2, "Draw the map", labels=("bug",)), rules=rules))
        self.assertEqual((v["new"], v["unchanged"]), ([], 2))

    def test_an_older_file_is_not_taken_for_a_change(self):
        self.bring(issue(1, "Newer", updated_at=LATER), take=["#1:title"])
        v = self.ok(self.check(*self.first))
        self.assertEqual((v["older"], v["changes"], v["unchanged"]), (1, [], 2))
        self.assertEqual(self.all("issues")["#1"]["title"], "Newer")

    def test_what_was_archived_here_stays_archived(self):
        x = self.all("issues")["#1"]
        self.ok(self.c.delete(f"{self.url}/issues/{x['id']}", params={"revision": x["revision"]}))
        v = self.ok(self.check(issue(1, "Changed", updated_at=LATER)))
        self.assertEqual((v["new"], v["changes"], v["left_out"][0]["reason"]), ([], [], "It was archived here"))

    def test_what_changed_since_the_preview_is_not_imported(self):
        new = [issue(1, "Theirs", updated_at=LATER)]
        v = self.ok(self.check(*new))
        says = self.refused(self.commit(v, issue(1, "Other", updated_at=LATER)), status=409)
        self.assertIn("changed since the check", says)
        self.refused(self.commit(v, *new, rules={**RULES, "others": "issue"}), status=409)
        self.edit("issues", "#1", severity="critical")
        self.refused(self.commit(v, *new, take=["#1:title"]), status=409)
        v = self.ok(self.check(*new))
        self.refused(self.commit(v, *new, take=["#1:status"]), "take")
        self.ok(self.commit(v, *new, take=["#1:title"]), 201)
        self.refused(self.commit(v, *new, take=["#1:title"]), status=409)

    def test_a_failure_leaves_nothing_behind(self):
        new = [issue(1, "Theirs", updated_at=LATER), issue(8)]
        v = self.ok(self.check(*new))
        before = self.stored()
        with mock.patch.object(backups, "backup", side_effect=OSError("disk full")):
            self.assertEqual(self.commit(v, *new, take=["#1:title"]).status_code, 500)
        self.assertEqual(self.stored(), before)

        def insert(c, table, d, real=github.insert):
            if table == "imports":
                raise RuntimeError("crash")
            real(c, table, d)

        with mock.patch.object(github, "insert", insert):
            self.assertEqual(self.commit(v, *new, take=["#1:title"]).status_code, 500)
        self.assertEqual(self.stored(), before)

    def test_two_imports_at_once_make_no_duplicates(self):
        new = [issue(20), issue(21, labels=())]
        v = self.ok(self.check(*new))
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(self.commit(v, *new).status_code)) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(answers), [201, 409, 409])
        self.assertEqual((len(self.all("issues")), len(self.all("tasks"))), (2, 2))


class FileTests(GithubCase):
    def test_pages_one_after_another_or_inside_a_list(self):
        for raw in (
            pages([issue(1)], [issue(2)]),
            json.dumps([[issue(1)], [issue(2)]]).encode(),
            b"\xef\xbb\xbf" + pages([issue(1), issue(2)]),
        ):
            self.assertEqual(self.ok(self.check(raw=raw))["issues"], 2)

    def test_an_item_on_two_pages_counts_once_as_it_was_last(self):
        v = self.ok(self.check(issue(1, "New", updated_at=LATER), issue(1, "Old")))
        self.assertEqual([x["title"] for x in v["new"]], ["New"])

    def test_files_that_are_refused(self):
        bad = [
            (b"[]", "no issues"),
            (b" ", "no issues"),
            (b"{", "not complete JSON"),
            (pages([issue(1)])[:-5], "not complete JSON"),
            (b"[" * 100_000, "not complete JSON"),
            (pages([issue(1)]).decode().encode("utf-16"), "UTF-8"),
            (b'{"message":"Not Found","status":"404"}', "Entry 1"),
            (b"[1]", "Entry 1"),
            (pages([issue(1), issue(2, repo="other/game")]), "two repositories"),
            (pages([issue(1, milestone=milestone(1, repo="other/game"))]), "two repositories"),
            (pages([1] * (github.MAX_ITEMS + 1)), "At most 5000"),
        ]
        for change in (
            {"number": 2},
            {"number": True},
            {"title": ""},
            {"title": "x" * 501},
            {"title": None},
            {"title": "\ud800"},
            {"labels": ({"name": "\ud800"},)},
            {"labels": ({"name": 5},)},
            {"body": 5},
            {"state": "deleted"},
            {"updated_at": "yesterday"},
            {"updated_at": "2031-02-30T10:00:00Z"},
            {"html_url": "javascript:alert(1)"},
            {"html_url": "https://github.com.evil.example/example-studio/example-game/issues/1"},
            {"milestone": issue(5)},
            {"milestone": milestone(1, due_on="9999-01-01T00:00:00Z")},
        ):
            entry = {**issue(1), **change}
            bad.append((pages([entry]), "Entry 1"))
        for raw, says in bad:
            with self.subTest(raw=raw[:60], says=says):
                self.assertIn(says, self.refused(self.check(raw=raw), "content"))
        for content in ("", "not base64!"):
            self.refused(self.c.post(f"{self.url}/github-import/preview", json={"content": content}), "content")
        with mock.patch.object(github, "MAX_FILE", 10):
            self.refused(self.check(issue(1)), "content", 413)

    def test_bad_rules(self):
        for rules in ({}, {**RULES, "others": "drop"}, {**RULES, "labels": {"bug": "milestone"}}, {**RULES, "x": 1}):
            self.refused(self.check(issue(1), rules=rules), "rules")

    def test_texts_are_only_texts(self):
        self.bring(issue(1, "<img src=x onerror=alert(1)>", body="'; DROP TABLE issues; --"))
        x = self.all("issues")["#1"]
        self.assertEqual((x["title"], x["reproduction"]), ("<img src=x onerror=alert(1)>", "'; DROP TABLE issues; --"))


class ScopeTests(GithubCase):
    def test_projects_and_repositories_are_apart(self):
        self.bring(issue(1))
        other = f"/api/v1/projects/{self.project('Other')}"
        theirs = issue(1, "Theirs", updated_at=LATER)
        v = self.ok(self.check(theirs, rules=None, url=other))
        self.assertIsNone(v["rules"], "the rules of another project are not shown")
        v = self.ok(self.check(theirs, url=other))
        self.assertEqual((len(v["new"]), v["changes"]), (1, []))
        self.ok(self.commit(v, theirs, url=other), 201)
        self.assertEqual(self.all("issues")["#1"]["title"], "Map has no legend")
        # The same number in another repository is another issue. Capitals in the name are not.
        v = self.ok(self.check(issue(1, repo="example-studio/tools")))
        self.assertEqual(len(v["new"]), 1)
        v = self.ok(self.check(issue(1, repo=REPO.upper())))
        self.assertEqual(v["unchanged"], 1)

    def test_a_missing_or_archived_project(self):
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        for url in (self.url, "/api/v1/projects/nope"):
            self.assertEqual(self.check(issue(1), url=url).status_code, 404)
            self.assertEqual(self.commit({"digest": "x"}, issue(1), url=url).status_code, 404)

    def test_backup_and_restore_keep_what_github_had(self):
        self.bring(issue(1))
        name = self.c.post("/api/v1/backups", json={}).json()["filename"]
        self.bring(issue(1, "Later", updated_at=LATER), take=["#1:title"])
        staged = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))["restore_id"]
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": staged, "confirm": "RESTORE"}))
        v = self.ok(self.check(issue(1, "Later", updated_at=LATER)))
        self.assertEqual(self.fields(v)["#1:title"], ("Map has no legend", "Later", False, True))

    def test_the_audit_log_says_what_was_updated_but_not_the_texts(self):
        self.bring(issue(1))
        self.bring(issue(1, "Secret plan", updated_at=LATER), take=["#1:title"])
        found = self.sql("SELECT detail_json FROM audit_events WHERE action='github.imported' ORDER BY rowid")
        first, second = (json.loads(x) for (x,) in found)
        self.assertEqual((first["issues"], first["updated"]), (1, []))
        self.assertEqual([(x["item"], x["fields"]) for x in second["updated"]], [("#1", ["title"])])
        self.assertNotIn("Secret plan", json.dumps(second))

    def test_the_largest_file(self):
        entries = [issue(n, f"Issue {n}", labels=("bug",) if n % 2 else ()) for n in range(1, github.MAX_ITEMS + 1)]
        self.assertEqual(self.bring(*entries)["issues"], 2500)
        self.assertEqual(self.ok(self.check(*entries))["unchanged"], 5000)
