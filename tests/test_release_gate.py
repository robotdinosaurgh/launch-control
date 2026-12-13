"""LC-10b (D-047): the release gate refuses to pass while assets are without cleared rights, unless a reason is given."""

import json
import threading

from support import AppTestCase
from launch_control import repository


class ReleaseGateCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.project("A")
        self.url = f"/api/v1/projects/{self.p}"
        self.g = self.gate("Release")

    def ok(self, r, status=200):
        self.assertEqual(r.status_code, status, r.text)
        return r.json()

    def refused(self, r, field, status=422):
        self.assertEqual(r.status_code, status, r.text)
        self.assertEqual([f["field"] for f in r.json()["field_errors"]], [field] if field else [])
        return r.json()["message"]

    def gate(self, title, url=None):
        return self.ok(self.c.post(f"{url or self.url}/milestones", json={"title": title}), 201)["id"]

    def settings(self, **body):
        body.setdefault("revision", self.ok(self.c.get(self.url))["revision"])
        return self.c.patch(self.url, json=body)

    def choose(self, gate):
        self.ok(self.settings(release_gate_id=gate))

    def asset(self, name, url=None, **body):
        return self.ok(self.c.post(f"{url or self.url}/assets", json={"name": name, **body}), 201)["id"]

    def decide(self, i, decision):
        body = {"decision": decision, "review_note": "n", "revision": self.seen()[i]}
        return self.ok(self.c.post(f"{self.url}/assets/{i}/review", json=body))

    def seen(self):
        return {a["id"]: a["revision"] for a in self.all_items(f"{self.url}/assets")}

    def stored(self, i=None):
        return next(g for g in self.all_items(f"{self.url}/milestones") if g["id"] == (i or self.g))

    def review(self, i=None, decision="passed", **body):
        i = i or self.g
        body.setdefault("revision", self.stored(i)["revision"])
        full = {"decision": decision, "evidence": "e", "review_note": "r", **body}
        return self.c.post(f"{self.url}/milestones/{i}/review", json=full)

    def history(self, i=None):
        return self.ok(self.c.get(f"{self.url}/milestones/{i or self.g}/reviews"))["items"]

    def changes(self):
        with repository.db() as c:
            sql = "SELECT detail_json FROM audit_events WHERE action='project.release_gate_changed' ORDER BY rowid"
            return [json.loads(r[0]) for r in c.execute(sql)]


class ChoiceTests(ReleaseGateCase):
    def test_choose_change_and_clear_are_audited(self):
        self.assertIsNone(self.ok(self.c.get(self.url))["release_gate_id"])
        other = self.gate("Demo")
        self.choose(self.g)
        self.assertEqual(self.ok(self.c.get(self.url))["release_gate_id"], self.g)
        self.choose(self.g)  # not a change
        self.choose(other)
        self.choose(None)
        self.assertIsNone(self.ok(self.c.get(self.url))["release_gate_id"])
        release, demo = {"id": self.g, "title": "Release"}, {"id": other, "title": "Demo"}
        self.assertEqual(
            self.changes(),
            [{"before": None, "after": release}, {"before": release, "after": demo}, {"before": demo, "after": None}],
        )

    def test_only_a_milestone_of_this_project(self):
        q = self.project("B")
        foreign = self.gate("Theirs", f"/api/v1/projects/{q}")
        for bad in (foreign, "nope"):
            with self.subTest(bad=bad):
                self.refused(self.settings(release_gate_id=bad, stage="Alpha"), "release_gate_id")
        self.refused(self.settings(release_gate_id=self.g, revision=9), None, 409)
        got = self.ok(self.c.get(self.url))
        self.assertEqual((got["release_gate_id"], got["stage"], got["revision"]), (None, None, 1))
        self.assertEqual(self.changes(), [])

    def test_other_settings_are_kept_both_ways(self):
        self.ok(self.settings(hidden_modules=["tasks", "budget"]))
        self.choose(self.g)
        self.ok(self.settings(stage="Alpha"))
        got = self.ok(self.c.get(self.url))
        self.assertEqual((got["hidden_modules"], got["release_gate_id"]), (["tasks", "budget"], self.g))
        self.ok(self.settings(hidden_modules=[]))
        self.assertEqual(self.ok(self.c.get(self.url))["release_gate_id"], self.g)
        self.assertEqual(len(self.changes()), 1)

    def test_a_new_project_cannot_name_one(self):
        self.assertEqual(
            self.c.post("/api/v1/projects", json={"name": "X", "release_gate_id": self.g}).status_code, 422
        )

    def test_damaged_settings_choose_nothing(self):
        for damaged in ("{", "[]", '{"release_gate_id": 3}'):
            with self.subTest(damaged=damaged), repository.db() as c:
                c.execute("UPDATE projects SET settings_json=? WHERE id=?", (damaged, self.p))
            self.assertIsNone(self.ok(self.c.get(self.url))["release_gate_id"])


