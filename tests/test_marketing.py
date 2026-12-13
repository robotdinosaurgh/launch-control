"""LC-12a (D-052): campaigns, content and posts. Several posts for one piece of content, planned days and times,
overdue posts, results, linked assets, project isolation, backup and restore. LC-12b (D-053): campaigns and posts in
the calendar feed."""

import json
import threading

from support import AppTestCase
from launch_control import repository

TODAY = "2027-03-10"
PAST, FUTURE = "2001-06-01", "2150-06-01"  # timed posts are compared with the real clock


class MarketingCase(AppTestCase):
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

    def add(self, kind, **body):
        if kind != "posts":
            body.setdefault("title", "Boss trailer")
        r = self.c.post(f"{self.url}/{kind}", params={"today": TODAY}, json=body)
        return self.ok(r, 201)["id"]

    def get(self, kind, i):
        return self.ok(self.c.get(f"{self.url}/{kind}/{i}", params={"today": TODAY}))

    def patch(self, kind, i, **body):
        body.setdefault("revision", self.get(kind, i)["revision"])
        return self.c.patch(f"{self.url}/{kind}/{i}", params={"today": TODAY}, json=body)

    def archive(self, kind, i):
        return self.c.delete(f"{self.url}/{kind}/{i}", params={"revision": self.get(kind, i)["revision"]})

    def list(self, kind, **params):
        return self.all_items(f"{self.url}/{kind}", today=TODAY, **params)

    def titles(self, kind="content", **params):
        return [x["title"] for x in self.list(kind, **params)]

    def audits(self):
        with repository.db() as c:
            found = c.execute("SELECT action,project_id,detail_json FROM audit_events ORDER BY rowid").fetchall()
        return [(r[0], r[1], json.loads(r[2])) for r in found]


class CampaignTests(MarketingCase):
    def test_fields_counts_and_order(self):
        body = {"objective": "Wishlists\nfor the demo", "start_date": "2027-04-01", "end_date": "2027-04-30"}
        a = self.add("campaigns", title="Demo", status="active", **body)
        self.add("campaigns", title="Someday")
        self.add("campaigns", title="Teaser", start_date="2027-02-01", status="finished")
        self.add("campaigns", title="Ünveiling", start_date="2027-03-01")
        self.assertEqual(self.titles("campaigns"), ["Ünveiling", "Demo", "Someday", "Teaser"])
        self.assertEqual(self.titles("campaigns", limit=1), ["Ünveiling", "Demo", "Someday", "Teaser"])
        self.assertEqual(self.titles("campaigns", q="ünv"), ["Ünveiling"])
        x = self.add("content", campaign_id=a)
        gone = self.add("content", campaign_id=a)
        self.add("posts", content_id=gone, platform="Reddit", published_date=TODAY)
        self.add("posts", content_id=x, platform="YouTube", published_date=TODAY)
        self.add("posts", content_id=x, platform="TikTok")
        self.ok(self.archive("posts", self.add("posts", content_id=x, platform="Mistake")))
        self.ok(self.archive("content", gone))
        got = self.get("campaigns", a)
        self.assertEqual({k: got[k] for k in body}, body)
        self.assertEqual((got["content"], got["posts"], got["published"]), (1, 2, 1))

    def test_open_campaigns_are_the_planned_and_active_ones(self):
        for status in ("planned", "active", "finished", "canceled"):
            self.add("campaigns", title=f"Demo {status}", status=status)
        self.assertEqual(self.titles("campaigns", open=True), ["Demo planned", "Demo active"])
        self.assertEqual(self.titles("campaigns", open=False), ["Demo finished", "Demo canceled"])
        self.assertEqual(self.titles("campaigns", open=True, q="ACTIVE"), ["Demo active"])
        self.assertEqual(self.titles("campaigns", open=True, limit=1), ["Demo planned", "Demo active"])

    def test_it_cannot_end_before_it_starts_also_after_a_partial_edit(self):
        bad = {"title": "x", "start_date": "2027-04-02", "end_date": "2027-04-01"}
        self.refused(self.c.post(f"{self.url}/campaigns", json=bad), "end_date")
        i = self.add("campaigns", start_date="2027-04-01", end_date="2027-04-30")
        self.refused(self.patch("campaigns", i, start_date="2027-05-01"), "end_date")
        self.assertEqual(self.get("campaigns", i)["start_date"], "2027-04-01")
        self.ok(self.patch("campaigns", i, start_date="2027-04-30"))  # one day is enough

    def test_archiving_is_refused_while_content_belongs_to_it(self):
        a, b = self.add("campaigns", title="A"), self.add("campaigns", title="B")
        x = self.add("content", campaign_id=a)
        r = self.archive("campaigns", a)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("one piece of content", r.json()["message"])
        self.assertEqual(self.get("campaigns", a)["revision"], 1)
        self.ok(self.patch("content", x, campaign_id=b))
        self.ok(self.archive("campaigns", a))
        self.assertEqual(self.titles("campaigns"), ["B"])
        self.refused(self.patch("content", x, campaign_id=a), "campaign_id")
        self.assertEqual([x[0] for x in self.audits()], ["campaign.archived"])


