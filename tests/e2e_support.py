"""Browser end-to-end harness (GA-11b, D-003, D-023): the real launcher in a subprocess with a temporary
data folder, driven by Playwright through the Microsoft Edge already installed on Windows.

The tests skip, with the reason, when Playwright or Edge is missing, or when LC_E2E=0."""

import base64
import collections
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from fixtures import synthetic_phase1 as fx  # noqa: E402
from offline_guard import MARK as OUTGOING  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

try:
    from playwright.sync_api import Error as PlaywrightError, expect, sync_playwright
except ImportError:  # the dev lock is not installed
    sync_playwright = None
    expect = None
    PlaywrightError = Exception

_SKIP = None
# What a failed browser test prints (LC-19c): the page's last requests and answers, and what it showed.
STATE_REQUESTS = 80  # lines: a request and its answer are two; the Overview alone makes 16 requests
STATE_PARTS = (("Heading", "#view h1"), ("Notice", "#notice"), ("Dialog", "#dialog"), ("Question", "#ask"))


def failed_so_far(case):
    """Whether the test method of `case` has failed, asked in tearDown. unittest adds a failure or an error to the
    result as soon as the test method raises, before tearDown; its own `_outcome.success` cannot tell, because
    it is set again while tearDown runs. The result is reached through `_outcome`, which is private: without it,
    the answer is "failed", so the state is printed rather than lost."""
    result = getattr(getattr(case, "_outcome", None), "result", None)
    if not hasattr(result, "failures") or not hasattr(result, "errors"):
        return True
    return any(test is case for test, _ in [*result.failures, *result.errors])


def short_url(url, origin):
    """A request as the log shows it: the path and query on the app's origin, without a fragment or a token."""
    url = url.split("#", 1)[0]
    if url == origin or url.startswith(origin + "/"):
        url = url[len(origin) :] or "/"
    return re.sub(r"(?i)(token=)[^&]*", r"\1<redacted>", url)


def skip_reason():
    """Why the browser tests cannot run here, or None. Checked once per run."""
    global _SKIP
    if _SKIP is None:
        if os.environ.get("LC_E2E") == "0":
            _SKIP = "LC_E2E=0"
        elif sync_playwright is None:
            _SKIP = "Playwright is not installed (pip install --require-hashes -r requirements-dev.lock)"
        else:
            try:
                with sync_playwright() as p:
                    p.chromium.launch(channel="msedge", headless=True).close()
                _SKIP = ""
            except PlaywrightError as e:
                _SKIP = f"Microsoft Edge could not be started by Playwright: {str(e).splitlines()[0]}"
    return _SKIP or None


# The compiled UI has no page globals, so setup and checks call the API with the page's own session.
PAGE_API = """async ([path, method, body]) => {
  const r = await fetch('/api/' + path, {
    method,
    headers: {'Content-Type': 'application/json', 'X-CSRF': localStorage.getItem('lc_csrf')},
    body: body === null ? undefined : JSON.stringify(body),
  });
  const j = await r.json();
  if (!r.ok) throw Error(`${method} ${path}: HTTP ${r.status} ${j.message}`);
  return j;
}"""


class Server:
    """The launcher (`launch_control.launcher.main`) on a random port with its own data folder."""

    def __init__(self, data):
        self.data = pathlib.Path(data)
        self.url_file = self.data.parent / "startup-url.txt"
        self.log = open(self.data.parent / "server-output.txt", "w+", encoding="utf-8")
        env = {**os.environ, "LC_DATA": str(self.data), "PYTHONIOENCODING": "utf-8"}
        env.pop("LC_PORT", None)
        self.proc = subprocess.Popen(
            [sys.executable, str(HERE / "e2e_server.py"), str(self.url_file)],
            env=env,
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )
        deadline = time.monotonic() + 30
        while not self.url_file.exists():
            if self.proc.poll() is not None or time.monotonic() > deadline:
                self.stop()
                raise RuntimeError("the launcher did not start: " + self.output())
            time.sleep(0.1)
        self.startup_url = self.url_file.read_text(encoding="utf-8")
        self.origin = self.startup_url.split("/#")[0]

    def output(self):
        self.log.flush()
        self.log.seek(0)
        return self.log.read()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(10)
        self.log.close()


