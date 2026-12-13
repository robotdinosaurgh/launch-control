"""LC-15a (D-060): analytics. Unknown is not zero, rates only from a valid denominator, and the previewed CSV import."""

import base64
import json
import sqlite3
import threading
import unittest.mock

from support import AppTestCase
from launch_control import repository
from launch_control.services import backups, metrics

DAY = "2031-04-30"
TODAY = "2031-05-31"
HEAD = "date,metric,value,unit,denominator,denominator_unit,source,notes"


class MetricCase(AppTestCase):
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

    def post(self, url=None, today=TODAY, **body):
        body = {"metric": "Wishlists", "observed_date": DAY, "unit": "wishlists", "source": "Synthetic Store", **body}
        return self.c.post(f"{url or self.url}/metrics", json=body, params={"today": today})

    def add(self, value="40", url=None, **body):
        return self.ok(self.post(url, value=value, **body), 201)["id"]

    def get(self, i):
        return self.ok(self.c.get(f"{self.url}/metrics/{i}"))

    def patch(self, i, today=TODAY, **body):
        body.setdefault("revision", self.get(i)["revision"])
        return self.c.patch(f"{self.url}/metrics/{i}", json=body, params={"today": today})

    def remove(self, i):
        return self.c.delete(f"{self.url}/metrics/{i}", params={"revision": self.get(i)["revision"]})

    def days(self, **params):
        return [x["observed_date"] for x in self.all_items(f"{self.url}/metrics", **params)]

    def series(self, url=None):
        return self.all_items(f"{url or self.url}/metric-series")

    def chart(self, **series):
        series = {"metric": "Wishlists", "unit": "wishlists", "source": "Synthetic Store", **series}
        return self.ok(self.c.get(f"{self.url}/metric-chart", params=series))

    def audits(self, action):
        with repository.db() as c:
            found = c.execute(
                "SELECT detail_json FROM audit_events WHERE action=? ORDER BY rowid", (action,)
            ).fetchall()
        return [json.loads(r[0]) for r in found]

    def stored(self):
        with repository.db() as c:
            return "\n".join(c.iterdump())

    def body(self, text, columns=None, texts=None):
        raw = text if isinstance(text, bytes) else text.encode("utf-8")
        body = {"content": base64.b64encode(raw).decode()}
        if columns is not None:
            body["columns"] = columns
        if texts is not None:
            body["texts"] = texts
        return body

    def check(self, *args, url=None, today=TODAY):
        return self.c.post(f"{url or self.url}/metric-import/preview", json=self.body(*args), params={"today": today})

    def commit(self, preview, text, texts=None, url=None, today=TODAY, **more):
        body = {**self.body(text, preview["columns"], texts), "digest": preview["digest"], **more}
        return self.c.post(f"{url or self.url}/metric-import/commit", json=body, params={"today": today})

    def file(self, *lines):
        return "\r\n".join([HEAD, *lines]) + "\r\n"

    def row(self, day=DAY, value="40", denominator="", of="", notes=""):
        return f"{day},Wishlists,{value},wishlists,{denominator},{of},Synthetic Store,{notes}"