class ContentTests(MarketingCase):
    def test_one_piece_of_content_has_posts_on_several_platforms(self):
        a = self.add("campaigns", title="Demo", status="active")
        i = self.add("content", concept=" Boss reveal ", status="ready", campaign_id=a)
        self.add("posts", content_id=i, platform="YouTube", published_date="2027-03-01", views=1200, results_date=TODAY)
        self.add("posts", content_id=i, platform="TikTok", scheduled_date="2027-04-01")
        self.add("posts", content_id=i, platform="TikTok")  # again on the same platform, for example a repost
        x = self.get("content", i)
        self.assertEqual((x["concept"], x["status"]), ("Boss reveal", "ready"))
        self.assertEqual(x["campaign"], {"id": a, "title": "Demo", "status": "active"})
        self.assertEqual(
            [(q["platform"], q["state"], q["views"]) for q in x["posts"]],
            [("YouTube", "published", 1200), ("TikTok", "scheduled", None), ("TikTok", "unscheduled", None)],
        )
        self.assertEqual(x["revision"], 1, "a post has its own revision")
        self.assertEqual(self.list("content"), [x])

    def test_order_search_and_filters(self):
        a = self.add("campaigns", title="Frühling")
        self.add("content", title="First", campaign_id=a)
        self.add("content", title="Dropped", status="canceled")
        late = self.add("content", title="Late", concept="Boss", status="ready")
        self.add("posts", content_id=late, platform="Bluesky", scheduled_date="2027-03-09")
        self.assertEqual(self.titles(), ["Late", "First", "Dropped"])
        self.assertEqual(self.titles(limit=1), ["Late", "First", "Dropped"])
        for params, found in [
            ({"q": "FRÜH"}, ["First"]),
            ({"q": "bluesky"}, ["Late"]),
            ({"q": "boss"}, ["Late"]),
            ({"campaign_id": a}, ["First"]),
            ({"status": "canceled"}, ["Dropped"]),
            ({"overdue": True}, ["Late"]),
            ({"overdue": True, "q": "first"}, []),
            ({"overdue": False}, ["First", "Dropped"]),
        ]:
            with self.subTest(**params):
                self.assertEqual(self.titles(**params), found)

    def test_linked_assets_show_their_rights_and_must_exist_here(self):
        art = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Key art"}), 201)["id"]
        other = self.ok(self.c.post(f"/api/v1/projects/{self.project('Q')}/assets", json={"name": "Theirs"}), 201)["id"]
        i = self.add("content", asset_ids=[art])
        self.assertEqual(self.get("content", i)["assets"], [{"id": art, "name": "Key art", "rights_status": "unknown"}])
        self.refused(self.patch("content", i, title="Changed", asset_ids=[art, other]), "asset_ids")
        self.refused(self.c.post(f"{self.url}/content", json={"title": "x", "asset_ids": [other]}), "asset_ids")
        self.assertEqual((self.get("content", i)["title"], len(self.list("content"))), ("Boss trailer", 1))
        self.assertEqual(self.ok(self.patch("content", i, asset_ids=[]))["revision"], 2)
        self.assertEqual(self.get("content", i)["assets"], [])

    def test_archived_content_takes_its_posts_out_of_the_lists(self):
        i = self.add("content")
        post = self.add("posts", content_id=i, platform="Reddit", published_date="2027-03-01")
        self.ok(self.archive("content", i))
        self.assertEqual((self.list("content"), self.list("posts")), ([], []))
        self.assertEqual(self.c.get(f"{self.url}/posts/{post}").status_code, 404)
        for r in (
            self.c.patch(f"{self.url}/posts/{post}", json={"platform": "x", "revision": 1}),
            self.c.delete(f"{self.url}/posts/{post}", params={"revision": 1}),
        ):
            self.assertEqual(r.status_code, 404)
        self.refused(self.c.post(f"{self.url}/posts", json={"content_id": i, "platform": "x"}), "content_id")
        [(action, p, detail)] = self.audits()
        self.assertEqual((action, p), ("content.archived", self.p))
        self.assertEqual(detail["posts"], [{"platform": "Reddit", "published_at": "2027-03-01"}])