class E2ECase(unittest.TestCase):
    """One launcher and one browser context (so the session survives) per test class; a page per test."""

    @classmethod
    def setUpClass(cls):
        reason = skip_reason()
        if reason:
            raise unittest.SkipTest(reason)
        cls.tmp = tempfile.TemporaryDirectory(prefix="lc-e2e-", ignore_cleanup_errors=True)
        cls.server = Server(pathlib.Path(cls.tmp.name) / "data folder ü")
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(channel="msedge", headless=os.environ.get("LC_E2E_HEADED") != "1")
        cls.context = cls.browser.new_context(accept_downloads=True, viewport={"width": 1280, "height": 900})
        cls.context.set_default_timeout(10_000)
        # LC-18c: every request of every page, popups included, stays on the app's own origin.
        cls.outside = []
        cls.context.on("request", lambda r: cls.leaves(r.url) and cls.outside.append(r.url))
        page = cls.context.new_page()
        page.goto(cls.server.startup_url)
        expect(page.locator("#view h1")).to_be_visible()
        page.close()

    @classmethod
    def tearDownClass(cls):
        # Stop the launcher the way Quit does, so it closes its log and database; kill it only as a fallback.
        if getattr(cls, "context", None) and cls.server.proc.poll() is None:
            try:
                page = cls.context.new_page()
                page.goto(cls.server.origin + "/")
                page.evaluate(PAGE_API, ["v1/shutdown", "POST", {}])
                cls.server.proc.wait(15)
            except Exception:
                pass
        for name in ("context", "browser"):
            obj = getattr(cls, name, None)
            if obj:
                obj.close()
        if getattr(cls, "pw", None):
            cls.pw.stop()
        if getattr(cls, "server", None):
            cls.server.stop()
        if getattr(cls, "tmp", None):
            cls.tmp.cleanup()

    def setUp(self):
        self.errors = []
        self.page = self.context.new_page()
        # Page errors and console errors other than failed requests (expected 4xx/409 answers) fail the test.
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.on(
            "console",
            lambda m: m.type == "error" and "Failed to load resource" not in m.text and self.errors.append(m.text),
        )
        # Every request and answer of the page, the newest kept; printed if the test fails (LC-19c).
        self.requests = collections.deque(maxlen=STATE_REQUESTS)
        origin = self.server.origin
        self.page.on(
            "request",
            lambda r: self.requests.append(f"{time.monotonic():.3f} -> {r.method} {short_url(r.url, origin)}"),
        )
        self.page.on(
            "response",
            lambda r: self.requests.append(
                f"{time.monotonic():.3f} <- {r.status} {r.request.method} {short_url(r.url, origin)}"
            ),
        )
        self.page.goto(self.server.origin + "/")
        expect(self.page.locator("#view h1")).to_be_visible()
        self.addCleanup(self.page.close)

    @classmethod
    def leaves(cls, url):
        # edge:// and chrome:// are the browser's own pages, such as its list of downloads after a file is saved.
        here = (cls.server.origin + "/", "data:", "blob:", "about:", "edge://", "chrome://")
        return not (url == cls.server.origin or url.startswith(here))

    def tearDown(self):
        if failed_so_far(self) or self.errors:
            # On stderr, which does not fail on any character; a new line, after the runner's "F" or "E".
            print("\n" + self.page_state(), file=sys.stderr, flush=True)
        self.assertEqual(self.errors, [], "browser errors")
        outside, self.outside[:] = self.outside[:], []
        self.assertEqual(outside, [], "requests that left the app's origin")
        refused = [line for line in self.server.output().splitlines() if OUTGOING in line]
        self.assertEqual(refused, [], "the server tried to reach the network")

    def page_state(self):
        """What the page last asked and showed: printed when a test fails, so that a failure seen only on CI
        explains itself in the log."""
        lines = [f"--- The browser after {self.id()} ({time.monotonic():.3f}) ---", "Requests, oldest first:"]
        lines += [f"  {r}" for r in self.requests]
        for name, selector in STATE_PARTS:
            try:
                texts = self.page.locator(selector).all_inner_texts()
            except PlaywrightError as e:  # the page or the browser is gone
                texts = [f"<{type(e).__name__}>"]
            lines.append(f"{name}: {texts}")
        return "\n".join(lines)

    # Helpers -------------------------------------------------------------
    def api(self, path, method="GET", body=None):
        """Call the API from the page, with its session (for setup and checks, not for the steps under test)."""
        return self.page.evaluate(PAGE_API, [path, method, body])

    def wait_until(self, condition, message):
        """Poll from Python: Playwright's wait_for_function needs eval, which the app's CSP refuses."""
        deadline = time.monotonic() + 10
        while not condition():
            self.assertLess(time.monotonic(), deadline, message)
            self.page.wait_for_timeout(25)

    def click(self, name, exact=True):
        self.page.get_by_role("button", name=name, exact=exact).click()

    def nav(self, name):
        self.page.locator("#nav").get_by_role("button", name=name, exact=True).click()
        expect(self.page.locator("#view h1")).to_have_text(name)

    def ask(self):
        return self.page.locator("#ask")

    def form(self):
        return self.page.locator("#dialog")

    def field(self, name):
        return self.page.locator(f"#fields [name={name}]")

    def notice(self):
        return self.page.locator("#notice")

    def new_project(self, name):
        self.click("New project")
        self.field("name").fill(name)
        self.form().get_by_role("button", name="Save").click()
        expect(self.form()).to_be_hidden()
        expect(self.page.locator("#projects option:checked")).to_have_text(name)

    def select_project(self, name):
        self.page.locator("#projects").select_option(label=name)
        expect(self.page.locator("#view p.muted").first).to_contain_text(name)

    def archive_file(self, data=None):
        path = pathlib.Path(self.tmp.name) / f"phase1-{time.monotonic_ns()}.zip"
        path.write_bytes(data or fx.build_archive())
        return path

    def import_archive(self, path):
        with self.page.expect_file_chooser() as chooser:
            self.click("Import Phase I ZIP")
        chooser.value.set_files(str(path))
        expect(self.ask()).to_be_visible()

    def check_newest_backup(self):
        """Start restoring the newest backup: the question with what is in it."""
        self.nav("Backups and transfer")
        self.page.get_by_role("button", name="Restore the backup of").first.click()
        expect(self.ask().locator("h2")).to_have_text("Replace all current data?")

    def export(self, what, button="Export project"):
        """The file of an export, saved in the temporary folder under its own name."""
        self.click(button)
        self.ask().locator("select").select_option(label=what)
        with self.page.expect_download() as download:
            self.ask().get_by_role("button", name="Export").click()
        path = pathlib.Path(self.tmp.name) / download.value.suggested_filename
        download.value.save_as(path)
        return path

    def choose_project_file(self, path):
        self.nav("Backups and transfer")
        with self.page.expect_file_chooser() as chooser:
            self.click("Import project file")
        chooser.value.set_files(str(path))

    def project_ids(self):
        return [p["id"] for p in self.items("v1/projects")]

    def items(self, path):
        """Every item of a paginated list."""
        items, cursor = [], None
        while True:
            query = {"limit": 100, **({"cursor": cursor} if cursor else {})}
            page = self.api(path + ("&" if "?" in path else "?") + urllib.parse.urlencode(query))
            items += page["items"]
            cursor = page["next_cursor"]
            if not cursor:
                return items

    def dependencies(self, p, task_id):
        return self.api(f"v1/projects/{p}/tasks/{task_id}")["dependencies"]

    @staticmethod
    def b64(data):
        return base64.b64encode(data).decode()
