"""Licences and public documents (LC-19b, D-073): the project's licence, the dependency inventory against every lock,
the notices of the Python runtime's libraries, and the links between the public documents."""

import importlib.util
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "docs" / "DEPENDENCIES.md"
PUBLIC = ["README.md", "CHANGELOG.md", "SECURITY.md", "CONTRIBUTING.md", "docs/DEPENDENCIES.md"]
PUBLIC += ["docs/USER_GUIDE.md", "docs/GETTING_STARTED.md", "docs/DEVELOPMENT.md", "docs/RELEASE.md"]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_windows = load("build_windows")


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def inventory_rows(text):
    """{name: (version, licence)} from every table row of three or more cells; header and rule rows are left out."""
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) >= 3 and not set(cells[0]) <= set("-: ") and cells[0] not in ("Package", "Part"):
            rows[cells[0]] = (cells[1], cells[2])
    return rows


def python_locks():
    """{normalized name: version} of every hashed Python lock."""
    found = {}
    for lock in ("requirements.lock", "requirements-dev.lock", "requirements-build.lock"):
        text = (ROOT / lock).read_text(encoding="utf-8")
        for name, version in re.findall(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s\\;]+)", text, re.M):
            found[normalize(name)] = version
    return found


def npm_lock():
    """{name: (version, licence, dev)} of every package that frontend/package-lock.json installs."""
    packages = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    return {
        key.split("node_modules/")[-1]: (p["version"], p.get("license"), bool(p.get("dev")))
        for key, p in packages.items()
        if key
    }