class PostTests(MarketingCase):
    def setUp(self):
        super().setUp()
        self.i = self.add("content")

    def post(self, platform="YouTube", **body):
        return self.add("posts", content_id=self.i, platform=platform, **body)

    def bad(self, field, **body):
        body = {"content_id": self.i, "platform": "YouTube", **body}
        self.refused(self.c.post(f"{self.url}/posts", params={"today": TODAY}, json=body), field)

    def test_a_time_keeps_its_zone_and_is_stored_in_utc(self):
        x = self.get("posts", self.post(scheduled_local="2027-07-01T18:00", timezone="America/New_York"))
        self.assertEqual((x["scheduled_utc"], x["scheduled_date"]), ("2027-07-01T22:00:00Z", None))
        self.assertEqual((x["scheduled_local"], x["timezone"]), ("2027-07-01T18:00", "America/New_York"))
        # Winter time: the same clock time is another UTC time.
        self.ok(self.patch("posts", x["id"], scheduled_local="2027-12-01T18:00", timezone="America/New_York"))
        self.assertEqual(self.get("posts", x["id"])["scheduled_utc"], "2027-12-01T23:00:00Z")
        # Any of these fields replaces all of them: the zone goes with the time.
        self.ok(self.patch("posts", x["id"], scheduled_date="2027-12-02"))
        x = self.get("posts", x["id"])
        self.assertEqual((x["scheduled_date"], x["scheduled_utc"], x["timezone"]), ("2027-12-02", None, None))
        self.ok(self.patch("posts", x["id"], url="https://example.com/v"))
        self.assertEqual(self.get("posts", x["id"])["scheduled_date"], "2027-12-02", "the plan was not sent")

    def test_clock_changes_are_not_guessed(self):
        berlin = {"timezone": "Europe/Berlin"}
        self.bad("scheduled_local", scheduled_local="2027-03-28T02:30", **berlin)  # skipped
        twice = {"scheduled_local": "2027-10-31T02:30", **berlin}
        self.bad("scheduled_fold", **twice)
        utc = [self.get("posts", self.post(**twice, scheduled_fold=f))["scheduled_utc"] for f in (0, 1)]
        self.assertEqual(utc, ["2027-10-31T00:30:00Z", "2027-10-31T01:30:00Z"])

    def test_when_is_a_day_or_a_time(self):
        time = {"scheduled_local": "2027-07-01T18:00"}
        self.bad("timezone", **time)
        self.bad("timezone", **time, timezone="Mars/Olympus")
        self.bad("scheduled_date", **time, timezone="UTC", scheduled_date="2027-07-01")
        self.bad("scheduled_local", timezone="UTC")
        self.bad("scheduled_local", scheduled_date="2027-07-01", timezone="UTC")
        self.bad("scheduled_date", scheduled_date="2027-02-30")
        self.assertEqual(self.list("posts"), [])

    def test_state_follows_the_plan_the_publication_and_the_content(self):
        def state(i):
            return self.get("posts", i)["state"]

        self.assertEqual(state(self.post()), "unscheduled")
        self.assertEqual(state(self.post(scheduled_date=TODAY)), "scheduled", "the day is not over")
        day = self.post(scheduled_date="2027-03-09")
        self.assertEqual(state(day), "overdue")
        self.assertEqual(state(self.post(scheduled_local=f"{PAST}T10:00", timezone="UTC")), "overdue")
        self.assertEqual(state(self.post(scheduled_local=f"{FUTURE}T10:00", timezone="UTC")), "scheduled")
        self.assertEqual(len(self.list("posts", state="overdue")), 2)
        self.ok(self.patch("posts", day, published_date="2027-03-09"))
        self.assertEqual(state(day), "published")
        self.ok(self.patch("content", self.i, status="canceled"))
        self.assertEqual({p["state"] for p in self.list("posts")}, {"published", "canceled"})
        self.assertEqual(self.list("content", overdue=True), [])

    def test_order_is_by_plan_then_the_latest_published(self):
        self.post("old", published_date="2027-01-01")
        self.post("new", published_date="2027-03-01")
        self.post("no plan")
        self.post("day", scheduled_date="2027-04-02")
        self.post("time", scheduled_local="2027-04-01T20:00", timezone="Asia/Tokyo")
        order = ["time", "day", "no plan", "new", "old"]
        self.assertEqual([x["platform"] for x in self.list("posts")], order)
        self.assertEqual([x["platform"] for x in self.list("posts", limit=1)], order)
        self.assertEqual([x["platform"] for x in self.list("posts", state="unscheduled")], ["no plan"])
        other = self.add("content")
        self.assertEqual(self.list("posts", content_id=other), [])

    def test_results_need_a_publication_and_unknown_is_not_zero(self):
        self.bad("published_date", views=10)
        self.bad("published_date", results_note="Many questions about co-op")
        i = self.post(published_date="2027-03-01", views=0, clicks=12, results_date=TODAY)
        x = self.get("posts", i)
        self.assertEqual((x["views"], x["likes"], x["clicks"], x["results_date"]), (0, None, 12, TODAY))
        self.ok(self.patch("posts", i, likes=3, clicks=None))
        x = self.get("posts", i)
        self.assertEqual((x["views"], x["likes"], x["clicks"]), (0, 3, None))
        self.refused(self.patch("posts", i, published_date=None), "published_date")
        self.ok(self.patch("posts", i, published_date=None, views=None, likes=None, results_date=None))
        self.assertEqual(self.get("posts", i)["state"], "unscheduled")

    def test_a_publication_day_cannot_be_in_the_future(self):
        self.bad("published_date", published_date="2027-03-11")
        i = self.post(published_date=TODAY)
        self.refused(self.patch("posts", i, published_date="2027-03-11"), "published_date")
        self.assertEqual(self.get("posts", i)["published_date"], TODAY)

    def test_bad_input_changes_nothing(self):
        i = self.post(published_date=TODAY)
        bad = [("views", v) for v in (-1, 1.5, "3", True)] + [("platform", v) for v in ("  ", None, "x" * 101)]
        bad += [("url", "javascript:alert(1)"), ("url", "file:///c:/x"), ("state", "published"), ("content_id", "x")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch("posts", i, **{field: value}), field)
        self.refused(self.patch("content", self.i, status="published"), "status")
        self.assertEqual((self.get("posts", i)["revision"], self.audits()), (1, []))

    def test_saving_the_same_again_changes_nothing(self):
        when = {"scheduled_local": "2027-07-01T18:00", "timezone": "UTC"}
        i = self.post(**when, published_date=TODAY, views=3)
        self.assertEqual(self.ok(self.patch("posts", i, **when, published_date=TODAY, views=3))["revision"], 1)

    def test_archiving_a_post_keeps_the_content(self):
        i = self.post(published_date=TODAY, url="https://example.com/v")
        self.ok(self.archive("posts", i))
        self.assertEqual(self.get("content", self.i)["posts"], [])
        [(action, _, detail)] = self.audits()
        self.assertEqual(
            (action, detail["url"], detail["published_at"]), ("post.archived", "https://example.com/v", TODAY)
        )