class ObservationTests(MetricCase):
    def test_every_field_is_kept(self):
        full = {
            "metric": "Wishlist additions ü",
            "observed_date": DAY,
            "unit": "wishlists",
            "denominator_unit": "visits",
            "source": "Synthetic Store",
            "notes": "Sale started\n=not a formula",
        }
        x = self.get(self.add("40", denominator="1000", **full))
        self.assertEqual({k: x[k] for k in full}, full)
        self.assertEqual((x["value"], x["denominator"], x["rate"]), (40, 1000, 0.04))
        exported = self.ok(self.c.get(f"/api/v1/exports/{self.p}"))["tables"]["metrics"]
        self.assertEqual([r["unit"] for r in exported], ["wishlists out of visits"])

    def test_numbers_come_back_as_they_were_entered(self):
        for n, text in enumerate(("0", "0.1", "-5", "-0", "1234.5", "999999999999999", "123456789.123456", "0.000001")):
            with self.subTest(text=text):
                i = self.add(text, observed_date=f"2031-04-{n + 1:02}")
                self.assertEqual(self.get(i)["value"], float(text))
                self.assertEqual(metrics.number(self.get(i)["value"]), "0" if text == "-0" else text)

    def test_what_is_no_plain_number_is_refused(self):
        bad = ["1,234", "1.234,5", "12%", "$5", "1e3", "n/a", "-", "+5", ".5", "5.", "nan", "inf", "1 000", "٣"]
        bad += ["0.1234567", "1234567890123456", "1234567890.123456", 40, 4.5, True]
        for value in bad:
            for field in ("value", "denominator"):
                with self.subTest(field=field, value=value):
                    self.refused(self.post(**{field: value}, denominator_unit="visits"), field)
        self.assertEqual(self.days(), [])

    def test_unknown_is_not_zero(self):
        unknown, zero = self.add(None), self.add("0", observed_date="2031-05-01")
        self.assertIsNone(self.get(unknown)["value"])
        self.assertEqual(self.get(zero)["value"], 0)
        self.assertIsNone(self.get(self.add("", observed_date="2031-05-02"))["value"])
        self.assertEqual([x["value"] for x in self.chart()["points"]], [None, 0, None])
        s = self.series()[0]
        self.assertEqual((s["observations"], s["unknown"], s["latest"]["value"]), (3, 2, None))
        self.ok(self.patch(zero, value=None))
        self.assertIsNone(self.get(zero)["value"])

    def test_a_rate_needs_a_valid_denominator(self):
        for n, (value, denominator, rate) in enumerate(
            [("1", "4", 0.25), ("0", "4", 0), ("4", "4", 1), ("0", "0", None), (None, "4", None), ("4", None, None)]
        ):
            with self.subTest(value=value, denominator=denominator):
                i = self.add(
                    value, denominator=denominator, denominator_unit="visits", observed_date=f"2031-04-{n + 1:02}"
                )
                self.assertEqual(self.get(i)["rate"], rate)
        points = self.chart(denominator_unit="visits")["points"]
        self.assertEqual([x["rate"] for x in points], [0.25, 0, 1, None, None, None])

    def test_denominator_validation(self):
        for value, denominator, unit, field in [
            ("4", "10", None, "denominator_unit"),
            ("4", "10", " ", "denominator_unit"),
            ("11", "10", "visits", "value"),
            ("1", "0", "visits", "value"),
            ("-1", "10", "visits", "value"),
            ("-1", None, "visits", "value"),
            (None, "-1", "visits", "denominator"),
        ]:
            with self.subTest(value=value, denominator=denominator, unit=unit):
                self.refused(self.post(value=value, denominator=denominator, denominator_unit=unit), field)
        for unit in ({"unit": "wishlists out of visits"}, {"unit": "a Out Of b"}):
            self.refused(self.post(value="1", **unit), "unit")
        self.refused(self.post(value="1", denominator_unit="a out of b"), "denominator_unit")
        self.refused(self.post(value="1", unit="wishlists out of"), "unit")
        self.assertEqual(self.get(self.add("1", unit="scout offices"))["unit"], "scout offices")
        i = self.add("4", denominator="10", denominator_unit="visits")
        self.refused(self.patch(i, denominator="3"), "value")  # checked with the stored value
        self.refused(self.patch(i, denominator_unit=None), "denominator_unit")
        self.ok(self.patch(i, denominator=None, denominator_unit=None))
        self.assertEqual((self.get(i)["rate"], self.get(i)["unit"]), (None, "wishlists"))

    def test_bad_input_changes_nothing(self):
        i = self.add()
        bad = [("metric", " "), ("metric", None), ("metric", "x" * 201), ("unit", ""), ("unit", "x" * 101)]
        bad += [
            ("source", "\n"),
            ("observed_date", "2031-02-30"),
            ("observed_date", None),
            ("observed_date", "2031-04"),
        ]
        bad += [("observed_date", "2031-06-01"), ("notes", "x" * 20_001), ("rate", 1), ("project_id", "x")]
        for field, value in bad:
            with self.subTest(field=field, value=str(value)[:20]):
                self.refused(self.patch(i, **{field: value}), field)
                self.refused(self.post(**{"value": "1", field: value}), field)
        self.assertEqual((self.get(i)["revision"], self.days()), (1, [DAY]))

    def test_one_value_for_each_series_and_day(self):
        i = self.add("40")
        message = self.refused(self.post(value="41", source="  synthetic   STORE "), "observed_date")
        self.assertIn("(40 wishlists)", message)
        self.add("41", source="Other store")
        self.add("41", unit="players")
        self.add("41", denominator_unit="visits")
        j = self.add("41", observed_date="2031-04-29")
        self.refused(self.patch(j, observed_date=DAY), "observed_date")
        self.ok(self.patch(i, value="42"))
        self.ok(self.remove(i))
        self.ok(self.patch(j, observed_date=DAY))  # an archived observation gives its day back

    def test_one_spelling_for_each_name(self):
        self.add(metric="Wishlists", source="Store")
        i = self.add(metric="wishLISTS", source="STORE", unit="Wishlists", observed_date="2031-05-01")
        x = self.get(i)
        self.assertEqual((x["metric"], x["source"], x["unit"]), ("Wishlists", "Store", "wishlists"))
        self.assertEqual(len(self.series()), 1)
        only = self.add(metric="follwers", observed_date="2031-05-01")
        self.ok(self.patch(only, metric="Followers"))
        self.ok(self.patch(only, metric="FOLLOWERS"))  # its own spelling does not stand in the way
        self.assertEqual(self.get(only)["metric"], "FOLLOWERS")

    def test_simultaneous_entries_and_stale_edits(self):
        got = []

        def together(action):
            got.clear()
            threads = [threading.Thread(target=lambda n=n: got.append(action(n).status_code)) for n in (1, 2, 3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            return sorted(got)

        self.assertEqual(together(lambda n: self.post(value=str(n))), [201, 422, 422])
        i = self.ok(self.c.get(f"{self.url}/metrics"))["items"][0]["id"]
        self.assertEqual(together(lambda n: self.patch(i, value=str(10 + n), revision=1)), [200, 409, 409])
        self.assertEqual(self.c.delete(f"{self.url}/metrics/{i}", params={"revision": 1}).status_code, 409)

    def test_the_audit_log_keeps_every_change(self):
        i = self.add("40")
        self.ok(self.patch(i, value="41", notes="Read again"))
        self.ok(self.patch(i, notes="Only the note"))
        self.ok(self.remove(i))
        self.assertEqual(self.audits("metric.changed"), [{"before": {"value": 40}, "after": {"value": 41}}])
        self.assertEqual([x["value"] for x in self.audits("metric.archived")], [41])


class SeriesTests(MetricCase):
    def test_order_filters_and_pages(self):
        self.add("1", observed_date="2031-04-01")
        self.add("3", observed_date="2031-04-03")
        self.add("2", observed_date="2031-04-02")
        self.add("5", observed_date="2031-04-04", denominator_unit="visits", denominator="50")
        self.add("7", observed_date="2031-04-05", source="Other")
        for limit in (1, 2, 100):
            self.assertEqual(
                self.days(limit=limit), ["2031-04-05", "2031-04-04", "2031-04-03", "2031-04-02", "2031-04-01"]
            )
        self.assertEqual(
            self.days(unit="wishlists", source="Synthetic Store"), ["2031-04-03", "2031-04-02", "2031-04-01"]
        )
        self.assertEqual(self.days(unit="wishlists", denominator_unit="visits"), ["2031-04-04"])
        self.assertEqual(self.days(source="Other"), ["2031-04-05"])
        self.assertEqual(self.days(metric="Wish"), [])
        series = self.series()
        self.assertEqual(self.all_items(f"{self.url}/metric-series", limit=1), series)
        self.assertEqual(
            [(s["source"], s["denominator_unit"], s["observations"], s["latest"]["value"]) for s in series],
            [("Other", None, 1, 7), ("Synthetic Store", None, 3, 3), ("Synthetic Store", "visits", 1, 5)],
        )
        self.assertEqual(series[2]["latest"]["rate"], 0.1)

    def test_sources_are_never_added_up(self):
        self.add("1")
        self.add("2", source="Other")
        self.assertEqual([x["value"] for x in self.chart()["points"]], [1])

    def test_a_long_chart_says_that_it_is_cut(self):
        for n in range(4):
            self.add(str(n), observed_date=f"2031-04-0{n + 1}")
        with unittest.mock.patch.object(metrics, "MAX_POINTS", 3):
            found = self.chart()
        self.assertEqual(([x["value"] for x in found["points"]], found["total"]), ([1, 2, 3], 4))

    def test_nothing_recorded(self):
        self.assertEqual((self.series(), self.days(), self.chart()), ([], [], {"points": [], "total": 0}))


class ImportTests(MetricCase):
    def test_preview_changes_nothing_and_commit_does_exactly_that(self):
        text = self.file(
            self.row("2031-04-01", "40", "1000", "visits", '"Sale, ""big"" one"'),
            self.row("2031-04-02", "", "1000", "visits"),
            self.row("2031-04-03", "0", "0", "visits"),
        )
        before = self.stored()
        v = self.ok(self.check(text))
        self.assertEqual(self.stored(), before)
        self.assertEqual(
            (v["rows"], v["new"], v["unknown"], v["duplicates"], v["rejected"], v["missing"]), (3, 3, 1, [], [], [])
        )
        self.assertEqual(
            [(x["line"], x["value"], x["rate"]) for x in v["sample"]], [(2, 40, 0.04), (3, None, None), (4, 0, None)]
        )
        done = self.ok(self.commit(v, text), 201)
        self.assertEqual((done["imported"], done["duplicates"], done["left_out"]), (3, 0, 0))
        self.assertTrue(done["backup"].startswith("pre-import-"))
        found = self.all_items(f"{self.url}/metrics")
        self.assertEqual([x["value"] for x in found], [0, None, 40])
        self.assertEqual((found[2]["notes"], found[2]["denominator_unit"]), ('Sale, "big" one', "visits"))
        self.assertEqual([(a["imported"], a["series_count"]) for a in self.audits("metric.imported")], [(3, 1)])

    def test_a_second_import_of_the_same_file_adds_nothing(self):
        text = self.file(self.row("2031-04-01"), self.row("2031-04-02", ""))
        v = self.ok(self.check(text))
        self.ok(self.commit(v, text), 201)
        self.assertIn("changed since the check", self.refused(self.commit(v, text), None, 409))
        again = self.ok(self.check(text))
        self.assertEqual((again["new"], len(again["rejected"])), (0, 0))
        self.assertEqual(
            [(x["line"], x["reason"]) for x in again["duplicates"]], [(2, "Already recorded"), (3, "Already recorded")]
        )
        self.assertIn("nothing new", self.refused(self.commit(again, text), None))
        more = self.file(self.row("2031-04-01"), self.row("2031-04-03", "50"))
        v = self.ok(self.check(more))
        self.assertEqual((v["new"], len(v["duplicates"])), (1, 1))
        self.ok(self.commit(v, more), 201)
        self.assertEqual(self.days(), ["2031-04-03", "2031-04-02", "2031-04-01"])

    def test_rejected_rows_are_shown_with_the_reason_and_stop_the_import(self):
        self.add("7", observed_date="2031-04-09")
        self.add(None, observed_date="2031-04-10")
        rejected = [
            (self.row("30.04.2031"), "year-month-day"),
            (self.row("2031-02-30"), "does not exist"),
            (self.row(""), "it is blank"),
            (self.row("2031-06-01"), "has not come yet"),
            (self.row("2031-04-02", '"1,234"'), "plain number"),
            (self.row("2031-04-02", "4%"), "plain number"),
            (self.row("2031-04-02", "n/a"), "plain number"),
            (self.row("2031-04-02", "11", "10", "visits"), "from 0 to 10"),
            (self.row("2031-04-02", "1", "10"), "counted from"),
            (self.row("2031-04-02", "1", "-1", "visits"), "less than nothing"),
            (self.row("2031-04-02") + ",extra", "9 cells"),
            (f"{DAY},,1,wishlists,,,Synthetic Store,", "metric: it is blank"),
            (f"{DAY},Wishlists,1,x out of y,,,Synthetic Store,", "own field"),
            (self.row("2031-04-09", "8"), "already recorded as 7 wishlists"),
            (self.row("2031-04-10", "8"), "already recorded as not known"),
            (self.row("2031-04-11", "1"), "Lines 17, 18 have different numbers"),
            (self.row("2031-04-11", ""), "Lines 17, 18 have different numbers"),
        ]
        text = self.file(*(r for r, _ in rejected), self.row("2031-04-12"))
        v = self.ok(self.check(text))
        self.assertEqual([x["line"] for x in v["rejected"]], list(range(2, 19)))
        for x, (row, why) in zip(v["rejected"], rejected):
            with self.subTest(row=row):
                self.assertIn(why, x["reason"])
        self.assertTrue(v["rejected"][0]["text"].startswith("30.04.2031 | Wishlists | 40"))
        before = self.stored()
        self.refused(self.commit(v, text), "leave_out_rejected")
        self.assertEqual(self.stored(), before)
        done = self.ok(self.commit(v, text, leave_out_rejected=True), 201)
        self.assertEqual((done["imported"], done["left_out"]), (1, 17))
        self.assertEqual(self.days(), ["2031-04-12", "2031-04-10", "2031-04-09"])
        self.assertEqual(self.chart()["points"][0]["value"], 7)  # never replaced

    def test_a_row_repeated_in_the_file_counts_once(self):
        text = self.file(self.row(), self.row().replace("Synthetic Store", "synthetic store"), self.row("2031-05-01"))
        v = self.ok(self.check(text))
        self.assertEqual(
            (v["new"], [(x["line"], x["reason"]) for x in v["duplicates"]]), (2, [(3, "The same as line 2")])
        )
        self.ok(self.commit(v, text), 201)
        self.assertEqual(len(self.series()), 1)

    def test_what_changed_since_the_preview_is_not_imported(self):
        text = self.file(self.row())
        v = self.ok(self.check(text))
        for other in (
            self.commit(v, self.file(self.row(value="41"))),
            self.commit({**v, "digest": "x"}, text),
            self.commit({**v, "columns": {**v["columns"], "notes": None}}, text),
            self.commit({**v, "columns": {**v["columns"], "source": None}}, text, {"source": "Other"}),
        ):
            self.refused(other, None, 409)
        i = self.add("40")
        self.refused(self.commit(v, text), None, 409)
        self.ok(self.remove(i))
        self.ok(self.commit(v, text), 201)

    def test_columns_can_be_chosen_and_the_rest_is_the_same_for_every_row(self):
        text = "sep=,\r\nDateLocal,Game,Adds,Deletes\r\n2031-04-01,G,12,3\r\n2031-04-02,G,,0\r\n"
        v = self.ok(self.check(text))
        self.assertEqual((v["headings"], v["digest"]), (["DateLocal", "Game", "Adds", "Deletes"], None))
        self.assertEqual(v["missing"], ["observed_date", "metric", "value", "unit", "source"])
        texts = {"metric": "Wishlist additions", "unit": "wishlists", "source": "Synthetic Store"}
        v = self.ok(self.check(text, {"observed_date": "DateLocal", "value": "Adds"}, texts))
        self.assertEqual((v["missing"], v["new"], v["unknown"], v["sample"][0]["line"]), ([], 2, 1, 3))
        self.ok(self.commit(v, text, texts), 201)
        self.assertEqual([x["value"] for x in self.chart(metric="Wishlist additions")["points"]], [12, None])
        self.refused(self.check(text, {"observed_date": "Nope"}), "observed_date")
        self.refused(self.check(text, {"metric": "Game"}, texts), "metric")
        v = self.ok(self.check(text, {"observed_date": "DateLocal", "value": "Adds", "denominator": "Deletes"}, texts))
        self.assertEqual(v["missing"], ["denominator_unit"])

    def test_separators_headings_and_line_numbers(self):
        for text in (
            "﻿Day;Metric;Value;Unit;Source\n2031-04-01;W;1.5;x;S\n",
            "\n,,,,\nOBSERVED DATE\tmetric\tvalue\tunit\tsource\r\n2031-04-01\tW\t1.5\tx\tS".replace(
                ",,,,", "\t\t\t\t"
            ),
            "date,metric,value,unit,source,\n2031-04-01,W, 1.5 ,x,S,\n,,,,,\n\n",
        ):
            with self.subTest(text=text):
                v = self.ok(self.check(text))
                self.assertEqual((v["missing"], v["rows"], v["new"], v["rejected"]), ([], 1, 1, []))
                self.assertEqual(v["sample"][0]["value"], 1.5)
        text = self.file(self.row("2031-04-01", notes='"two\nlines"'), self.row("bad"))
        self.assertEqual(self.ok(self.check(text))["rejected"][0]["line"], 4)

    def test_a_file_that_cannot_be_read(self):
        for raw, why in [
            (b"\xff\xfed\x00a\x00", "UTF-8"),
            ("date,metric\n2031-04-01,ü".encode("cp1252"), "UTF-8"),
            (b"date\x00,metric\n", "UTF-8"),
            (b" \r\n\r\n", "empty"),
            (b"date,value,Value,value\n1,2,3,4\n", "Two columns"),
            (b'date,value\n2031-04-01,"open\n', "from line 2"),
        ]:
            with self.subTest(raw=raw):
                self.assertIn(why, self.refused(self.check(raw), "content"))
        self.refused(self.c.post(f"{self.url}/metric-import/preview", json={"content": "not base64!"}), "content")
        self.assertEqual(self.check(b"a," * 600_000).status_code, 413)
        many = "date,value\n" + "2031-04-01,1\n" * 5001
        self.assertIn("5001 rows", self.refused(self.check(many), "content"))

    def test_the_largest_file(self):
        """5,000 rows are checked and imported as a whole."""
        rows = [f"2031-04-01,M{n},{n},x,,,S," for n in range(5000)]
        v = self.ok(self.check(self.file(*rows)))
        self.assertEqual((v["new"], len(v["sample"])), (5000, 20))
        self.assertEqual(self.ok(self.commit(v, self.file(*rows)), 201)["imported"], 5000)
        self.assertEqual(self.db_count("metrics"), 5000)

    def test_an_import_that_fails_leaves_nothing_behind(self):
        text = self.file(self.row("2031-04-01"), self.row("2031-04-02"))
        v = self.ok(self.check(text))
        before = self.stored()
        with unittest.mock.patch.object(backups, "backup", side_effect=OSError("disk full")):
            r = self.commit(v, text)
        self.assertEqual((r.status_code, "nothing was imported" in r.json()["message"]), (500, True))
        calls = []

        def insert(c, table, d, real=metrics.insert):
            calls.append(d)
            if len(calls) == 2:
                raise sqlite3.OperationalError("disk I/O error")
            real(c, table, d)

        with unittest.mock.patch.object(metrics, "insert", insert):
            self.assertEqual(self.commit(v, text).status_code, 500)
        self.assertEqual(self.stored(), before)

    def test_simultaneous_imports(self):
        text, got = self.file(self.row()), []
        v = self.ok(self.check(text))
        threads = [threading.Thread(target=lambda: got.append(self.commit(v, text).status_code)) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((sorted(got), self.days()), ([201, 409, 409], [DAY]))


class ScopeTests(MetricCase):
    def test_project_isolation(self):
        other = f"/api/v1/projects/{self.project('B')}"
        text = self.file(self.row(value="41"))
        i = self.add("40", source="SYNTHETIC store")
        for r in (
            self.c.get(f"{other}/metrics/{i}"),
            self.c.patch(f"{other}/metrics/{i}", json={"value": "1", "revision": 1}),
            self.c.delete(f"{other}/metrics/{i}", params={"revision": 1}),
            self.post("/api/v1/projects/nope", value="1"),
            self.check(text, url="/api/v1/projects/nope"),
        ):
            self.assertEqual(r.status_code, 404, r.text)
        self.assertEqual((self.series(other), self.all_items(f"{other}/metrics")), ([], []))
        # The same day, and another spelling, are no conflict in another project. A preview counts for one project.
        v = self.ok(self.check(text, url=other))
        self.assertEqual((v["new"], v["sample"][0]["source"]), (1, "Synthetic Store"))
        self.refused(self.commit(v, text, leave_out_rejected=True), None, 409)
        self.ok(self.commit(v, text, url=other), 201)
        self.assertEqual(self.get(i)["value"], 40)
        self.assertEqual([x["value"] for x in self.all_items(f"{other}/metrics")], [41])

    def test_an_archived_project_refuses(self):
        i, text = self.add(), self.file(self.row("2031-04-01"))
        v = self.ok(self.check(text))
        self.ok(self.c.post(f"{self.url}/archive", json={"revision": 1}))
        self.assertEqual(self.c.patch(f"{self.url}/metrics/{i}", json={"value": "1", "revision": 1}).status_code, 404)
        self.assertEqual(self.post(value="1", observed_date="2031-04-02").status_code, 404)
        self.assertEqual(self.commit(v, text).status_code, 404)

    def test_the_page_can_be_hidden(self):
        self.ok(self.c.patch(self.url, json={"hidden_modules": ["analytics"], "revision": 1}))
        self.assertEqual(self.ok(self.c.get(self.url))["hidden_modules"], ["analytics"])

    def test_backup_and_restore_and_the_backup_before_an_import(self):
        i = self.add("4", denominator="10", denominator_unit="visits")
        text = self.file(self.row("2031-04-01", ""))
        name = self.ok(self.commit(self.ok(self.check(text)), text), 201)["backup"]
        self.assertEqual(len(self.days()), 2)
        self.ok(self.patch(i, value=None))
        v = self.ok(self.c.post("/api/v1/restore/preview", json={"filename": name}))
        self.ok(self.c.post("/api/v1/restore/commit", json={"restore_id": v["restore_id"], "confirm": "RESTORE"}))
        self.assertEqual((self.days(), self.get(i)["rate"]), ([DAY], 0.4))