class CheckTests(ReleaseGateCase):
    def setUp(self):
        super().setUp()
        self.choose(self.g)

    def test_every_unresolved_state_is_refused_and_cleared_passes(self):
        i = self.asset("Tiles", license="CC0 1.0")
        for state in ("unknown", "needs_review", "not_allowed"):
            with self.subTest(state=state):
                if state != "unknown":
                    self.decide(i, state)
                message = self.refused(self.review(), "asset_reason")
                self.assertIn(f"“Tiles” ({state.replace('_', ' ')})", message)
        self.assertEqual((self.stored()["status"], self.stored()["revision"], self.history()), ("pending", 1, []))
        self.decide(i, "cleared")
        self.ok(self.review())
        self.assertEqual((self.history()[0]["asset_reason"], self.history()[0]["unresolved_assets"]), (None, []))

    def test_no_assets_or_only_archived_ones_pass(self):
        i = self.asset("Old")
        self.refused(self.review(), "asset_reason")
        self.ok(self.c.delete(f"{self.url}/assets/{i}", params={"revision": 1}))
        self.ok(self.review())

    def test_a_reason_passes_and_the_history_keeps_the_assets_as_they_were(self):
        a, b = self.asset("Tiles"), self.asset("Song")
        self.decide(b, "not_allowed")
        self.asset("Font", license="OFL")
        cleared = next(i for i in self.seen() if i not in (a, b))
        self.decide(cleared, "cleared")
        self.ok(self.review(asset_reason="  Replaced before launch  ", accepted_assets=self.seen()))
        self.ok(self.c.patch(f"{self.url}/assets/{a}", json={"name": "Renamed", "revision": 1}))
        item = self.history()[0]
        self.assertEqual(item["asset_reason"], "Replaced before launch")
        self.assertEqual(
            item["unresolved_assets"],
            [
                {"id": a, "name": "Tiles", "rights_status": "unknown"},
                {"id": b, "name": "Song", "rights_status": "not_allowed"},
            ],
        )

    def test_a_blank_reason_is_no_reason(self):
        self.asset("Tiles")
        for reason in (None, "", "  \n "):
            with self.subTest(reason=reason):
                self.refused(self.review(asset_reason=reason, accepted_assets=self.seen()), "asset_reason")
        self.assertEqual(self.stored()["status"], "pending")

    def test_a_reason_covers_only_the_assets_that_were_seen(self):
        a = self.asset("Tiles")
        before = self.seen()
        self.assertIn("Tiles", self.refused(self.review(asset_reason="ok"), None, 409))
        self.asset("Song")
        message = self.refused(self.review(asset_reason="ok", accepted_assets=before), None, 409)
        self.assertIn("“Song” (unknown)", message)
        self.assertNotIn("Tiles", message)
        before = self.seen()
        self.decide(a, "not_allowed")
        message = self.refused(self.review(asset_reason="ok", accepted_assets=before), None, 409)
        self.assertIn("“Tiles” (not allowed)", message)
        self.assertEqual((self.stored()["status"], self.history()), ("pending", []))
        self.ok(self.review(asset_reason="ok", accepted_assets=self.seen()))

    def test_other_decisions_and_other_milestones_are_not_checked(self):
        self.asset("Tiles")
        for decision in ("ready_for_review", "deferred", "failed", "pending"):
            with self.subTest(decision=decision):
                self.ok(self.review(decision=decision))
        self.ok(self.review(self.gate("Prototype")))
        self.choose(None)
        self.ok(self.review())

    def test_a_reason_that_is_not_needed_is_refused_not_dropped(self):
        self.refused(self.review(asset_reason="why"), "asset_reason")
        self.asset("Tiles")
        self.refused(self.review(decision="deferred", asset_reason="why"), "asset_reason")
        self.refused(self.review(self.gate("Prototype"), asset_reason="why"), "asset_reason")
        self.assertEqual(self.history(), [])

    def test_a_passed_gate_stays_passed_but_passing_again_is_checked(self):
        self.ok(self.review())
        self.asset("Late")
        self.assertEqual(self.stored()["status"], "passed")
        self.refused(self.review(), "asset_reason")
        self.assertEqual(self.stored()["status"], "passed")

    def test_assets_of_another_project_do_not_count(self):
        self.asset("Theirs", f"/api/v1/projects/{self.project('B')}")
        self.ok(self.review())

    def test_long_lists_are_shortened_in_the_message_only(self):
        for n in range(7):
            self.asset(f"S{n}")
        message = self.refused(self.review(), "asset_reason")
        self.assertIn("“S4” (unknown) and 2 more", message)
        self.assertNotIn("S5", message)
        self.ok(self.review(asset_reason="ok", accepted_assets=self.seen()))
        self.assertEqual(len(self.history()[0]["unresolved_assets"]), 7)

    def test_bad_input(self):
        self.asset("Tiles")
        for body in (
            {"asset_reason": 5},
            {"asset_reason": "x" * 20_001},
            {"asset_reason": "ok", "accepted_assets": {"a": "1"}},
            {"asset_reason": "ok", "accepted_assets": ["a"]},
        ):
            with self.subTest(body=str(body)[:60]):
                self.assertEqual(self.review(**body).status_code, 422)
        self.assertEqual(self.stored()["status"], "pending")

    def test_adding_an_asset_at_the_same_time_ends_cleanly(self):
        """Either the pass comes first and is recorded, or it sees the asset and records nothing."""
        for n in range(5):
            gate = self.gate(f"G{n}")
            self.choose(gate)
            url = f"{self.url}/milestones/{gate}/review"
            body = {"decision": "passed", "evidence": "e", "review_note": "r", "revision": 1}
            got = {}
            threads = [
                threading.Thread(target=lambda: got.update(gate=self.c.post(url, json=body).status_code)),
                threading.Thread(target=lambda: got.update(asset=self.asset(f"New {n}"))),
            ]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            with repository.db() as c:
                sql = "SELECT action FROM audit_events WHERE entity_id=?"
                passed = [r[0] for r in c.execute(sql, (gate,))]
            self.assertIn((got["gate"], passed), [(200, ["milestone.reviewed"]), (422, [])])
            self.ok(self.c.delete(f"{self.url}/assets/{got['asset']}", params={"revision": 1}))
