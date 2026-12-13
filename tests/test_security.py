r"""LC-18c security (spec §7, §9): the app works offline and needs no network, loads nothing from elsewhere, starts no
programs, and answers no other site.

Run alone: .venv\Scripts\python.exe -m unittest discover -s tests -p test_security.py -v"""

import pathlib
import re
import socket
import unittest

from e2e_support import E2ECase, expect
import offline_guard
from support import AppTestCase, state

PACKAGE = state.ROOT / "launch_control"
STATIC = state.ROOT / "static"
HOSTILE = "https://evil.example"


def sources(pattern):
    """Names of the app's Python files whose text matches."""
    found = re.compile(pattern, re.M)
    return {f.relative_to(PACKAGE).as_posix() for f in PACKAGE.rglob("*.py") if found.search(f.read_text("utf-8"))}


class OfflineGuard(unittest.TestCase):
    """The guard the browser tests' server runs with refuses and reports every way out, and nothing on this computer."""

    def setUp(self):
        self.reported = []
        self.addCleanup(offline_guard.install(self.reported.append))

    def refused(self, call, *args):
        with self.assertRaisesRegex(OSError, offline_guard.MARK):
            call(*args)

    def test_connections_and_name_lookups_elsewhere_are_refused(self):
        self.refused(socket.create_connection, ("192.0.2.1", 9), 1)  # TEST-NET-1: nothing would answer anyway
        self.refused(socket.getaddrinfo, "example.com", 443)
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            self.refused(s.connect, ("2001:db8::1", 9, 0, 0))
        with socket.socket() as s:
            self.refused(s.connect_ex, ("10.0.0.1", 9))
        self.assertEqual(len(self.reported), 4, self.reported)
        self.assertTrue(all(offline_guard.MARK in r for r in self.reported))

    def test_this_computer_is_reachable(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                pass
            with socket.create_connection(("localhost", port), timeout=2):
                pass
        self.assertEqual(self.reported, [])

    def test_the_browser_tests_server_runs_with_it(self):
        text = (pathlib.Path(__file__).resolve().parent / "e2e_server.py").read_text("utf-8")
        guard, launcher = text.index("offline_guard.install("), text.index("from launch_control import launcher")
        self.assertLess(guard, launcher)  # before any of the app's code is imported


class NothingFromElsewhere(AppTestCase):
    def test_every_answer_allows_only_this_origin(self):
        for path in ("/", "/app.js", "/api/health", "/api/v1/projects", "/api/v1/nothing"):
            policy = self.c.get(path).headers["content-security-policy"]
            rules = dict(rule.strip().split(" ", 1) for rule in policy.split(";"))
            self.assertEqual(
                rules,
                {
                    "default-src": "'self'", "script-src": "'self'", "style-src": "'self'", "object-src": "'none'",
                    "frame-ancestors": "'none'", "base-uri": "'none'", "form-action": "'self'",
                },
                path,
            )  # fmt: skip

    def test_compiled_ui_names_no_other_address_to_load(self):
        # Addresses in the compiled UI are names of XML namespaces and the text of React's error messages: none is
        # loaded. A new one must be looked at and added here.
        known = re.compile(
            r"https?://(www\.w3\.org/(2000/svg|1999/xlink|1998/Math/MathML|XML/1998/namespace)|react\.dev/errors/)"
        )
        files = [f for f in STATIC.iterdir() if f.suffix in (".html", ".js", ".css")]
        self.assertGreaterEqual(len(files), 5)
        unknown = []
        for f in files:
            for m in re.finditer(r"(?:https?:|wss?:)?//[\w.-]+\.[a-z]{2,}[^\s\"'`)]*", f.read_text("utf-8")):
                if not known.match(m.group()):
                    unknown.append((f.name, m.group()[:80]))
        self.assertEqual(unknown, [])

    def test_no_other_site_is_answered(self):
        # No CORS: a page elsewhere gets no permission to read an answer, not even with a valid session.
        for method in ("GET", "OPTIONS"):
            headers = {
                "origin": HOSTILE,
                "access-control-request-method": "POST",
                "access-control-request-headers": "x-csrf",
            }
            r = self.c.request(method, "/api/v1/projects", headers=headers)
            self.assertNotIn("access-control-allow-origin", r.headers, method)
            self.assertNotIn("access-control-allow-credentials", r.headers, method)
            self.assertNotEqual(r.status_code, 200, method)


class NoProgramsAndNoNetworkInTheCode(unittest.TestCase):
    """Spec §7: no shell execution, no arbitrary URL fetch. Only the launcher listens, asks itself whether it is ready,
    and opens the browser."""

    def test_nothing_starts_a_program(self):
        self.assertEqual(
            sources(
                r"\b(subprocess|os\.(system|popen|startfile|exec\w*|spawn\w*|posix_spawn\w*)|pty|ctypes|multiprocessing)\b"
            ),
            set(),
        )
        self.assertEqual(sources(r"^\s*(import|from)\s.*\bwebbrowser\b"), {"launcher.py"})

    def test_only_the_launcher_uses_the_network(self):
        outgoing = r"^\s*(?:import|from)\s.*\b(?:socket|ssl|urllib\.request|http\.client|httpx|requests|aiohttp|ftplib|smtplib)\b"
        self.assertEqual(sources(outgoing), {"launcher.py"})

    def test_the_launcher_listens_on_this_computer_only(self):
        text = (PACKAGE / "launcher.py").read_text("utf-8")
        self.assertEqual(set(re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", text)), {"127.0.0.1"})
        self.assertNotRegex(text, r"0\.0\.0\.0|\"::\"|'::'")


class OfflineInTheBrowser(E2ECase):
    """Every browser test fails on a request that leaves the app's origin, or on a Content-Security-Policy refusal,
    and every one runs against a server without network (`offline_guard`). This shows that both are noticed."""

    def taken(self, found):
        """What a check found, taken away so that the test's own end does not fail on it."""
        out = found[:]
        found.clear()
        return out

    def test_a_request_to_another_origin_is_noticed(self):
        self.page.evaluate("""() => {
          const a = Object.assign(document.createElement('a'), {href: 'http://127.0.0.2:9/x', target: '_blank'})
          a.textContent = 'Elsewhere'
          document.querySelector('#view').append(a)
        }""")
        self.page.get_by_role("link", name="Elsewhere").click()
        self.wait_until(lambda: self.outside, "the request to the other origin was not seen")
        self.assertEqual(self.taken(self.outside), ["http://127.0.0.2:9/x"])

    def test_a_refused_load_is_noticed_twice(self):
        # The Content-Security-Policy refuses it, and the request is still seen.
        self.page.evaluate(
            "() => { const i = new Image(); i.src = 'http://127.0.0.2:9/x.png'; document.body.append(i) }"
        )
        self.wait_until(lambda: self.errors and self.outside, "the refused load was not seen")
        errors, outside = self.taken(self.errors), self.taken(self.outside)
        self.assertEqual(outside, ["http://127.0.0.2:9/x.png"])
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("Content Security Policy", errors[0])
        expect(self.page.locator("#view h1")).to_be_visible()