class CalendarTests(MarketingCase):
    """LC-12b: what the calendar feed says about campaigns and posts."""

    def feed(self, start="2027-03-01", end="2027-04-01", url=None, **params):
        params = {"today": TODAY, **params}
        return self.all_items(f"{url or self.url}/calendar", start=start, end=end, **params)

    def brief(self, *args, **params):
        return [(x["type"], x["title"], x["label"], x["starts"], x["status"]) for x in self.feed(*args, **params)]

    def test_a_campaign_covers_its_days_and_an_open_end_is_not_invented(self):
        self.add("campaigns", title="Whole", start_date="2027-02-01", end_date="2027-05-01", status="active")
        self.add("campaigns", title="First only", start_date="2027-03-02")
        self.add("campaigns", title="Last only", end_date="2027-03-31")
        self.add("campaigns", title="One day", start_date="2027-03-05", end_date="2027-03-05", status="canceled")
        self.add("campaigns", title="No days")
        self.add("campaigns", title="Before", start_date="2027-02-01", end_date="2027-02-28")
        self.add("campaigns", title="After", start_date="2027-04-01", end_date="2027-04-02")
        self.ok(self.archive("campaigns", self.add("campaigns", title="Mistake", start_date="2027-03-05")))
        got = [(x["title"], x["label"], x["starts"], x["ends"], x["status"]) for x in self.feed()]
        self.assertEqual(
            got,
            [
                ("Whole", None, "2027-02-01", "2027-05-01", "active"),
                ("First only", "first_day", "2027-03-02", None, "planned"),
                ("One day", None, "2027-03-05", "2027-03-05", "canceled"),
                ("Last only", "last_day", "2027-03-31", None, "planned"),
            ],
        )
        self.assertEqual({x["type"] for x in self.feed()}, {"campaign"})

    def test_a_post_is_on_its_planned_day_until_it_is_published(self):
        i = self.add("content")
        self.add("posts", content_id=i, platform="No plan")
        a = self.add("posts", content_id=i, platform="YouTube", scheduled_date="2027-04-02")
        self.assertEqual(self.brief(), [])
        self.assertEqual(
            self.brief("2027-04-01", "2027-05-01"), [("post", "Boss trailer", "YouTube", "2027-04-02", "scheduled")]
        )
        self.ok(self.patch("posts", a, published_date="2027-03-09"))
        self.assertEqual(self.brief("2027-04-01", "2027-05-01"), [], "the plan is over")
        self.assertEqual(self.brief(), [("post_published", "Boss trailer", "YouTube", "2027-03-09", "published")])
        self.ok(self.patch("posts", a, published_date=None))
        self.assertEqual(len(self.feed("2027-04-01", "2027-05-01")), 1)

    def test_overdue_follows_the_day_of_the_user(self):
        i = self.add("content")
        self.add("posts", content_id=i, platform="Reddit", scheduled_date="2027-03-09")
        self.assertEqual([x["status"] for x in self.feed(today="2027-03-09")], ["scheduled"])
        self.assertEqual([x["status"] for x in self.feed(today="2027-03-10")], ["overdue"])
        self.ok(self.patch("content", i, status="canceled"))
        self.assertEqual([x["status"] for x in self.feed()], ["canceled"])
        self.ok(self.archive("content", i))
        self.assertEqual(self.feed(), [])

    def test_a_timed_post_near_the_edge_is_included_for_the_client_to_place(self):
        i = self.add("content")
        when = {"scheduled_local": "2027-05-01T01:30", "timezone": "Europe/Berlin"}
        self.add("posts", content_id=i, platform="YouTube", **when)
        [x] = self.feed("2027-05-01", "2027-06-01")
        self.assertEqual((x["starts"], x["ends"], x["timezone"]), ("2027-04-30T23:30:00Z", None, "Europe/Berlin"))
        self.assertEqual(self.feed("2027-05-03", "2027-06-01"), [])
        self.assertEqual(self.feed("2027-05-01", "2027-06-01", precision="month"), [])

    def test_timed_posts_use_the_clock_and_not_the_day(self):
        i = self.add("content")
        for year, state in ((PAST, "overdue"), (FUTURE, "scheduled")):
            self.add("posts", content_id=i, platform="X", scheduled_local=f"{year}T10:00", timezone="UTC")
            [x] = self.feed(year, f"{year[:4]}-07-01")
            self.assertEqual(x["status"], state)

    def test_pages_cover_everything_once(self):
        i = self.add("content")
        for n in range(3):
            self.add("campaigns", title=f"c{n}", start_date="2027-03-05")
            self.add("posts", content_id=i, platform=f"p{n}", scheduled_date="2027-03-05")
            self.add("posts", content_id=i, platform=f"q{n}", published_date="2027-03-05")
            self.ok(self.c.post(f"{self.url}/tasks", json={"title": f"t{n}", "due_date": "2027-03-05"}), 201)
        whole = [(x["type"], x["id"]) for x in self.feed()]
        self.assertEqual(len(set(whole)), 12)
        self.assertEqual([(x["type"], x["id"]) for x in self.feed(limit=1)], whole)

    def test_another_project_shows_none_of_them(self):
        a = self.add("campaigns", start_date="2027-03-05")
        self.add("posts", content_id=self.add("content", campaign_id=a), platform="X", scheduled_date="2027-03-05")
        self.assertEqual(len(self.feed()), 2)
        self.assertEqual(self.feed(url=f"/api/v1/projects/{self.project('Q')}"), [])

    def test_moving_a_campaign_moves_no_post(self):
        """Spec §3: changes never cascade."""
        a = self.add("campaigns", start_date="2027-03-05", end_date="2027-03-06")
        i = self.add("posts", content_id=self.add("content", campaign_id=a), platform="X", scheduled_date="2027-03-05")
        before = self.get("posts", i)
        self.ok(self.patch("campaigns", a, start_date="2027-03-12", end_date="2027-03-13"))
        self.assertEqual(self.get("posts", i), before)


