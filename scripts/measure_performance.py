"""Measure Launch Control with the amount of data the spec names (§9; LC-18b). Needs requirements-dev.lock and Edge.

Usage (from the repository root, on an otherwise idle computer):
    .venv\\Scripts\\python.exe scripts\\measure_performance.py [--routes] [--pages] [--quick] [--keep FOLDER]

Makes synthetic projects in a temporary folder: 10 with 10,000 tasks each, one of them with 50,000 reports and rows in
every table. Then it starts the real launcher and measures what a user waits for:

  routes  each read request over HTTP, one at a time: the first one, the median and the slowest of 5 (target: 500 ms),
          and some changes
  pages   in Edge: the Overview right after a start (target: 2 s), then each page, from the click until nothing moves any more and
          until it is complete

--keep makes the data in FOLDER, or uses what an earlier run made there. --quick makes a tenth of the data. Your own data
folder is never touched. The figures are those of this computer: they are a measure, not a promise."""

import argparse
import contextlib
import datetime
import os
import pathlib
import platform
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "tests")]

import httpx  # noqa: E402
import e2e_support  # noqa: E402
import support  # noqa: E402
from fixtures import full_project, large_project  # noqa: E402
from launch_control import repository, state  # noqa: E402

LIST_TARGET, OVERVIEW_TARGET = 500, 2000  # ms, spec §9
PAGE_TARGET = 1000  # ms; the spec has none for other pages. This is ours: more than that interrupts what one is doing.

# When the page last changed, and when its height last did: from then on nothing moves any more, also where a list to
# choose from is still filling up.
WATCH = """() => {
  window.__changed = window.__moved = 0
  let height = 0
  const look = () => {
    window.__changed = performance.now()
    const h = document.querySelector('#view')?.offsetHeight ?? 0
    if (h !== height) window.__moved = window.__changed
    height = h
  }
  new MutationObserver(look)
    .observe(document, { subtree: true, childList: true, characterData: true, attributes: true })
}"""
OPEN = """name => {
  const b = [...document.querySelectorAll('#nav button')].find(b => b.textContent === name)
  window.__clicked = performance.now()
  b.click()
}"""


class _Case(support.AppTestCase):
    """The client of the tests, outside a test run."""

    def runTest(self):
        pass


