"""LC-18b (D-068): lists that stay quick with the amount of data the spec names (§9).

Times depend on the computer, so they are not tested here: scripts/measure_performance.py takes them. These tests count the
work that SQLite does, which is the same everywhere, and compare a project with one that has twice the data."""

import datetime
import pathlib
import sqlite3
from unittest import mock

from fixtures import full_project, large_project
from support import AppTestCase
from launch_control import repository, state
from launch_control.pagination import page
from launch_control.services import backups as backup_svc

STEPS = 100  # SQLite reports after this many instructions of its virtual machine


class WorkCase(AppTestCase):
    def setUp(self):
        super().setUp()
        self.work = 0

        def step():
            self.work += 1

        def connect(*args, **kwargs):
            c = sqlite3.connect(*args, **kwargs)
            c.set_progress_handler(step, STEPS)
            return c

        patch = mock.patch.object(repository, "sqlite3", mock.Mock(wraps=sqlite3, connect=connect))
        patch.start()
        self.addCleanup(patch.stop)


class GrowthTests(WorkCase):
    def work_of(self, size):
        """{path: work} for each list of a project of this size, in a data folder of its own."""
        state.DATA = pathlib.Path(self.tmp.name) / f"size {size}"
        backup_svc.init()
        p = full_project.build(self.c)
        with repository.db() as c:
            large_project.grow(c, p, tasks=10 * size, reports=20 * size, records=10 * size)
        found = {}
        for path in self.requests(p):
            self.work = 0
            r = self.c.get(f"/api/v1/projects/{p}{path}")
            self.assertEqual(r.status_code, 200, path)
            found[path] = self.work
        return found

    def requests(self, p):
        """The lists of the project, and filters and searches that work harder."""
        today = datetime.date.today().isoformat()
        found = [path for path in full_project.lists(self.c, p) if path.count("/") == 1]
        found += [f"/{x}?q=boss" for x in ("tasks", "expenses", "assets", "risks", "resources", "decisions", "content")]
        found += [f"/{x}?q=boss" for x in ("campaigns", "creators", "playtests", "issues", "feedback", "time-sessions")]
        found += ["/tasks?blocked=true", "/tasks?open=true&blocked=false", "/feedback?critical_unlinked=true"]
        found += ["/assets?unresolved=true", "/issues?unresolved=true", "/posts?state=overdue", "/content?overdue=true"]
        found += [f"/creators?suggested=true&today={today}", f"/creators?follow_up_due=true&today={today}"]
        return found

    def test_twice_the_data_is_about_twice_the_work(self):
        small, large = self.work_of(60), self.work_of(120)
        self.assertGreater(len(small), 50)
        # Work that is the same for any size makes the growth smaller. Work for each pair of records makes it 4. Little work
        # says nothing: a search that finds nothing in the small project leaves out whole steps.
        slow = {x: (small[x], large[x]) for x in small if large[x] > 2000 and large[x] > 2.8 * small[x]}
        self.assertEqual(slow, {})


class SinglePassTests(AppTestCase):
    """page() with `row` gives exactly what it gives without."""

    KEYS = [("(a IS NULL)", int), ("coalesce(a,'')", str), ("(-n)", int)]
    TEXTS = [None, "b", "B", "é", "é", "日本", "🎮", "￿", "", "b"]

    def setUp(self):
        super().setUp()
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE t (n INTEGER PRIMARY KEY, a TEXT)")
        self.db.executemany("INSERT INTO t (a) VALUES (?)", [(x,) for x in self.TEXTS * 3])

    def page(self, cursor=None, limit=7, row="n", where="n<>?", args=(5,)):
        return page(
            self.db, name="t", columns="*", source="t", where=where, args=args, keys=self.KEYS,
            cursor=cursor, limit=limit, row=row,
        )  # fmt: skip

    def test_the_same_pages(self):
        for limit in (1, 7, 29, 30, 100):  # 29 rows: also a last page that is exactly full
            cursor, seen = None, []
            while True:
                found = self.page(cursor, limit)
                self.assertEqual(found, self.page(cursor, limit, row=None))
                seen += [x["n"] for x in found["items"]]
                cursor = found["next_cursor"]
                if not cursor:
                    break
            self.assertEqual((len(seen), sorted(seen)), (29, sorted({*range(1, 31)} - {5})))

    def test_a_page_goes_on_when_the_last_row_is_gone(self):
        first = self.page()
        self.db.execute("DELETE FROM t WHERE n=?", (first["items"][-1]["n"],))
        second = self.page(first["next_cursor"])
        self.assertEqual(second, self.page(first["next_cursor"], row=None))
        self.assertFalse({x["n"] for x in first["items"]} & {x["n"] for x in second["items"]})

    def test_nothing_found(self):
        empty = {"items": [], "next_cursor": None, "total": 0}
        self.assertEqual(self.page(where="n>?", args=(99,)), empty)
        cursor = self.page()["next_cursor"]
        self.assertEqual(self.page(cursor, where="n>?", args=(99,)), empty)