class SafetyTests(MarketingCase):
    def test_records_of_another_project_are_out_of_reach(self):
        a = self.add("campaigns")
        x = self.add("content", campaign_id=a)
        i = self.add("posts", content_id=x, platform="YouTube")
        other = f"/api/v1/projects/{self.project('Q')}"
        for kind, record in (("campaigns", a), ("content", x), ("posts", i)):
            with self.subTest(kind=kind):
                url = f"{other}/{kind}/{record}"
                self.assertEqual(self.all_items(f"{other}/{kind}"), [])
                self.assertEqual(self.c.get(url).status_code, 404)
                self.assertEqual(self.c.patch(url, json={"revision": 1}).status_code, 404)
                self.assertEqual(self.c.delete(url, params={"revision": 1}).status_code, 404)
                self.assertEqual(self.get(kind, record)["revision"], 1)
        self.refused(self.c.post(f"{other}/content", json={"title": "x", "campaign_id": a}), "campaign_id")
        self.refused(self.c.post(f"{other}/posts", json={"content_id": x, "platform": "x"}), "content_id")
        self.assertEqual(self.all_items(f"{other}/content", campaign_id=a), [])

    def test_an_archived_project_takes_no_changes(self):
        x = self.add("content")
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": rev}))
        self.assertEqual(self.c.post(f"{self.url}/content", json={"title": "x"}).status_code, 404)
        self.assertEqual(self.c.patch(f"{self.url}/content/{x}", json={"title": "x", "revision": 1}).status_code, 404)

    def test_only_one_of_two_simultaneous_edits_is_saved(self):
        x = self.add("content")
        i = self.add("posts", content_id=x, platform="YouTube")
        for kind, record, field in (("content", x, "title"), ("posts", i, "platform")):
            codes = []
            gate = threading.Barrier(2)

            def send(name, url=f"{self.url}/{kind}/{record}", field=field, codes=codes, gate=gate):
                gate.wait()
                codes.append(self.c.patch(url, json={field: name, "revision": 1}).status_code)

            threads = [threading.Thread(target=send, args=(f"edit {n}",)) for n in range(2)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(sorted(codes), [200, 409], kind)
            self.assertEqual(self.get(kind, record)["revision"], 2)

    def test_backup_and_restore_bring_everything_back(self):
        art = self.ok(self.c.post(f"{self.url}/assets", json={"name": "Key art"}), 201)["id"]
        a = self.add("campaigns", start_date="2027-04-01")
        x = self.add("content", campaign_id=a, asset_ids=[art])
        when = {"scheduled_local": "2027-07-01T18:00", "timezone": "America/New_York"}
        i = self.add("posts", content_id=x, platform="YouTube", **when, published_date=TODAY, views=5)
        before = (self.list("campaigns"), self.list("content"))
        name = self.ok(self.c.post("/api/v1/backups", json={}), 201)["filename"]
        self.ok(self.patch("posts", i, platform="Changed", views=6))
        self.ok(self.archive("content", x))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        body = {"restore_id": v["restore_id"], "confirm": "RESTORE"}
        self.ok(self.c.post("/api/v1/restore/commit", json=body))
        self.assertEqual((self.list("campaigns"), self.list("content")), before)

    def test_an_export_contains_them(self):
        x = self.add("content", title="Exported idea")
        self.add("posts", content_id=x, platform="Somewhere new")
        text = self.c.get(f"/api/v1/exports/{self.p}").text
        self.assertIn("Exported idea", text)
        self.assertIn("Somewhere new", text)

    def test_the_page_can_be_hidden(self):
        rev = self.ok(self.c.get(self.url))["revision"]
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["marketing"], "revision": rev}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["marketing"])


if __name__ == "__main__":
    import unittest

    unittest.main()