def make(folder, scale):
    """The data folder with the synthetic projects; returns the ID of the large one."""
    case = _Case()
    case.setUp()
    state.DATA = folder
    try:
        support.backup_svc.init()
        p = full_project.build(case.c)
        with repository.db() as c:
            c.execute(
                "UPDATE projects SET settings_json=json_remove(settings_json,'$.hidden_modules') WHERE id=?", (p,)
            )
            large_project.grow(c, p, tasks=10_000 // scale, reports=50_000 // scale, records=2_000 // scale)
            large_project.more_projects(c, 9, tasks=10_000 // scale, reports=500 // scale)
        r = case.c.get(f"/api/v1/exports/{p}/file", params={"with_files": True})  # reads its own file back
        if r.status_code != 200:
            raise SystemExit(f"The synthetic project is not one the app would make: {r.text}")
    finally:
        case.doCleanups()
    (folder.parent / "project.txt").write_text(p, encoding="utf-8")
    return p


def routes(p):
    """(name, path) of each read request a page makes, with the filters that cost something."""
    with sqlite3.connect(state.DATA / "workspace.sqlite") as c:

        def one(table, where="1"):
            sql = f"SELECT id FROM {table} WHERE project_id=? AND archived_at IS NULL AND {where} ORDER BY rowid DESC"
            return c.execute(sql, (p,)).fetchone()[0]

        theme, report, task = one("themes"), one("feedback"), one("tasks")
        review, creator, asset = one("weekly_reviews", "snapshot_json IS NULL"), one("creators"), one("assets")
        resource, milestone = one("resources"), one("milestones")
    c.close()
    today = datetime.date.today()
    year = f"start={today.year}-01-01&end={today.year}-12-31"
    month = f"start={today.replace(day=1)}&end={today.replace(day=28)}"
    zone = "timezone=Europe/Berlin"
    found = """
        tasks | tasks?sort=created | tasks?sort=release&relative=true | tasks?open=true | tasks?blocked=true
        tasks?open=true&blocked=false | tasks?status=done | tasks?q=boss | tasks?q=nothingatall | milestones | months
        recurrences | events | budget | expenses | expenses?q=boss | assets | assets?q=boss | assets?unresolved=true
        risks | risks?unresolved=true | resources | resources?q=boss | resource-tags | reviews | decisions
        decisions?q=boss | campaigns | content | content?q=boss | posts | creators | creators?suggested=true
        creators?q=boss | outreach | playtests | playtests?q=boss | playtest-summary | issues | issues?q=boss
        issues?unresolved=true | feedback | feedback?q=boss | feedback?q=nothingatall | feedback?status=new
        feedback?status=approved | feedback?sentiment=negative | feedback?category=bug | feedback?source=Steam
        feedback?critical_unlinked=true | feedback-summary | themes | metrics | metrics?metric=Metric 3 | metric-series
        metric-chart?metric=Metric 3&source=Store&unit=people | release-checks?kind=gate | release-checks?kind=launch
        release-checks?kind=support | time-sessions | time-sessions?q=boss | timer"""
    paths = [x.strip() for line in found.strip().splitlines() for x in line.split("|")]
    paths += [
        f"calendar?{month}", f"calendar?{year}", f"calendar?{year}&precision=month", f"feedback?theme={theme}",
        f"feedback/{report}", f"tasks/{task}", f"reviews/{review}", f"creators/{creator}", f"assets/{asset}/reviews",
        f"resources/{resource}", f"milestones/{milestone}/reviews", f"time-summary?{year}&{zone}",
        f"time-by-task?{year}&{zone}", f"time-sessions?{year}&{zone}",
    ]  # fmt: skip
    base = f"/api/v1/projects/{p}"
    names = {theme: "{theme}", report: "{id}", task: "{id}", review: "{id}", creator: "{id}", asset: "{id}"}
    names |= {resource: "{id}", milestone: "{id}"}

    def name(path):
        for i, label in names.items():
            path = path.replace(i, label)
        return path

    return [("projects", "/api/v1/projects"), ("project", base), ("backups", "/api/v1/backups")] + [
        (name(x), f"{base}/{x}") for x in paths
    ]


@contextlib.contextmanager
def serve(folder):
    (folder.parent / "startup-url.txt").unlink(missing_ok=True)  # of an earlier start
    server = e2e_support.Server(folder)
    try:
        yield server
    finally:
        server.stop()


@contextlib.contextmanager
def session(server):
    """A client with the session that the startup link gives."""
    with httpx.Client(base_url=server.origin, headers={"origin": server.origin}, timeout=120) as c:
        r = c.post("/api/session", json={"token": server.startup_url.split("#")[1]})
        c.headers["x-csrf"] = r.raise_for_status().json()["csrf"]
        yield c


def measure_routes(folder, p):
    found = []
    with serve(folder) as server, session(server) as c:

        def ask(path):
            start = time.perf_counter()
            r = c.get(path)
            took = (time.perf_counter() - start) * 1000
            if r.status_code != 200:
                raise SystemExit(f"{path}: {r.status_code} {r.text}")
            return took, r

        def add(name, path):
            first, r = ask(path)
            rest = [ask(path)[0] for _ in range(5)]
            found.append((name, first, statistics.median(rest), max(rest), len(r.content)))
            return r

        for name, path in routes(p):
            r = add(name, path)
            if name in ("tasks", "feedback", "expenses"):  # a page further on costs no less than the first
                for _ in range(20):
                    cursor = r.json()["next_cursor"]
                    if not cursor:
                        break
                    r = c.get(path, params={"cursor": cursor})
                else:
                    add(f"{name} (page 22)", f"{path}?cursor={cursor}")
    found.sort(key=lambda x: -x[2])
    print(f"\n{'request':<62}{'first':>8}{'median':>8}{'slowest':>9}{'kB':>7}")
    for name, first, median, worst, size in found:
        late = "  over" if median > LIST_TARGET else ""
        print(f"{name:<62}{first:>8.0f}{median:>8.0f}{worst:>9.0f}{size / 1024:>7.0f}{late}")


def measure_changes(folder, p):
    """Records that a user adds and edits, and a change that has to wait for the daily backup."""
    shutil.rmtree(folder / "backups", ignore_errors=True)
    with serve(folder) as server, session(server) as c:
        url = f"/api/v1/projects/{p}"

        def send(method, path, code=200, **body):
            start = time.perf_counter()
            r = c.request(method, f"{url}/{path}", json=body)
            took = (time.perf_counter() - start) * 1000
            if r.status_code != code:
                raise SystemExit(f"{method} {path}: {r.status_code} {r.text}")
            return took, r.json()

        waited, _ = send("POST", "tasks", 201, title="The first change of the day")
        print(f"\nThe first change, sent at once, waits for the daily backup: {waited:.0f} ms")
        text = f"A report that nobody wrote before {time.time_ns()}"
        found = {}
        for n in range(5):
            took, t = send("POST", "tasks", 201, title="Measured")
            found.setdefault("add a task", []).append(took)
            took, saved = send("PATCH", f"tasks/{t['id']}", priority="P0", revision=1)
            found.setdefault("edit a task", []).append(took)
            about = {"completion_note": "Done", "revision": saved["revision"]}
            found.setdefault("complete a task", []).append(send("POST", f"tasks/{t['id']}/complete", **about)[0])
            took, f = send("POST", "feedback", 201, source="Forum", original_text=f"{text} {n}")
            found.setdefault("add a report", []).append(took)
            review = {"categories": ["bug"], "status": "no_action", "revision": 1}
            found.setdefault("review a report", []).append(send("PATCH", f"feedback/{f['id']}", **review)[0])
    for name, times in found.items():
        late = "  over" if statistics.median(times) > LIST_TARGET else ""
        print(f"{name:<62}{times[0]:>8.0f}{statistics.median(times):>8.0f}{max(times):>9.0f}{late}")


def measure_pages(folder, p):
    shutil.rmtree(folder / "backups", ignore_errors=True)  # so that the first start makes the backup of the day
    with e2e_support.sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        for start in ("first start of the day", "second start", "third start"):
            with serve(folder) as server:
                context = browser.new_context(viewport={"width": 1280, "height": 900})
                waiting = set()
                context.on("request", lambda r: waiting.add(r))
                context.on("requestfinished", lambda r: waiting.discard(r))
                context.on("requestfailed", lambda r: waiting.discard(r))
                context.add_init_script(f"({WATCH})(); if (!localStorage.lc_project) localStorage.lc_project = '{p}'")
                page = context.new_page()
                page.goto(server.startup_url)
                e2e_support.expect(page.locator("#view h2").first).to_be_visible(timeout=120_000)
                _, took = quiet(page, waiting)
                late = "  over" if took > OVERVIEW_TARGET else ""
                print(f"Overview, {start}, nothing in the browser's cache: {took:.0f} ms{late}", flush=True)
                if start == "third start":
                    each_page(page, waiting)
                context.close()
        browser.close()


def each_page(page, waiting):
    found = []
    for name in page.locator("#nav button").all_inner_texts():
        times = []
        for _ in range(3):
            page.evaluate(OPEN, "Settings" if name != "Settings" else "Archived projects")
            quiet(page, waiting)
            page.evaluate(OPEN, name)
            times.append(quiet(page, waiting))
        nodes = page.evaluate("document.querySelectorAll('#view *').length")
        found.append((name, *(statistics.median(x) for x in zip(*times)), nodes))
    print(f"\n{'page, from the click (median of 3)':<36}{'in place':>10}{'complete':>10}{'elements':>10}")
    for name, placed, complete, nodes in sorted(found, key=lambda x: -x[2]):
        late = "  over" if placed > PAGE_TARGET else ""
        print(f"{name:<36}{placed:>10.0f}{complete:>10.0f}{nodes:>10}{late}", flush=True)


def quiet(page, waiting):
    """Milliseconds from the click (or the start of the page) until nothing moves any more, and until its last change."""
    deadline = time.monotonic() + 120
    calm = 0
    while time.monotonic() < deadline:
        page.wait_for_timeout(25)
        # Between two pages of a long list there is a moment without a request.
        calm = 0 if waiting else calm + 1
        if calm > 15 and page.evaluate("performance.now() - window.__changed > 400"):
            return page.evaluate("[window.__moved, window.__changed].map(t => t - (window.__clicked ?? 0))")
    raise SystemExit("The page never came to rest")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--routes", action="store_true", help="only the requests")
    parser.add_argument("--pages", action="store_true", help="only the pages")
    parser.add_argument("--quick", action="store_true", help="a tenth of the data")
    parser.add_argument("--keep", metavar="FOLDER", help="make the data here, or use what is here")
    args = parser.parse_args()
    both = args.routes == args.pages
    with tempfile.TemporaryDirectory(prefix="lc-performance-", ignore_cleanup_errors=True) as tmp:
        root = pathlib.Path(args.keep or tmp).resolve()
        folder = root / "data"
        if (root / "project.txt").exists():
            p = (root / "project.txt").read_text(encoding="utf-8")
        else:
            if folder.exists():
                raise SystemExit(f"{folder} is there already, and this script did not finish making it.")
            root.mkdir(parents=True, exist_ok=True)
            start = time.perf_counter()
            p = make(folder, 10 if args.quick else 1)
            print(f"Made the data in {time.perf_counter() - start:.0f} s")
        state.DATA = folder
        size = (folder / "workspace.sqlite").stat().st_size / 1024**2
        print(
            f"{platform.platform()}, {os.environ.get('PROCESSOR_IDENTIFIER', '')}, Python {platform.python_version()}"
        )
        print(f"SQLite {sqlite3.sqlite_version}, database of {size:.0f} MB")
        if both or args.pages:
            measure_pages(folder, p)
        if both or args.routes:
            measure_routes(folder, p)
            measure_changes(folder, p)


if __name__ == "__main__":
    main()
