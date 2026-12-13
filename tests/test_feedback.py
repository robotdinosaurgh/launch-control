"""LC-13c (D-057): feedback. The original text is kept, duplicates are found, and the review, themes and links are made by
hand."""

import json
import threading

from support import AppTestCase
from launch_control import repository, state

DAY = "2026-05-04"
TEXT = "  I lost my run after accidentally ending turn.\r\n\r\nGreat game otherwise! <b>10/10</b> ü\n"


class FeedbackCase(AppTestCase):
    data_subdir = "data folder ü"

    def setUp(self):
        super().setUp()
        self.p = self.project("Synthetic Game")
        self.url = f"/api/v1/projects/{self.p}"

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual([f["field"] for f in r.json()["field_errors"]], [field] if field else [])
        return r.json()

    def post(self, text=TEXT, base=None, today=None, **body):
        body = {"source": "Steam review", "original_text": text, **body}
        return self.c.post(f"{base or self.url}/feedback", json=body, params={"today": today} if today else {})

    def add(self, text=TEXT, **body):
        return self.ok(self.post(text, **body), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/feedback/{i}"))

    def patch(self, i, today=None, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/feedback/{i}", json=body, params={"today": today} if today else {})

    def remove(self, i):
        return self.c.delete(f"{self.url}/feedback/{i}", params={"revision": self.get(i)["revision"]})

    def remove_text(self, i):
        return self.c.post(f"{self.url}/feedback/{i}/remove-text", json={"revision": self.get(i)["revision"]})

    def ids(self, **params):
        return [x["id"] for x in self.all_items(f"{self.url}/feedback", **params)]

    def summary(self):
        return self.ok(self.c.get(f"{self.url}/feedback-summary"))

    def theme(self, title, url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/themes", json={"title": title, **body}), 201)["id"]

    def themes(self, **params):
        return self.all_items(f"{self.url}/themes", **params)

    def issue(self, title="Save is lost", url=None):
        return self.ok(self.c.post(f"{url or self.url}/issues", json={"title": title}), 201)["id"]

    def audits(self):
        with repository.db() as c:
            found = repository.rows(
                c, "SELECT action,detail_json FROM audit_events WHERE project_id=? ORDER BY rowid", (self.p,)
            )
        return [(r["action"], json.loads(r["detail_json"])) for r in found]


class OriginalTextTests(FeedbackCase):
    def test_the_text_is_kept_exactly_and_never_edited(self):
        i = self.add(
            source_id="r-1",
            url="https://example.com/r/1",
            received_date=DAY,
            build="0.4",
            language="en",
            author_label="Player A",
            visibility="public",
        )
        x = self.get(i)
        self.assertEqual(x["original_text"], TEXT)
        self.assertEqual((x["source"], x["source_id"], x["received_date"]), ("Steam review", "r-1", DAY))
        self.assertEqual((x["author_label"], x["visibility"], x["status"]), ("Player A", "public", "new"))
        self.assertEqual((x["categories"], x["sentiment"], x["severity"]), ([], None, None))
        self.refused(self.patch(i, original_text="Great game!"), "original_text")
        self.ok(self.patch(i, categories=["bug"], sentiment="negative", build="0.5", source="Discord"))
        self.assertEqual(self.get(i)["original_text"], TEXT)

    def test_a_text_is_needed_and_has_a_limit(self):
        for text in ("", " \n\t", None, 5, "x" * 20_001):
            with self.subTest(text=str(text)[:5]):
                self.refused(self.post(text), "original_text")
        self.refused(self.post(source=" "), "source")
        self.refused(self.post(url="javascript:alert(1)"), "url")
        self.assertEqual(len(self.get(self.add("x" * 20_000))["original_text"]), 20_000)

    def test_a_day_cannot_be_in_the_future(self):
        self.refused(self.post(received_date="2026-05-05", today=DAY), "received_date")
        i = self.add(received_date=DAY, today=DAY)
        self.refused(self.patch(i, received_date="2026-05-05", today=DAY), "received_date")
        self.ok(self.patch(i, build="2", today="2026-05-01"))  # the day was not changed, so it is not checked again

    def test_removing_the_text_for_privacy(self):
        secret = "Anna Example wrote this unmistakable sentence. " * 200
        t = self.theme("Saves")
        i = self.add(secret, source_id="r-9", url="https://example.com/anna", author_label="Anna", received_date=DAY)
        self.ok(self.patch(i, categories=["bug"], severity="major", theme_ids=[t]))
        database = state.DATA / "workspace.sqlite"
        self.assertIn(b"unmistakable sentence", database.read_bytes())
        self.ok(self.remove_text(i))
        x = self.get(i)
        self.assertEqual((x["original_text"], x["text_removed"]), ("", True))
        self.assertEqual((x["source_id"], x["url"], x["author_label"]), (None, None, None))
        self.assertEqual((x["source"], x["received_date"], x["severity"]), ("Steam review", DAY, "major"))
        self.assertEqual(self.themes()[0]["reports"], 1)
        with repository.db() as c:
            dump = "\n".join(c.iterdump())
        for gone in ("unmistakable", "Anna", "r-9"):
            self.assertNotIn(gone, dump)
        self.assertFalse(b"unmistakable sentence" in database.read_bytes(), "a copy is left in the database file")
        self.refused(self.remove_text(i), None, 409)
        # Two removed texts are not the same text.
        j = self.add("Another one")
        self.ok(self.remove_text(j))
        self.assertEqual((self.get(i)["same_text"], self.get(j)["same_text"]), (0, 0))


class DuplicateTests(FeedbackCase):
    def test_one_id_in_one_source_is_one_report(self):
        i = self.add(source_id="r-1")
        for body in ({}, {"text": "Edited later"}, {"source": "steam REVIEW"}, {"same_text_ok": True}):
            with self.subTest(body=body):
                self.assertIn(
                    "already recorded", self.refused(self.post(source_id="r-1", **body), "source_id")["message"]
                )
        other = self.add("Other", source="Discord", source_id="r-1")  # another source counts for itself
        self.refused(self.patch(other, source="Steam review"), "source_id")
        self.refused(self.patch(self.add("Third"), source_id="r-1"), "source_id")
        self.assertEqual(self.get(i)["revision"], 1)

    def test_the_same_text_asks_the_user(self):
        self.add("Great game", received_date=DAY)
        for same in ("Great game", " great\n GAME ", "Ｇreat game"):
            with self.subTest(text=same):
                r = self.refused(self.post(same, source="Discord"), "original_text", 409)
                self.assertEqual(r["code"], "same_text")
                self.assertIn(f"Steam review, {DAY}", r["message"])
        self.assertEqual(self.summary()["reports"], 1)
        i = self.add("Great game", source="Discord", same_text_ok=True)
        self.assertEqual(self.get(i)["same_text"], 1)
        self.assertIn("and 1 more", self.refused(self.post("great game"), "original_text", 409)["message"])
        self.add("Great game!")

    def test_different_ids_in_one_source_are_different_reports(self):
        self.add("Great game", source_id="r-1")
        i = self.add("Great game", source_id="r-2")
        self.assertEqual(self.get(i)["same_text"], 1)
        self.refused(self.post("Great game"), "original_text", 409)
        self.refused(self.post("Great game", source="Discord", source_id="r-3"), "original_text", 409)

    def test_the_same_report_twice_at_once_is_recorded_once(self):
        for body in ({"source_id": "r-1"}, {"text": "No ID"}):
            got = []
            threads = [threading.Thread(target=lambda: got.append(self.post(**body).status_code)) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            with self.subTest(body=body):
                self.assertEqual(got.count(201), 1)

    def test_a_mistake_can_be_archived_and_entered_again(self):
        i = self.add("Wrong part of the text", source_id="r-1")
        self.ok(self.remove(i))
        self.assertEqual(self.c.get(f"{self.url}/feedback/{i}").status_code, 404)
        self.add("Wrong part of the text", source_id="r-1")
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["feedback"]
        self.assertEqual([r["original_text"] for r in exported], ["Wrong part of the text"] * 2)
        self.assertIn(("feedback.archived", {"source": "Steam review", "source_id": "r-1"}), self.audits())


class ReviewTests(FeedbackCase):
    def test_sentiment_and_severity_are_separate(self):
        i = self.add()
        self.ok(self.patch(i, categories=["praise", "bug"], sentiment="positive", severity="critical"))
        x = self.get(i)
        self.assertEqual((x["categories"], x["sentiment"], x["severity"]), (["bug", "praise"], "positive", "critical"))
        self.ok(self.patch(i, sentiment=None))
        x = self.get(i)
        self.assertEqual((x["categories"], x["sentiment"], x["severity"]), (["bug", "praise"], None, "critical"))
        for body in (
            {"categories": ["rant"]},
            {"categories": ["bug", "bug"]},
            {"sentiment": "angry"},
            {"status": None},
        ):
            with self.subTest(body=body):
                self.refused(
                    self.patch(i, **body), next(iter(body)) + (".0" if body == {"categories": ["rant"]} else "")
                )

    def test_a_status_about_an_action_needs_one(self):
        i = self.add()
        for status in ("proposed", "approved", "verified"):
            self.refused(self.patch(i, status=status), "proposed_action")
        self.ok(self.patch(i, status="approved", proposed_action="Investigate a confirmation"))
        self.refused(self.patch(i, proposed_action=None), "proposed_action")
        self.refused(self.patch(i, status="verified"), "review_note")
        self.ok(self.patch(i, status="verified", review_note="Asked again after 0.5"))
        self.refused(self.patch(i, review_note=" "), "review_note")
        self.ok(self.patch(self.add("Nice"), status="no_action"))

    def test_the_review_is_one_analysis_and_the_audit_log_has_no_texts(self):
        i = self.add("Secret text", author_label="Anna")
        self.ok(self.patch(i, status="proposed", severity="minor", proposed_action="Ask Anna"))
        rev = self.get(i)["revision"]
        self.ok(self.patch(i, status="proposed", severity="minor", proposed_action="Ask Anna"))
        self.assertEqual(self.get(i)["revision"], rev)  # nothing changed, so nothing is written
        self.ok(self.patch(i, status="approved", review_note="Anna again"))
        with repository.db() as c:
            found = repository.rows(c, "SELECT provider,disposition,feedback_id,model_version,revision FROM analyses")
        want = {"provider": "manual", "disposition": "approved", "feedback_id": i, "model_version": None, "revision": 2}
        self.assertEqual(found, [want])
        self.assertEqual(
            self.audits(),
            [
                (
                    "feedback.reviewed",
                    {
                        "before": {"severity": None, "status": "new"},
                        "after": {"severity": "minor", "status": "proposed"},
                    },
                ),
                ("feedback.reviewed", {"before": {"status": "proposed"}, "after": {"status": "approved"}}),
            ],
        )

    def test_a_refused_edit_changes_nothing(self):
        i = self.add()
        self.refused(self.patch(i, severity="major", theme_ids=["nope"]), "theme_ids")
        x = self.get(i)
        self.assertEqual((x["severity"], x["revision"]), (None, 1))
        self.assertEqual(self.db_count("analyses"), 0)
        self.assertEqual(self.audits(), [])

    def test_stale_and_simultaneous_edits(self):
        i, got = self.add(), []
        threads = [
            threading.Thread(target=lambda s=s: got.append(self.patch(i, severity=s, revision=1).status_code))
            for s in ("major", "minor", "trivial")
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [200, 409, 409])
        self.assertEqual(self.c.delete(f"{self.url}/feedback/{i}", params={"revision": 1}).status_code, 409)
        self.assertEqual(self.c.post(f"{self.url}/feedback/{i}/remove-text", json={"revision": 1}).status_code, 409)
        self.assertEqual(self.get(i)["original_text"], TEXT)

    def test_a_task_is_made_only_for_an_approved_action(self):
        i = self.add()
        url = f"{self.url}/feedback/{i}/task"
        self.ok(self.patch(i, status="proposed", proposed_action="Investigate a confirmation\nbefore ending a turn"))
        self.refused(self.c.post(url, json={"title": "Confirm", "revision": 2}), None, 409)
        self.assertEqual(self.db_count("tasks"), 0, "reviewing never makes a task")
        first = self.task(self.p, title="Existing")
        self.ok(self.patch(i, status="approved", task_ids=[first]))
        self.refused(self.c.post(url, json={"title": " ", "revision": 3}), "title")
        self.assertEqual(self.c.post(url, json={"title": "Confirm", "revision": 2}).status_code, 409)
        t = self.ok(self.c.post(url, json={"title": "Confirm", "revision": 3}), 201)["id"]
        made = self.get_task(self.p, t)
        self.assertEqual((made["title"], made["status"]), ("Confirm", "not_started"))
        self.assertEqual(made["description"], "Investigate a confirmation\nbefore ending a turn")
        x = self.get(i)
        self.assertEqual([y["id"] for y in x["tasks"]], [first, t])
        self.assertEqual((x["original_text"], x["status"], x["revision"]), (TEXT, "approved", 4))
        self.assertEqual(self.db_count("tasks"), 2)


class ListTests(FeedbackCase):
    def test_order_and_filters(self):
        t = self.theme("Turns")
        old = self.add("ÜBER hard", received_date="2026-04-01", build="0.3")
        undated = self.add("No day", source="Discord", author_label="Player B")
        new = self.add("Lost run", received_date="2026-05-02")
        done = self.add("Nice", received_date="2026-06-01", source="Discord", source_id="m-77")
        self.ok(self.patch(old, categories=["balance", "bug"], sentiment="negative", theme_ids=[t]))
        self.ok(self.patch(done, categories=["praise"], sentiment="positive", status="no_action", review_note="Thanks"))
        order = [new, old, undated, done]
        for limit in (1, 3, 100):
            with self.subTest(limit=limit):
                self.assertEqual(self.ids(limit=limit), order)
        for params, want in [
            ({"source": "Discord"}, [undated, done]),
            ({"category": "bug"}, [old]),
            ({"category": "unclear"}, []),
            ({"sentiment": "negative"}, [old]),
            ({"status": "new"}, [new, old, undated]),
            ({"status": "no_action"}, [done]),
            ({"theme": t}, [old]),
            ({"theme": "nope"}, []),
            ({"q": "über"}, [old]),
            ({"q": "PLAYER b"}, [undated]),
            ({"q": "m-77"}, [done]),
            ({"q": "thanks"}, [done]),
            ({"q": "nothing like it"}, []),
        ]:
            with self.subTest(params=params):
                self.assertEqual(self.ids(**params), want)
        self.assertEqual(self.c.get(f"{self.url}/feedback", params={"category": "rant"}).status_code, 422)

    def test_critical_feedback_without_an_issue_stands_out(self):
        a, b, plain = self.add("A"), self.add("B"), self.add("C")
        self.ok(self.patch(a, severity="critical", sentiment="positive"))
        self.ok(self.patch(b, severity="critical", status="no_action"))  # the user decided
        issue = self.issue()
        self.assertEqual(self.summary()["critical_unlinked"], 1)
        self.assertEqual(self.ids(critical_unlinked=True), [a])
        self.assertEqual(self.ids(critical_unlinked=False), [plain, b])
        self.ok(self.patch(a, issue_ids=[issue]))
        self.assertEqual(self.summary()["critical_unlinked"], 0)
        self.ok(self.c.delete(f"{self.url}/issues/{issue}", params={"revision": 1}))
        self.assertEqual(self.summary()["critical_unlinked"], 1)

    def test_summary(self):
        self.assertEqual(self.summary(), {"reports": 0, "unreviewed": 0, "critical_unlinked": 0, "sources": []})
        self.add("A", source="Email")
        self.add("B", source="Discord")
        self.ok(self.patch(self.add("C", source="DISCORD"), status="no_action"))
        self.ok(self.remove(self.add("D", source="Forum")))
        s = self.summary()
        self.assertEqual((s["reports"], s["unreviewed"]), (3, 2))
        self.assertEqual(s["sources"], [{"source": "Discord", "count": 2}, {"source": "Email", "count": 1}])


class ThemeTests(FeedbackCase):
    def test_a_theme_says_what_it_is_based_on(self):
        few, many, empty = self.theme("Few"), self.theme("Many", description="Turns"), self.theme("Empty")
        for n, (source, day, sentiment) in enumerate(
            [
                ("Discord", "2026-05-02", "negative"),
                ("Steam", "2026-03-01", "positive"),
                ("Steam", None, None),
                ("Email", "2026-04-01", "negative"),
            ]
        ):
            i = self.add(f"Report {n}", source=source, received_date=day)
            self.ok(self.patch(i, sentiment=sentiment, theme_ids=[many, few] if n == 0 else [many] if n < 3 else []))
        self.ok(self.patch(gone := self.add("Archived"), theme_ids=[many]))
        self.ok(self.remove(gone))
        found = self.themes()
        self.assertEqual([t["id"] for t in found], [many, few, empty])
        self.assertEqual([t["id"] for t in self.themes(limit=1)], [many, few, empty])
        t = found[0]
        self.assertEqual((t["description"], t["reports"], t["sample"]), ("Turns", 3, 4))
        self.assertEqual((t["first_day"], t["last_day"], t["undated"]), ("2026-03-01", "2026-05-02", 1))
        self.assertEqual(t["sources"], [{"source": "Steam", "count": 2}, {"source": "Discord", "count": 1}])
        self.assertEqual(t["sentiments"], {"positive": 1, "mixed": 0, "negative": 1, "unknown": 1})
        t = found[2]
        self.assertEqual((t["reports"], t["first_day"], t["sources"]), (0, None, []))

    def test_names_are_unique_and_archiving_keeps_the_reports(self):
        a, b = self.theme("Saves"), self.theme("Turns")
        self.refused(self.c.post(f"{self.url}/themes", json={"title": " SAVES "}), "title")
        self.refused(self.c.patch(f"{self.url}/themes/{b}", json={"title": "saves", "revision": 1}), "title")
        self.ok(self.c.patch(f"{self.url}/themes/{a}", json={"title": "SAVES", "revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/themes/{a}", json={"title": "X", "revision": 1}).status_code, 409)
        i = self.add()
        self.ok(self.patch(i, theme_ids=[b, a]))
        self.assertEqual([t["title"] for t in self.get(i)["themes"]], ["SAVES", "Turns"])
        self.ok(self.c.delete(f"{self.url}/themes/{a}", params={"revision": 2}))
        self.assertEqual([t["title"] for t in self.get(i)["themes"]], ["Turns"])
        self.refused(self.patch(i, theme_ids=[a]), "theme_ids")
        self.ok(self.patch(i, theme_ids=[]))
        self.assertEqual(self.get(i)["themes"], [])
        self.theme("Saves")


class ScopeTests(FeedbackCase):
    def test_links_stay_in_the_project(self):
        other = f"/api/v1/projects/{self.project('B')}"
        i, issue = self.add(), self.issue()
        self.ok(self.patch(i, issue_ids=[issue], task_ids=[self.task(self.p)]))
        for field, foreign in (
            ("issue_ids", self.issue("theirs", other)),
            ("theme_ids", self.theme("theirs", other)),
            ("task_ids", self.task(other.rsplit("/", 1)[1])),
        ):
            for wanted in ([foreign], ["nope"]):
                with self.subTest(field=field, wanted=wanted):
                    self.refused(self.patch(i, **{field: wanted}), field)
        x = self.get(i)
        self.assertEqual(([y["id"] for y in x["issues"]], len(x["tasks"])), ([issue], 1))

    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        i, t = self.add(source_id="r-1"), self.theme("Saves")
        self.ok(self.patch(i, status="approved", proposed_action="x", theme_ids=[t]))
        for r in (
            self.c.get(f"{other}/feedback/{i}"),
            self.c.patch(f"{other}/feedback/{i}", json={"build": "x", "revision": 2}),
            self.c.delete(f"{other}/feedback/{i}", params={"revision": 2}),
            self.c.post(f"{other}/feedback/{i}/remove-text", json={"revision": 2}),
            self.c.post(f"{other}/feedback/{i}/task", json={"title": "x", "revision": 2}),
            self.c.patch(f"{other}/themes/{t}", json={"title": "x", "revision": 1}),
            self.c.delete(f"{other}/themes/{t}", params={"revision": 1}),
            self.post(base="/api/v1/projects/nope"),
            self.c.post("/api/v1/projects/nope/themes", json={"title": "x"}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.all_items(f"{other}/feedback"), [])
        self.assertEqual(self.all_items(f"{other}/feedback", theme=t), [])
        self.assertEqual(self.all_items(f"{other}/themes"), [])
        self.ok(self.post(base=other, source_id="r-1"), 201)  # neither the ID nor the text is known there
        self.assertEqual(self.get(i)["revision"], 2)

    def test_an_archived_project_refuses(self):
        i = self.add()
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/feedback/{i}", json={"build": "1", "revision": 1}).status_code, 404)
        self.assertEqual(self.c.post(f"{self.url}/feedback/{i}/remove-text", json={"revision": 1}).status_code, 404)

    def test_the_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["feedback"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["feedback"])

    def test_backup_and_restore_keep_everything(self):
        i, t, issue = self.add(), self.theme("Saves"), self.issue()
        self.ok(self.patch(i, categories=["bug"], severity="major", theme_ids=[t], issue_ids=[issue]))
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch(i, categories=[], severity=None, theme_ids=[], issue_ids=[]))
        self.ok(self.remove_text(i))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        x = self.get(i)
        self.assertEqual((x["original_text"], x["categories"], x["severity"]), (TEXT, ["bug"], "major"))
        self.assertEqual(([y["id"] for y in x["themes"]], [y["id"] for y in x["issues"]]), ([t], [issue]))