class ProjectLicence(unittest.TestCase):
    def test_the_licence_is_mit_with_one_holder_named_in_the_notice_and_readme(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License\n\nCopyright (c) 2026 "))
        self.assertIn('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text)
        holder = re.search(r"^Copyright \(c\) 2026 (.+)$", text, re.M).group(1)
        self.assertIn(f"Copyright (c) 2026 {holder}", (ROOT / "NOTICE").read_text(encoding="utf-8"))
        self.assertIn(f"copyright 2026 {holder}", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_the_package_ships_the_licence_and_the_notice(self):
        source = (ROOT / "scripts" / "build_windows.py").read_text(encoding="utf-8")
        self.assertIn('shutil.copyfile(REPO / "LICENSE", folder / "LICENSE.txt")', source)
        self.assertIn('shutil.copyfile(REPO / "NOTICE", folder / "NOTICE.txt")', source)
        self.assertIn("LICENSE.txt and NOTICE.txt", (ROOT / "packaging" / "README.txt").read_text(encoding="utf-8"))

    def test_no_document_still_says_there_is_no_licence(self):
        for name in PUBLIC + ["packaging/README.txt"]:
            text = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(name):
                self.assertNotRegex(text, r"(?i)no licen[cs]e granted|licen[cs]e review is part of LC-19")


class Inventory(unittest.TestCase):
    """docs/DEPENDENCIES.md names every locked package with its version, and nothing that is no longer locked."""

    @classmethod
    def setUpClass(cls):
        cls.rows = inventory_rows(INVENTORY.read_text(encoding="utf-8"))
        cls.families = {name[:-1]: row for name, row in cls.rows.items() if name.endswith("*")}

    def row_of(self, name):
        if name in self.rows:
            return self.rows[name]
        return next((row for prefix, row in self.families.items() if name.startswith(prefix)), None)

    def test_every_python_package_is_listed_with_its_locked_version(self):
        rows = {normalize(n): v for n, (v, _licence) in self.rows.items()}
        for name, version in sorted(python_locks().items()):
            with self.subTest(name):
                self.assertEqual(rows.get(name), version, f"{name} {version} is not in docs/DEPENDENCIES.md")

    def test_every_npm_package_is_listed_with_its_locked_version_and_licence(self):
        for name, (version, licence, _dev) in sorted(npm_lock().items()):
            with self.subTest(name):
                row = self.row_of(name)
                self.assertIsNotNone(row, f"{name} is not in docs/DEPENDENCIES.md")
                self.assertEqual(row, (version, licence))

    def test_nothing_is_listed_that_no_lock_or_runtime_has(self):
        runtime = {e[1] for e in build_windows.RUNTIME_DLLS} | {e[0] for e in build_windows.BUILT_IN}
        pyinstaller = {"PyInstaller bootloader and loader", "PyInstaller run-time hooks"}
        python = set(python_locks())
        npm = set(npm_lock())
        for name in self.rows:
            with self.subTest(name):
                known = (
                    name in runtime
                    or name in pyinstaller
                    or normalize(name) in python
                    or name in npm
                    or (name.endswith("*") and any(n.startswith(name[:-1]) for n in npm))
                )
                self.assertTrue(known, f"{name} is listed but no lock or runtime has it")

    def test_every_runtime_library_of_the_build_is_listed(self):
        for name in [e[1] for e in build_windows.RUNTIME_DLLS] + [e[0] for e in build_windows.BUILT_IN]:
            with self.subTest(name):
                self.assertIn(name, self.rows)
                self.assertEqual(self.rows[name][1].split(",")[0], self.licence_in_build(name))

    def licence_in_build(self, name):
        for entry in build_windows.RUNTIME_DLLS:
            if entry[1] == name:
                return entry[2]
        return next(e[2] for e in build_windows.BUILT_IN if e[0] == name)

    def test_the_compiled_ui_packages_are_the_ones_in_its_notices(self):
        """static/licenses.md, written by the UI build, names what is compiled in; the list says the same."""
        notices = (ROOT / "static" / "licenses.md").read_text(encoding="utf-8")
        compiled = dict(re.findall(r"^## (\S+) - (\S+) \(", notices, re.M))
        shipped = {n: v for n, (v, _licence, dev) in npm_lock().items() if not dev}
        self.assertLessEqual(set(compiled), set(shipped))
        for name, version in compiled.items():
            self.assertEqual(shipped[name], version)
        text = INVENTORY.read_text(encoding="utf-8")
        compiled_table = text[text.index("### User interface packages") : text.index("Installed with them")]
        self.assertEqual(set(inventory_rows(compiled_table)), set(compiled))

    def test_every_shipped_licence_is_permissive(self):
        """Copyleft is allowed only where docs/DEPENDENCIES.md explains it: PyInstaller, and tools never shipped."""
        text = INVENTORY.read_text(encoding="utf-8")
        shipped = inventory_rows(text[: text.index("## Used only to build or test")])
        for name, (_version, licence) in shipped.items():
            with self.subTest(name):
                if "GPL" in licence:
                    self.assertIn("PyInstaller", name)
                    self.assertIn("WITH Bootloader-exception", licence)
                self.assertNotRegex(licence, r"MPL|LGPL|AGPL|SSPL|BUSL|CC-BY-NC")


class RuntimeNotices(unittest.TestCase):
    """packaging/licenses holds the notice every runtime library of the build points to."""

    def test_every_notice_the_build_names_exists(self):
        names = {p.name for p in (ROOT / "packaging" / "licenses").iterdir()}
        for entry in list(build_windows.RUNTIME_DLLS) + list(build_windows.BUILT_IN):
            notice = entry[3].split(",")[0]
            with self.subTest(entry[1] if entry in build_windows.RUNTIME_DLLS else entry[0]):
                folder, _, file = notice.partition("\\")
                self.assertIn(folder, ("runtime", "python"))
                if folder == "runtime":
                    self.assertIn(file, names)

    def test_no_notice_file_is_unused(self):
        named = {e[3].split(",")[0].partition("\\")[2] for e in (*build_windows.RUNTIME_DLLS, *build_windows.BUILT_IN)}
        for path in (ROOT / "packaging" / "licenses").iterdir():
            with self.subTest(path.name):
                self.assertIn(path.name, named)

    def test_the_notices_are_the_licences_they_claim(self):
        folder = ROOT / "packaging" / "licenses"
        expect = {
            "openssl-LICENSE.txt": "Apache License\n                           Version 2.0",
            "libffi-LICENSE.txt": "Permission is hereby granted, free of charge",
            "expat-COPYING.txt": "Permission is hereby granted, free of charge",
            "zlib-LICENSE.txt": "Permission is granted to anyone to use this software for any purpose",
            "liblzma-COPYING.0BSD.txt": "Permission to use, copy, modify, and/or distribute this",
            "sqlite-public-domain.txt": "public domain",
            "python-incorporated-software.txt": "libmpdec",
        }
        for name, phrase in expect.items():
            with self.subTest(name):
                self.assertIn(phrase, (folder / name).read_text(encoding="utf-8"))


class Documents(unittest.TestCase):
    def test_the_public_documents_exist(self):
        for name in ["LICENSE", "NOTICE", *PUBLIC]:
            with self.subTest(name):
                self.assertTrue((ROOT / name).is_file())

    def test_every_relative_link_leads_to_a_file_and_heading(self):
        for name in PUBLIC:
            page = ROOT / name
            text = page.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if re.match(r"[a-z]+:", target):
                    continue
                path, _, anchor = target.partition("#")
                file = (page.parent / path).resolve() if path else page
                with self.subTest(page=name, link=target):
                    self.assertTrue(file.exists(), f"{target} in {name} leads nowhere")
                    if anchor:
                        headings = re.findall(r"^#+ (.+)$", file.read_text(encoding="utf-8"), re.M)
                        slugs = {re.sub(r"[^\w\- ]", "", h).strip().lower().replace(" ", "-") for h in headings}
                        self.assertIn(anchor, slugs)

    def test_the_startup_help_that_bootstrap_points_to_is_in_the_readme(self):
        self.assertIn("'If startup fails'", (ROOT / "scripts" / "bootstrap.py").read_text(encoding="utf-8"))
        self.assertIn("### If startup fails", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_the_changelog_has_the_current_version(self):
        from launch_control import __version__

        self.assertRegex((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), rf"(?m)^## {re.escape(__version__)} ")


if __name__ == "__main__":
    unittest.main()
