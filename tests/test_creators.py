"""LC-12c (D-054): creators and outreach. AI policy with its source, opt-out, suggestions, follow-ups, contacts as
records of what the user did, project isolation, simultaneous edits, backup and restore."""

import json
import threading

from support import AppTestCase
from launch_control import repository
from launch_control.api.app import app

TODAY, TOMORROW = "2027-03-10", "2027-03-11"
KNOWN = {"policy_source": "https://example.com/about", "policy_checked_date": "2027-03-01"}


class CreatorCase(AppTestCase):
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

    def post(self, kind, **body):
        return self.c.post(f"{self.url}/{kind}", params={"today": TODAY}, json=body)

    def creator(self, name="Ada Plays", **body):
        return self.ok(self.post("creators", name=name, **body), 201)["id"]

    def contact(self, creator, **body):
        return self.ok(self.post("outreach", creator_id=creator, **body), 201)["id"]

    def get(self, kind, i, today=TODAY):
        return self.ok(self.c.get(f"{self.url}/{kind}/{i}", params={"today": today}))

    def patch(self, kind, i, **body):
        body.setdefault("revision", self.get(kind, i)["revision"])
        return self.c.patch(f"{self.url}/{kind}/{i}", params={"today": TODAY}, json=body)

    def archive(self, kind, i):
        return self.c.delete(f"{self.url}/{kind}/{i}", params={"revision": self.get(kind, i)["revision"]})

    def names(self, today=TODAY, **params):
        return [x["name"] for x in self.all_items(f"{self.url}/creators", today=today, **params)]

    def audits(self):
        with repository.db() as c:
            found = c.execute("SELECT action,project_id,detail_json FROM audit_events ORDER BY rowid").fetchall()
        return [(r[0], r[1], json.loads(r[2])) for r in found]


class PolicyTests(CreatorCase):
    def test_a_new_creator_has_an_unknown_policy(self):
        x = self.get("creators", self.creator())
        self.assertEqual((x["ai_policy"], x["opted_out"], x["suggestion"]), ("unknown", False, "first_contact"))
        self.assertEqual((x["last_contact"], x["follow_up"], x["outreach"]), (None, None, []))

    def test_a_known_policy_needs_its_source_and_the_day_it_was_read(self):
        for policy in ("accepts", "conditions", "refuses"):
            with self.subTest(policy=policy):
                self.refused(self.post("creators", name="x", ai_policy=policy), "policy_source")
                source = {"policy_source": "Their FAQ"}
                self.refused(self.post("creators", name="x", ai_policy=policy, **source), "policy_checked_date")
        self.assertEqual(self.names(), [])
        i = self.creator(ai_policy="refuses", **KNOWN)
        self.refused(self.patch("creators", i, policy_source=None), "policy_source")
        self.refused(self.patch("creators", i, policy_checked_date=""), "policy_checked_date")
        self.assertEqual(self.get("creators", i)["revision"], 1)
        self.ok(self.patch("creators", i, ai_policy="unknown", policy_source=None))
        self.assertEqual(self.get("creators", i)["policy_checked_date"], "2027-03-01", "looked, and found nothing")

    def test_it_cannot_be_read_in_the_future(self):
        body = {**KNOWN, "policy_checked_date": TOMORROW}
        self.refused(self.post("creators", name="x", ai_policy="accepts", **body), "policy_checked_date")
        i = self.creator(ai_policy="accepts", **KNOWN)
        self.refused(self.patch("creators", i, policy_checked_date=TOMORROW), "policy_checked_date")

    def test_changes_are_kept_in_the_audit_log(self):
        i = self.creator()
        self.ok(self.patch("creators", i, ai_policy="conditions", fit_note="Likes tactics", **KNOWN))
        self.ok(self.patch("creators", i, name="Ada"))
        [(action, p, detail)] = self.audits()
        self.assertEqual((action, p), ("creator.policy", self.p))
        self.assertEqual((detail["before"]["ai_policy"], detail["after"]["ai_policy"]), ("unknown", "conditions"))


