"""Static checks on the browser UI (GA-11a F14, ported to the React sources in GB-3). Behaviour is checked in a
real browser by test_e2e.py; these guard the rules that are easy to break without noticing. They need no Node:
that static/ is what frontend/ builds is checked in CI."""

import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
STATIC = ROOT / "static"
SOURCES = {p.name: p.read_text(encoding="utf-8") for p in (FRONTEND / "src").glob("*.ts*")}
HTML = (STATIC / "index.html").read_text(encoding="utf-8")


class UiStaticTests(unittest.TestCase):
    def test_no_native_dialogs(self):
        # In-page dialogs replace alert/confirm/prompt: they keep focus in the page and form input safe.
        for name, text in SOURCES.items():
            self.assertEqual(re.findall(r"(?<![\w.])(?:window\.)?(?:alert|confirm|prompt)\(", text), [], name)

    def test_user_text_is_never_html_and_nothing_remote_is_named(self):
        for name, text in SOURCES.items():
            self.assertNotRegex(text, r"dangerouslySetInnerHTML|innerHTML|insertAdjacentHTML|\beval\(", name)
            self.assertNotRegex(text, r"https?://", name)

    def test_page_has_skip_link_labelled_dialogs_and_form_error(self):
        self.assertRegex(SOURCES["main.tsx"], r'className="skip"\s+href="#view"')
        self.assertIn('<section id="view" tabIndex={-1}>', SOURCES["main.tsx"])
        self.assertRegex(SOURCES["dialogs.tsx"], r'id="dialog"\s+aria-labelledby="formtitle"')
        self.assertRegex(SOURCES["dialogs.tsx"], r'id="ask"\s+aria-labelledby="asktitle"')
        self.assertRegex(SOURCES["dialogs.tsx"], r'<p id="formerror"[^>]*role="alert"')

    def test_no_inline_script_or_style(self):
        # The Content-Security-Policy allows only same-origin files.
        self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)", HTML), [])
        self.assertNotIn("<style", HTML)
        self.assertNotRegex(HTML, r"\sstyle=")
        self.assertNotRegex(HTML, r"\son[a-z]+=")

    def test_compiled_page_uses_only_the_served_files(self):
        self.assertEqual(sorted(re.findall(r'(?:src|href)="([^"]+)"', HTML)), ["/app.css", "/app.js"])
        self.assertEqual(
            {p.name for p in STATIC.iterdir()},
            {"index.html", "app.js", "app.css", "calendar.js", "calendar.css", "licenses.md"},
        )

    def test_licences_of_the_shipped_packages_are_included(self):
        text = (STATIC / "licenses.md").read_text(encoding="utf-8")
        for name in json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))["dependencies"]:
            self.assertRegex(text, rf"(?m)^## {re.escape(name)} ")

    def test_packages_are_pinned_exactly(self):
        package = json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))
        for name, version in {**package["dependencies"], **package["devDependencies"]}.items():
            self.assertRegex(version, r"^\d+\.\d+\.\d+$", name)

    def test_api_types_are_current(self):
        spec = importlib.util.spec_from_file_location("generate_api_types", ROOT / "scripts" / "generate_api_types.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(
            SOURCES["api-types.ts"], module.document(), "run scripts/generate_api_types.py and build the UI again"
        )
        with self.assertRaises(ValueError):
            module.ts({"type": "object", "properties": {}, "allOf": []})  # unsupported: stops, never a wrong type

    def test_filters_are_saved_per_project(self):
        self.assertIn("localStorage.setItem('lc_view:' + project.id", SOURCES["tasks-page.tsx"])


if __name__ == "__main__":
    unittest.main()
