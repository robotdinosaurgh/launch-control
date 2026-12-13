"""GA-4 session hardening (F6): single-use expiring startup token, CSRF on every API request,
CSRF never obtainable from the cookie alone, per-run secrets."""

import threading

from support import AppTestCase
from launch_control import state
from launch_control.services import session as session_svc


class StartupTokenTests(AppTestCase):
    def exchange(self, token=None, client=None):
        c = client or self.client()
        return c.post(
            "/api/session", json={"token": state.TOKEN if token is None else token}, headers={"origin": state.ORIGIN}
        )

    def fresh(self):
        session_svc.new_run_secrets()
        return state.TOKEN

    def test_token_works_exactly_once(self):
        self.fresh()
        first = self.exchange()
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), {"csrf": state.CSRF})
        second = self.exchange()
        self.assertEqual(second.status_code, 403)
        self.assertNotIn("set-cookie", second.headers)
        self.assertNotIn(state.CSRF, second.text)

    def test_wrong_token_does_not_use_up_the_real_one(self):
        self.fresh()
        self.assertEqual(self.exchange("wrong").status_code, 403)
        self.assertEqual(self.exchange("").status_code, 403)
        self.assertEqual(self.exchange().status_code, 200)

    def test_token_expires(self):
        self.fresh()
        state.TOKEN_ISSUED -= state.TOKEN_TTL + 1
        r = self.exchange()
        self.assertEqual(r.status_code, 403)
        self.assertIn("restart", r.json()["message"].lower())

    def test_concurrent_exchanges_have_one_winner(self):
        self.fresh()
        results = []
        barrier = threading.Barrier(8)

        def go():
            c = self.client()
            barrier.wait()
            results.append(self.exchange(client=c).status_code)

        threads = [threading.Thread(target=go) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(results), [200] + [403] * 7)

    def test_non_ascii_token_is_rejected_not_500(self):
        self.fresh()
        self.assertEqual(self.exchange("tök€n").status_code, 403)
        self.assertEqual(self.exchange().status_code, 200)

    def test_exchange_requires_origin(self):
        self.fresh()
        r = self.client().post("/api/session", json={"token": state.TOKEN})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.exchange().status_code, 200, "a refused attempt does not use up the token")

    def test_cookie_attributes(self):
        self.fresh()
        cookie = self.exchange().headers["set-cookie"].lower()
        for attr in ("httponly", "samesite=strict", "path=/"):
            self.assertIn(attr, cookie)

    def test_new_run_secrets_rotates_everything(self):
        old = (state.TOKEN, state.SESSION, state.CSRF)
        session_svc.new_run_secrets()
        new = (state.TOKEN, state.SESSION, state.CSRF)
        for a, b in zip(old, new):
            self.assertNotEqual(a, b)
        self.assertEqual(len(set(new)), 3)
        self.assertEqual(self.c.get("/api/v1/projects").status_code, 401, "old session cookie is dead")


class CsrfTests(AppTestCase):
    """self.c holds a valid session cookie and CSRF header (support.AppTestCase)."""

    def cookie_only(self):
        c = self.client()
        c.cookies.update(self.c.cookies)
        return c

    def test_reads_require_csrf_too(self):
        c = self.cookie_only()
        self.assertEqual(c.get("/api/v1/projects").status_code, 403)
        self.assertEqual(c.get("/api/v1/projects", headers={"x-csrf": "wrong"}).status_code, 403)
        self.assertEqual(c.get("/api/v1/projects", headers={"x-csrf": state.CSRF}).status_code, 200)

    def test_csrf_cannot_be_obtained_with_the_cookie_alone(self):
        """Another loopback service receives our cookie (cookies are not port-isolated)."""
        c = self.cookie_only()
        for method, path in [("GET", "/api/v1/session"), ("GET", "/api/v1/projects"), ("POST", "/api/session")]:
            with self.subTest(path=path):
                r = c.request(method, path, json={} if method == "POST" else None, headers={"origin": state.ORIGIN})
                self.assertNotEqual(r.status_code, 200)
                self.assertNotIn(state.CSRF, r.text)

    def test_resume_endpoint_is_gone(self):
        r = self.c.get("/api/v1/session")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn(state.CSRF, r.text)

    def test_csrf_without_cookie_is_401(self):
        c = self.client()
        self.assertEqual(c.get("/api/v1/projects", headers={"x-csrf": state.CSRF}).status_code, 401)

    def test_wrong_session_cookie_is_401(self):
        c = self.client()
        c.cookies.set("lc_session", "forged")
        self.assertEqual(c.get("/api/v1/projects", headers={"x-csrf": state.CSRF}).status_code, 401)

    def test_non_ascii_header_values_are_rejected_not_500(self):
        r = self.c.get("/api/v1/projects", headers={"x-csrf": "çsrf€".encode("utf-8")})
        self.assertEqual(r.status_code, 403)
        c = self.client()
        r = c.get("/api/v1/projects", headers={"x-csrf": state.CSRF, "cookie": "lc_session=ç€".encode("utf-8")})
        self.assertEqual(r.status_code, 401)

    def test_health_and_static_need_no_session(self):
        for path in ["/api/health", "/", "/app.js", "/app.css", "/calendar.js", "/calendar.css"]:
            self.assertEqual(self.client().get(path).status_code, 200)