class OptOutTests(CreatorCase):
    def test_who_opted_out_is_never_suggested(self):
        a, b = self.creator("Ada"), self.creator("Ben")
        self.contact(b, date="2027-01-01", followup_date="2027-02-01")
        self.assertEqual(self.names(suggested=True), ["Ben", "Ada"])
        for i in (a, b):
            self.ok(self.patch("creators", i, opted_out=True))
            self.assertIsNone(self.get("creators", i)["suggestion"])
        self.assertEqual((self.names(suggested=True), self.names(follow_up_due=True)), ([], []))
        self.assertEqual(self.names(opted_out=True), ["Ada", "Ben"], "they stay in the list")
        self.assertEqual([x[0] for x in self.audits()], ["creator.opted_out"] * 2)
        self.ok(self.patch("creators", a, opted_out=False))
        self.assertEqual(self.names(suggested=True), ["Ada"])
        self.assertEqual(self.audits()[-1][0], "creator.opt_out_removed")

    def test_no_new_contact_is_recorded_but_the_past_can_be_corrected(self):
        i = self.creator()
        sent = self.contact(i, date="2027-03-01", message="Hello")
        draft = self.contact(i, message="Hello again")
        self.ok(self.patch("creators", i, opted_out=True))
        for body in ({"date": TODAY}, {"message": "A draft"}):
            r = self.post("outreach", creator_id=i, **body)
            self.assertEqual(r.status_code, 409, r.text)
            self.assertIn("opted out", r.json()["message"])
        self.assertEqual(self.patch("outreach", draft, date=TODAY).status_code, 409)
        self.assertEqual(self.get("outreach", draft)["revision"], 1)
        self.ok(self.patch("outreach", sent, response="Please do not write again", date="2027-03-02"))
        self.assertEqual(len(self.get("creators", i)["outreach"]), 2)

    def test_archiving_would_lose_the_opt_out_so_it_is_refused(self):
        i = self.creator(opted_out=True)
        r = self.archive("creators", i)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self.names(), ["Ada Plays"])

    def test_an_opt_out_wins_over_a_contact_sent_at_the_same_time(self):
        """Whichever is first: no contact is recorded after the opt-out was saved."""
        i = self.creator()
        gate, codes = threading.Barrier(2), {}

        def send(name, call):
            gate.wait()
            codes[name] = call().status_code

        calls = {
            "opt-out": lambda: self.c.patch(f"{self.url}/creators/{i}", json={"opted_out": True, "revision": 1}),
            "contact": lambda: self.post("outreach", creator_id=i, date=TODAY),
        }
        threads = [threading.Thread(target=send, args=x) for x in calls.items()]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(codes["opt-out"], 200)
        self.assertIn(codes["contact"], (201, 409))
        self.assertEqual(len(self.get("creators", i)["outreach"]), int(codes["contact"] == 201))
        self.assertEqual(self.post("outreach", creator_id=i, date=TODAY).status_code, 409)


