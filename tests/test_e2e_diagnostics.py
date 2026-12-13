"""What a failed browser test prints (LC-19c): the page's last requests and answers, and what it showed. A failure
seen only on CI then explains itself in the log."""

import contextlib
import io
import unittest
from unittest import mock

import e2e_support
from e2e_support import E2ECase, expect


class FailedSoFar(unittest.TestCase):
    """tearDown knows whether the test method failed, from unittest's own outcome."""

    def outcome_in_teardown(self, body):
        seen = []

        class Case(unittest.TestCase):
            def test_it(self):
                body(self)

            def tearDown(self):
                seen.append(e2e_support.failed_so_far(self))

        Case("test_it").run(unittest.TestResult())
        return seen

    def test_a_pass_a_failure_and_an_error(self):
        self.assertEqual(self.outcome_in_teardown(lambda case: None), [False])
        self.assertEqual(self.outcome_in_teardown(lambda case: case.fail("no")), [True])
        self.assertEqual(self.outcome_in_teardown(lambda case: 1 / 0), [True])

    def test_another_tests_failure_in_the_same_result_does_not_count(self):
        seen = []

        class Case(unittest.TestCase):
            def test_fails(self):
                self.fail("no")

            def test_passes(self):
                pass

            def tearDown(self):
                seen.append((self._testMethodName, e2e_support.failed_so_far(self)))

        unittest.TestSuite([Case("test_fails"), Case("test_passes")]).run(unittest.TestResult())
        self.assertEqual(seen, [("test_fails", True), ("test_passes", False)])

    def test_a_skip_is_not_a_failure(self):
        self.assertEqual(self.outcome_in_teardown(lambda case: case.skipTest("later")), [False])

    def test_without_unittest_outcome_the_state_is_printed(self):
        self.assertTrue(e2e_support.failed_so_far(object()))


class ShortUrl(unittest.TestCase):
    def test_the_origin_goes_and_tokens_and_fragments_never_show(self):
        origin = "http://127.0.0.1:5123"
        short = e2e_support.short_url
        self.assertEqual(short(origin, origin), "/")
        self.assertEqual(short(origin + "/api/v1/projects?limit=100", origin), "/api/v1/projects?limit=100")
        self.assertEqual(short(origin + "/start?token=abc123&x=1#t", origin), "/start?token=<redacted>&x=1")
        self.assertEqual(short(origin + "/#secret", origin), "/")
        self.assertEqual(short("http://127.0.0.2:9/x?Token=1", origin), "http://127.0.0.2:9/x?Token=<redacted>")


class PageState(E2ECase):
    def test_requests_answers_and_what_the_page_shows(self):
        self.new_project("Diagnosed")
        with self.assertRaises(e2e_support.PlaywrightError):
            self.api("v1/projects/no-such-project")
        state = self.page_state()
        lines = state.splitlines()
        self.assertTrue(lines[0].startswith(f"--- The browser after {self.id()} ("), lines[0])
        self.assertIn("Requests, oldest first:", lines)
        self.assertRegex(state, r"\n  [\d.]+ -> POST /api/v1/projects\n")
        self.assertRegex(state, r"\n  [\d.]+ <- 201 POST /api/v1/projects\n")
        self.assertRegex(state, r"\n  [\d.]+ <- 404 GET /api/v1/projects/no-such-project\n")
        self.assertNotIn(self.server.origin, state)
        self.assertNotIn("#", "".join(line for line in lines if line.startswith("  ")))
        for name in ("Heading", "Notice", "Dialog", "Question"):
            self.assertTrue(any(line.startswith(f"{name}: [") for line in lines), name)

    def test_only_the_newest_requests_are_kept(self):
        for _ in range(e2e_support.STATE_REQUESTS):  # twice as many lines: a request and its answer
            self.api("health")
        self.assertEqual(len(self.requests), e2e_support.STATE_REQUESTS)

    def test_teardown_prints_it_after_a_failure_and_not_after_a_pass(self):
        expect(self.page.locator("#view h1")).to_be_visible()
        for failed, printed in ((False, ""), (True, "--- The browser after ")):
            err = io.StringIO()
            with mock.patch.object(e2e_support, "failed_so_far", return_value=failed), contextlib.redirect_stderr(err):
                self.tearDown()
            if printed:
                self.assertIn(printed, err.getvalue())
                self.assertIn("Requests, oldest first:", err.getvalue())
            else:
                self.assertEqual(err.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
