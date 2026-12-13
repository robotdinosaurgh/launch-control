"""GA-23 (D-034): the request guard decides on the path the router uses, not on a URL rebuilt from the
Host header and the request target (Starlette advisories PYSEC-2026-161 and PYSEC-2026-248).

These requests are built by hand and sent straight to the ASGI app, because HTTP clients normalise
the Host header and the request target before sending them."""

import asyncio
import unittest

from support import AppTestCase, state, web


def asgi_request(path, host=None, cookie=None, csrf=None, method="GET"):
    """Send one request with exactly this path and these headers; return (status, body)."""
    headers = [(b"host", (host or f"127.0.0.1:{state.PORT}").encode("latin-1"))]
    if cookie:
        headers.append((b"cookie", f"lc_session={cookie}".encode()))
    if csrf:
        headers.append((b"x-csrf", csrf.encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", state.PORT),
    }
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(web.app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return status, body


class RequestGuardTests(AppTestCase):
    def test_baseline_without_and_with_a_session(self):
        self.assertEqual(asgi_request("/api/v1/projects")[0], 401)
        self.assertEqual(asgi_request("/api/v1/projects", cookie=state.SESSION, csrf=state.CSRF)[0], 200)

    def test_host_with_an_injected_path_is_refused(self):
        for host in (
            f"127.0.0.1:{state.PORT}/api/health?",
            f"127.0.0.1:{state.PORT}/api/session#",
            f"127.0.0.1:{state.PORT}@evil.example",
            "evil.example",
        ):
            with self.subTest(host=host):
                self.assertEqual(asgi_request("/api/v1/projects", host=host)[0], 403)

    def test_a_target_without_a_leading_slash_reaches_no_data(self):
        """Without a session, no target form may return project data."""
        self.project("Secret project")
        for path in ("@evil.example/api/v1/projects", "api/v1/projects", "//evil.example/api/v1/projects"):
            with self.subTest(path=path):
                status, body = asgi_request(path)
                self.assertNotEqual(status, 200)
                self.assertNotIn(b"Secret project", body)

    def test_guard_reads_the_routed_path(self):
        """The guard must not read request.url, whose path and host can differ from what the router uses."""
        import inspect

        source = inspect.getsource(web._guarded)
        self.assertNotIn("r.url", source)
        self.assertIn('r.scope["path"]', source)


class NoTelemetryExportTests(unittest.TestCase):
    """D-034: FastAPI requires opentelemetry-api, which does nothing without an SDK. No SDK or exporter may be
    installed, so nothing can leave the machine (local-first, no required network)."""

    def test_no_opentelemetry_sdk_or_exporter_is_installed(self):
        from importlib.metadata import distributions

        names = sorted({(d.metadata["Name"] or "").lower() for d in distributions()})
        self.assertEqual([n for n in names if n.startswith("opentelemetry")], ["opentelemetry-api"])


if __name__ == "__main__":
    unittest.main()