class OutreachTests(CreatorCase):
    def setUp(self):
        super().setUp()
        self.i = self.creator()

    def bad(self, field, **body):
        self.refused(self.post("outreach", creator_id=self.i, **body), field)

    def test_a_draft_is_not_a_contact(self):
        d = self.contact(self.i, message="Hello", channel="Email")
        x = self.get("creators", self.i)
        self.assertEqual((x["last_contact"], x["suggestion"]), (None, "first_contact"))
        self.ok(self.patch("outreach", d, date=TODAY))
        x = self.get("creators", self.i)
        self.assertEqual((x["last_contact"], x["suggestion"]), (TODAY, None))

    def test_only_the_latest_contact_sets_the_follow_up(self):
        self.contact(self.i, date="2027-02-01", followup_date="2027-02-08")
        self.assertEqual(self.get("creators", self.i, today="2027-02-07")["suggestion"], None)
        self.assertEqual(self.get("creators", self.i, today="2027-02-08")["suggestion"], "follow_up")
        late = self.contact(self.i, date="2027-02-09", followup_date=TOMORROW)
        self.contact(self.i, date="2027-01-01", followup_date="2027-01-02")  # entered later, but older
        x = self.get("creators", self.i)
        self.assertEqual((x["last_contact"], x["follow_up"], x["suggestion"]), ("2027-02-09", TOMORROW, None))
        self.ok(self.archive("outreach", late))
        self.assertEqual(self.get("creators", self.i)["follow_up"], "2027-02-08")

    def test_of_two_contacts_on_one_day_the_one_entered_last_counts(self):
        for day in ("2027-03-01", "2027-02-20", "2027-02-25"):
            self.contact(self.i, date="2027-02-09", followup_date=day)
            self.assertEqual(self.get("creators", self.i)["follow_up"], day)

    def test_days_must_make_sense(self):
        self.bad("date", date=TOMORROW)
        self.bad("date", channel="Email")
        self.bad("date", message="Hi", response="Hello")
        self.bad("date", message="Hi", followup_date=TOMORROW)
        self.bad("followup_date", date=TODAY, followup_date="2027-03-09")
        self.bad("date", date="2027-02-30")
        o = self.contact(self.i, date=TODAY, followup_date=TODAY, response="Yes")
        self.refused(self.patch("outreach", o, date=None), "date")
        self.refused(self.patch("outreach", o, date=TOMORROW), "date")
        self.assertEqual(self.get("outreach", o)["revision"], 1)
        self.assertEqual(len(self.all_items(f"{self.url}/outreach")), 1)

    def test_a_contact_is_with_exactly_one_creator(self):
        """No bulk outreach: there is no way to address several creators, and no route that sends."""
        other = self.creator("Ben")
        self.refused(self.post("outreach", creator_id=[self.i, other], date=TODAY), "creator_id")
        self.refused(self.post("outreach", creator_ids=[self.i, other], creator_id=self.i, date=TODAY), "creator_ids")
        o = self.contact(self.i, date=TODAY)
        self.refused(self.patch("outreach", o, creator_id=other), "creator_id")
        found = {path for path in app.openapi()["paths"] if "creator" in path or "outreach" in path}
        base = "/api/v1/projects/{p}"
        self.assertEqual(
            found, {f"{base}/creators", f"{base}/creators/{{i}}", f"{base}/outreach", f"{base}/outreach/{{i}}"}
        )

    def test_history_has_drafts_first_then_the_latest(self):
        for day in ("2027-01-05", "2027-03-01", None, "2027-02-01"):
            self.contact(self.i, date=day, message="Hi")
        order = [None, "2027-03-01", "2027-02-01", "2027-01-05"]
        self.assertEqual([o["date"] for o in self.get("creators", self.i)["outreach"]], order)
        self.assertEqual([o["date"] for o in self.all_items(f"{self.url}/outreach", limit=1)], order)
        self.assertEqual(self.all_items(f"{self.url}/outreach", creator_id=self.creator("Ben")), [])


class ListTests(CreatorCase):
    def test_order_search_and_filters(self):
        self.creator("Opted out", opted_out=True)
        done = self.creator("Waiting", platform="Twitch")
        self.contact(done, date="2027-03-01", followup_date="2027-04-01")
        self.creator("Zoë", fit_note="Deckbuilders", ai_policy="accepts", **KNOWN)
        for name, day in (("Later", "2027-03-09"), ("Oldest", "2027-03-02")):
            self.contact(self.creator(name, contact="press@example.com"), date="2027-03-01", followup_date=day)
        order = ["Oldest", "Later", "Zoë", "Waiting", "Opted out"]
        self.assertEqual(self.names(), order)
        self.assertEqual(self.names(limit=1), order)
        for params, found in [
            ({"suggested": True}, ["Oldest", "Later", "Zoë"]),
            ({"suggested": False}, ["Waiting", "Opted out"]),
            ({"follow_up_due": True}, ["Oldest", "Later"]),
            ({"follow_up_due": False}, ["Zoë", "Waiting", "Opted out"]),
            ({"opted_out": False}, order[:-1]),
            ({"ai_policy": "accepts"}, ["Zoë"]),
            ({"ai_policy": "unknown", "suggested": True}, ["Oldest", "Later"]),
            ({"q": "ZOË"}, ["Zoë"]),
            ({"q": "deckb"}, ["Zoë"]),
            ({"q": "twitch"}, ["Waiting"]),
            ({"q": "press@"}, ["Oldest", "Later"]),
        ]:
            with self.subTest(**params):
                self.assertEqual(self.names(**params), found)

    def test_bad_input_changes_nothing(self):
        i = self.creator()
        bad = [("name", "  "), ("name", None), ("ai_policy", "maybe"), ("ai_policy", None), ("opted_out", 1)]
        bad += [("opted_out", "yes"), ("opted_out", None), ("suggestion", "follow_up"), ("platform", "x" * 501)]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch("creators", i, **{field: value}), field)
        self.assertEqual((self.get("creators", i)["revision"], self.audits()), (1, []))

    def test_saving_the_same_again_changes_nothing(self):
        i = self.creator(ai_policy="accepts", opted_out=True, **KNOWN)
        self.assertEqual(
            self.ok(self.patch("creators", i, ai_policy="accepts", opted_out=True, **KNOWN))["revision"], 1
        )
        self.assertEqual(self.audits(), [])


