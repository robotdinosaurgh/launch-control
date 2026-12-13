"""LC-13b (D-056): playtests. Observed apart from reported, the sample size, linked issues and the redacted report."""

import json
import threading
import time

from support import AppTestCase
from launch_control import repository
from launch_control.services.redaction import Redactor

DAY = "2026-05-04"


class PlaytestCase(AppTestCase):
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
        return r.json()["message"]

    def post(self, url=None, today=None, **body):
        params = {"today": today} if today else {}
        return self.c.post(f"{url or self.url}/playtests", json=body, params=params)

    def add(self, code="T-01", url=None, **body):
        return self.ok(self.post(url, **{"session_date": DAY, "tester_code": code, **body}), 201)["id"]

    def issue(self, title="Save is lost", url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/issues", json={"title": title, **body}), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/playtests/{i}"))

    def patch(self, i, today=None, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/playtests/{i}", json=body, params={"today": today} if today else {})

    def remove(self, i):
        return self.c.delete(f"{self.url}/playtests/{i}", params={"revision": self.get(i)["revision"]})

    def ids(self, **params):
        return [x["id"] for x in self.all_items(f"{self.url}/playtests", **params)]

    def summary(self, **params):
        return self.ok(self.c.get(f"{self.url}/playtest-summary", params=params))

    def report(self, **body):
        return self.ok(self.c.post(f"{self.url}/playtest-report", json=body))

    def audits(self):
        with repository.db() as c:
            found = c.execute(
                "SELECT action,detail_json FROM audit_events WHERE entity_type='playtest' ORDER BY rowid"
            ).fetchall()
        return [(r[0], json.loads(r[1])) for r in found]


class RecordTests(PlaytestCase):
    FULL = {
        "session_date": DAY,
        "build": "0.4.1-ü",
        "tester_code": "T-07",
        "consent_note": "Agreed to notes",
        "hypothesis": "Do they find the map?",
        "observed": "Opened the map after 3 minutes\nthen got lost",
        "duration_minutes": 45,
        "replay": False,
        "reported": "“The map was easy”",
        "rating": 4,
    }

    def test_every_field_is_kept_and_observed_stays_apart_from_reported(self):
        i = self.issue(severity="major")
        x = self.get(self.ok(self.post(**self.FULL, issue_ids=[i]), 201)["id"])
        self.assertEqual({k: x[k] for k in self.FULL}, self.FULL)
        self.assertEqual(x["issues"], [{"id": i, "title": "Save is lost", "severity": "major", "status": "open"}])
        self.ok(self.patch(x["id"], reported="Changed her mind"))
        y = self.get(x["id"])
        self.assertEqual((y["observed"], y["reported"]), (self.FULL["observed"], "Changed her mind"))

    def test_what_nobody_noted_stays_unknown(self):
        x = self.get(self.add())
        for k in ("consent_note", "observed", "reported", "duration_minutes", "replay", "rating", "build"):
            self.assertIsNone(x[k], k)
        self.ok(self.patch(x["id"], replay=False))
        self.assertIs(self.get(x["id"])["replay"], False)
        self.ok(self.patch(x["id"], replay=None))
        self.assertIsNone(self.get(x["id"])["replay"])

    def test_bad_input_changes_nothing(self):
        i = self.add()
        bad = [("rating", 0), ("rating", 6), ("rating", 4.5), ("duration_minutes", 0), ("duration_minutes", 1441)]
        bad += [("replay", "yes"), ("replay", 1), ("session_date", "2026-02-30"), ("build", "x" * 501)]
        bad += [("observed", "x" * 20_001), ("issues", []), ("project_id", "x")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                body = {"session_date": DAY, "tester_code": "T1", field: value}
                self.refused(self.post(**body), field)
        self.assertEqual((self.get(i)["revision"], self.ids()), (1, [i]))

    def test_a_tester_code_is_no_name_or_address(self):
        for code in (
            "Anna",
            "Anna Example",
            "anna1@example.com",
            "T 07",
            "07",
            "T-",
            "-T7",
            "T--7",
            "Jörg1",
            "T7" * 21,
        ):
            with self.subTest(code=code):
                self.refused(self.post(session_date=DAY, tester_code=code), "tester_code")
        for code in ("T7", "t-07", "A1_b2", "2026-T7"):
            with self.subTest(code=code):
                self.add(code)

    def test_a_session_that_took_place_needs_a_tester_and_a_day_that_has_come(self):
        self.refused(self.post(session_date=DAY), "tester_code")
        self.refused(self.post(session_date=DAY, tester_code=" "), "tester_code")
        self.refused(self.post(session_date="2026-05-05", tester_code="T1", today=DAY), "session_date")
        i = self.add()
        self.refused(self.patch(i, tester_code=None), "tester_code")
        self.refused(self.patch(i, session_date="2026-05-05", today=DAY), "session_date")
        self.ok(self.patch(i, build="2", today="2026-05-03"))  # the day was not changed, so it is not checked again

    def test_a_planned_session_has_no_results(self):
        self.refused(self.post(build="1"), "session_date")
        for k, v in (("observed", "x"), ("reported", "x"), ("duration_minutes", 5), ("replay", False), ("rating", 1)):
            with self.subTest(field=k):
                self.refused(self.post(hypothesis="Is it fun?", **{k: v}), "session_date")
        i = self.ok(self.post(hypothesis="Is it fun?"), 201)["id"]
        self.ok(self.patch(i, session_date=DAY, tester_code="T1", observed="Laughed"))
        self.refused(self.patch(i, session_date=None), "session_date")
        self.assertEqual(self.get(i)["hypothesis"], "Is it fun?")

    def test_stale_and_simultaneous_edits(self):
        i, got = self.add(), []
        threads = [
            threading.Thread(target=lambda n=n: got.append(self.patch(i, rating=n, revision=1).status_code))
            for n in (1, 2, 3)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(got), [200, 409, 409])
        self.assertEqual(self.c.delete(f"{self.url}/playtests/{i}", params={"revision": 1}).status_code, 409)

    def test_the_audit_log_has_no_consent_text(self):
        i = self.add()
        self.ok(self.patch(i, consent_note="Anna Example agreed"))
        self.ok(self.patch(i, consent_note="Anna Example agreed", build="2"))
        self.ok(self.patch(i, consent_note=None))
        self.ok(self.remove(i))
        self.assertEqual(
            self.audits(),
            [
                ("playtest.consent_changed", {"before": False, "after": True}),
                ("playtest.consent_changed", {"before": True, "after": False}),
                ("playtest.archived", {"session_date": DAY, "build": "2", "tester_code": "T-01"}),
            ],
        )


class ListAndSampleTests(PlaytestCase):
    def test_order_and_filters(self):
        old = self.add("T1", session_date="2026-04-01", build="0.3", reported="ÜBER hard")
        new = self.add("T2", session_date="2026-05-02", build="0.4", consent_note="yes")
        same_day = self.add("T3", session_date="2026-05-02", build="0.4")
        planned = self.ok(self.post(hypothesis="Is the boss fair?", build="0.5"), 201)["id"]
        order = [planned, same_day, new, old]
        for limit in (1, 3, 100):
            with self.subTest(limit=limit):
                self.assertEqual(self.ids(limit=limit), order)
        for params, want in [
            ({"build": "0.4"}, [same_day, new]),
            ({"planned": True}, [planned]),
            ({"planned": False, "consent": False}, [same_day, old]),
            ({"consent": True}, [new]),
            ({"q": "über"}, [old]),
            ({"q": "boss"}, [planned]),
            ({"q": "t2"}, [new]),
            ({"q": "nothing like it"}, []),
        ]:
            with self.subTest(params=params):
                self.assertEqual(self.ids(**params), want)

    def test_every_figure_has_its_sample_size(self):
        self.add("T1", build="1", duration_minutes=30, replay=True, rating=5, consent_note="yes")
        self.add("t1", build="2", session_date="2026-05-06", duration_minutes=20, replay=False)
        self.add("T2", build="2", rating=2)
        self.add("T3", build="2", rating=2)
        self.ok(self.post(hypothesis="Later", build="3"), 201)
        self.ok(self.remove(self.add("T9", rating=1)))
        s = self.summary()
        self.assertEqual((s["sessions"], s["testers"], s["without_consent"]), (4, 3, 3))  # t1 is T1
        self.assertEqual((s["minutes"], s["timed"]), (50, 2))
        self.assertEqual((s["replayed"], s["replay_noted"]), (1, 2))
        self.assertEqual((s["ratings"], s["rated"]), ([0, 2, 0, 0, 1], 3))
        self.assertEqual(s["builds"], ["3", "2", "1"])
        s = self.summary(build="1")
        self.assertEqual((s["sessions"], s["testers"], s["rated"], s["builds"]), (1, 1, 1, ["3", "2", "1"]))

    def test_no_sessions_is_not_a_result(self):
        s = self.summary()
        self.assertEqual((s["sessions"], s["testers"], s["timed"], s["replay_noted"], s["rated"]), (0, 0, 0, 0, 0))
        self.assertEqual((s["ratings"], s["builds"]), ([0] * 5, []))


class ReportTests(PlaytestCase):
    def test_observed_and_reported_are_apart_and_the_sample_is_stated(self):
        i = self.issue("Map has no legend", severity="major", status="in_progress")
        self.add(
            "T-07",
            build="0.4",
            consent_note="Signed form 12",
            hypothesis="Do they find the map?",
            observed="Got lost",
            reported="It was easy",
            duration_minutes=1,
            replay=True,
            rating=4,
            issue_ids=[i],
        )
        self.add("T-02", session_date="2026-06-01", consent_note="yes")
        self.add("T-07", session_date="2026-06-02", consent_note="yes", rating=2)
        self.add("T-03", reported="No consent given")
        self.ok(self.post(hypothesis="Planned only"), 201)
        r = self.report()
        self.assertEqual((r["sessions"], r["testers"], r["left_out"], r["removed"]), (3, 2, 1, 0))
        self.assertRegex(r["filename"], r"^playtest-report-\d{8}\.txt$")
        head, first, second, third = r["text"].split("\n\nSession ")
        self.assertEqual(
            head.splitlines()[:9],
            [
                "Playtest report: Synthetic Game",
                "",
                "Build: all",
                "Months: 2026-05 to 2026-06",
                "Sample: 3 sessions with 2 testers",
                "Left out: 1 session without a consent note",
                "Time played: 1 minute (noted in 1 of 3 sessions)",
                "Observed, played again unasked: 1 of 1 (noted in 1 of 3 sessions)",
                "Reported, rating from 1 to 5: 2 from 1 session, 4 from 1 session (noted in 2 of 3 sessions)",
            ],
        )
        self.assertEqual(
            first.splitlines(),
            [
                "1: Tester 1, 2026-05, build 0.4, 1 minute",
                "  To find out",
                "    Do they find the map?",
                "  Observed",
                "    Got lost",
                "    Played again unasked: yes",
                "  Reported by the tester",
                "    It was easy",
                "    Rating: 4 of 5",
                "  Linked issues",
                "    Map has no legend (major, in progress)",
            ],
        )
        self.assertIn("2: Tester 2, 2026-06\n  Observed\n    Nothing noted", second)
        self.assertTrue(third.startswith("3: Tester 1, 2026-06"))
        for secret in ("T-07", "T-02", "Signed form", DAY, "No consent given", "Planned only"):
            self.assertNotIn(secret, r["text"])

    def test_one_build_and_no_consent_at_all(self):
        self.add("T1", build="1", consent_note="yes", observed="First")
        self.add("T2", build="2", observed="Second")
        r = self.report(build="1")
        self.assertIn("Build: 1\nMonths: 2026-05\nSample: 1 session with 1 tester\n", r["text"])
        self.assertEqual(r["left_out"], 0)
        for build in ("2", "nope"):
            self.refused(self.c.post(f"{self.url}/playtest-report", json={"build": build}), None, 409)

    def test_personal_details_are_removed_everywhere(self):
        i = self.issue("Anna's save is lost")
        self.add(
            "T1",
            build="for Anna",
            consent_note="yes",
            hypothesis="Ask anna about T2",
            observed="T1 sent the log from C:\\Users\\Anna Example\\game.log, then T3 and T9 joined. Planning took long",
            reported="Write to anna.example@example.com or @anna_plays,\nsee https://example.com/anna or call +49 170 1234567",
            issue_ids=[i],
        )
        self.add("T2", consent_note="yes")
        self.add("T3")  # no consent, so it has no number in the report
        self.ok(self.remove(self.add("T9", consent_note="yes")))
        r = self.report(remove=["Anna", "Ann", "Müler"])
        for gone in ("nna", "example", "@", "+49", "1234567", "T1", "T2", "T3", "T9"):
            self.assertNotIn(gone, r["text"], gone)
        self.assertIn("    Ask [removed] about Tester 2", r["text"])
        self.assertIn(
            "    Tester 1 sent the log from [removed]\\game.log, then [removed] and [removed] joined.", r["text"]
        )
        self.assertIn("Planning took long", r["text"])
        self.assertIn("    [removed]'s save is lost (unrated, open)", r["text"])
        self.assertEqual(r["not_found"], ["Ann", "Müler"])
        self.assertEqual(r["removed"], 10)

    def test_a_text_cannot_pass_for_a_part_of_the_report(self):
        self.add(consent_note="yes", reported="Fun\r\nSession 9: Tester 4\u2028  Observed\n\nEnd")
        lines = self.report()["text"].splitlines()
        self.assertEqual([x for x in lines if x.startswith("Session")], ["Session 1: Tester 1, 2026-05"])
        self.assertEqual(lines.count("  Observed"), 1)
        self.assertIn("    Session 9: Tester 4", lines)

    def test_nothing_is_stored_and_bad_words_are_refused(self):
        self.add(consent_note="yes", observed="Anna")

        def stored():
            with repository.db() as c:
                return "\n".join(c.iterdump())

        before = stored()
        self.report(remove=["Anna"])
        self.assertEqual(stored(), before)
        for words in (["  "], ["x" * 101], "Anna", ["a"] * 201, [None]):
            with self.subTest(words=str(words)[:20]):
                r = self.c.post(f"{self.url}/playtest-report", json={"remove": words})
                self.assertEqual(r.status_code, 422, r.text)


class RedactorTests(AppTestCase):
    def test_words(self):
        for text, words, want in [
            ("Anna Lee and Anna", ["Anna", "Anna  Lee"], "[removed] and [removed]"),
            ("ANNA, anna-lena, Annas, Hannah", ["anna"], "[removed], [removed]-lena, Annas, Hannah"),
            ("Jo\u0308rg met J\u00f6rg", ["J\u00f6rg"], "[removed] met [removed]"),
            ("Anna\nLee", ["Anna Lee"], "[removed]"),
            ("\u7530\u4e2d\u3055\u3093", ["\u7530\u4e2d"], "[removed]\u3055\u3093"),
            ("a.b (x) removed", ["a.b", "(x)", "removed"], "[removed] [removed] [removed]"),
            ("acb", ["a.b"], "acb"),
            ("nothing", ["\x1f"], "nothing"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(Redactor(words, {})(text), want)

    def test_what_looks_like_a_detail_but_is_none_stays(self):
        text = "Build 0.4.1.2 ran @ 60 fps on 2026-05-04 with 1234567890 points and/or +5 lives in /game/data"
        self.assertEqual(Redactor([], {})(text), text)

    def test_folders_of_every_system(self):
        for path in ("C:\\Users\\Anna", "c:/users/anna", "/home/anna", "/Users/anna"):
            with self.subTest(path=path):
                self.assertEqual(Redactor([], {})(f"in {path} now"), "in [removed] now")

    def test_long_texts_end_quickly(self):
        clean = Redactor(["Anna Lee"], {"t1": "Tester 1"})
        for part in ("a", "a.", "a-", "+1 ", "C:/Users/", "@", "www.", "Anna ", "/home/a b", "a@a", "\\"):
            with self.subTest(part=part):
                started = time.monotonic()
                clean((part * 20_000)[:20_000])
                self.assertLess(time.monotonic() - started, 2)


class ScopeTests(PlaytestCase):
    def test_links_to_issues(self):
        a, b = self.issue("A"), self.issue("B")
        i = self.add(issue_ids=[a])
        self.ok(self.patch(i, issue_ids=[b, a]))
        self.ok(self.patch(i, build="2"))
        self.assertEqual([x["title"] for x in self.get(i)["issues"]], ["A", "B"])
        foreign = self.issue("theirs", f"/api/v1/projects/{self.project('B')}")
        for wanted in ([foreign], ["nope"], [a, a]):
            with self.subTest(wanted=wanted):
                r = self.patch(i, issue_ids=wanted)
                self.assertEqual((r.status_code, r.json()["field_errors"][0]["field"]), (422, "issue_ids"))
        self.ok(self.c.delete(f"{self.url}/issues/{a}", params={"revision": 1}))
        self.assertEqual([x["title"] for x in self.get(i)["issues"]], ["B"])

    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        i = self.add(consent_note="yes")
        for r in (
            self.c.get(f"{other}/playtests/{i}"),
            self.c.patch(f"{other}/playtests/{i}", json={"build": "x", "revision": 1}),
            self.c.delete(f"{other}/playtests/{i}", params={"revision": 1}),
            self.post("/api/v1/projects/nope", session_date=DAY, tester_code="T1"),
            self.c.post("/api/v1/projects/nope/playtest-report", json={}),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual(self.all_items(f"{other}/playtests"), [])
        self.assertEqual(self.ok(self.c.get(f"{other}/playtest-summary"))["sessions"], 0)
        self.assertEqual(self.c.post(f"{other}/playtest-report", json={}).status_code, 409)
        self.assertEqual(self.get(i)["revision"], 1)

    def test_archiving_keeps_the_row_and_an_archived_project_refuses(self):
        i = self.add()
        self.ok(self.remove(i))
        self.assertEqual(self.c.get(f"{self.url}/playtests/{i}").status_code, 404)
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["playtests"]
        self.assertEqual([r["id"] for r in exported], [i])
        j = self.add(consent_note="yes")
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/playtests/{j}", json={"build": "1", "revision": 1}).status_code, 404)
        self.assertEqual(self.c.post(f"{self.url}/playtest-report", json={}).status_code, 404)

    def test_the_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["playtests"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["playtests"])

    def test_backup_and_restore_keep_sessions_and_links(self):
        a = self.issue()
        i = self.add(observed="Got lost", reported="Easy", replay=False, issue_ids=[a])
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch(i, observed="Changed", replay=None, issue_ids=[]))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        x = self.get(i)
        self.assertEqual((x["observed"], x["reported"], x["replay"]), ("Got lost", "Easy", False))
        self.assertEqual([y["id"] for y in x["issues"]], [a])