class SafetyTests(CreatorCase):
    def test_archived_creators_take_their_contacts_out_of_the_lists(self):
        i = self.creator(contact="ada@example.com")
        o = self.contact(i, date=TODAY, message="Hello")
        self.ok(self.archive("creators", i))
        self.assertEqual((self.names(), self.all_items(f"{self.url}/outreach")), ([], []))
        self.assertEqual(self.c.get(f"{self.url}/outreach/{o}").status_code, 404)
        self.assertEqual(self.c.patch(f"{self.url}/outreach/{o}", json={"revision": 1}).status_code, 404)
        self.refused(self.post("outreach", creator_id=i, date=TODAY), "creator_id")
        [(action, _, detail)] = self.audits()
        self.assertEqual((action, detail), ("creator.archived", {"name": "Ada Plays"}))

    def test_records_of_another_project_are_out_of_reach(self):
        i = self.creator()
        o = self.contact(i, date=TODAY)
        other = f"/api/v1/projects/{self.project('Q')}"
        for kind, record in (("creators", i), ("outreach", o)):
            with self.subTest(kind=kind):
                url = f"{other}/{kind}/{record}"
                self.assertEqual(self.all_items(f"{other}/{kind}"), [])
                self.assertEqual(self.c.get(url).status_code, 404)
                self.assertEqual(self.c.patch(url, json={"revision": 1}).status_code, 404)
                self.assertEqual(self.c.delete(url, params={"revision": 1}).status_code, 404)
                self.assertEqual(self.get(kind, record)["revision"], 1)
        self.refused(self.c.post(f"{other}/outreach", json={"creator_id": i, "date": "2020-01-01"}), "creator_id")
        self.assertEqual(self.all_items(f"{other}/outreach", creator_id=i), [])

    def test_only_one_of_two_simultaneous_edits_is_saved(self):
        i = self.creator()
        o = self.contact(i, date=TODAY)
        for kind, record, field in (("creators", i, "name"), ("outreach", o, "message")):
            codes, gate = [], threading.Barrier(2)

            def send(text, url=f"{self.url}/{kind}/{record}", field=field, codes=codes, gate=gate):
                gate.wait()
                codes.append(self.c.patch(url, json={field: text, "revision": 1}).status_code)

            threads = [threading.Thread(target=send, args=(f"edit {n}",)) for n in range(2)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(sorted(codes), [200, 409], kind)

    def test_backup_and_restore_bring_everything_back(self):
        i = self.creator(ai_policy="conditions", contact="ada@example.com", **KNOWN)
        o = self.contact(i, date="2027-03-01", message="Hello\nAda", response="Yes", followup_date=TODAY)
        before = self.all_items(f"{self.url}/creators", today=TODAY)
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.archive("outreach", o))
        self.ok(self.patch("creators", i, opted_out=True))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        body = {"restore_id": v["restore_id"], "confirm": "RESTORE"}
        self.ok(self.c.post("/api/v1/restore/commit", json=body))
        self.assertEqual(self.all_items(f"{self.url}/creators", today=TODAY), before)

    def test_an_export_contains_them_and_the_page_can_be_hidden(self):
        self.contact(self.creator("Exported creator"), date=TODAY, message="Exported message")
        text = self.c.get(f"/api/v1/exports/{self.p}").text
        self.assertIn("Exported creator", text)
        self.assertIn("Exported message", text)
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["creators"], "revision": rev}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["creators"])


if __name__ == "__main__":
    import unittest

    unittest.main()
