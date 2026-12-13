"""The Windows package (LC-18d, D-071): the program's folders when frozen, the window after a failure, the parts of
the build that are not PyInstaller's, and the smoke script's clean environment. The package itself is built and
checked by scripts\\build_windows.py and scripts\\smoke_package.py, which are too slow for this suite."""

import contextlib
import importlib.util
import io
import logging
import pathlib
import re
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

from launch_control import __version__, launcher, logs, state

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_windows = load("build_windows")
smoke_package = load("smoke_package")


class ProgramFolders(unittest.TestCase):
    def test_from_source_both_are_the_repository(self):
        self.assertEqual(state.program_folders(False, "", sys.executable), (ROOT, ROOT))
        self.assertEqual((state.ROOT, state.INSTALL), (ROOT, ROOT))

    def test_in_the_package_the_files_are_in_internal_beside_the_exe(self):
        root, install = state.program_folders(True, r"D:\Apps\LC\_internal", r"D:\Apps\LC\LaunchControl.exe")
        self.assertEqual((root, install), (pathlib.Path(r"D:\Apps\LC\_internal"), pathlib.Path(r"D:\Apps\LC")))

    def test_every_folder_the_program_reads_by_path_is_in_the_package(self):
        """A folder read as state.ROOT / "x" must be among the spec's datas, or the package fails at run time."""
        read = set()
        for path in (ROOT / "launch_control").rglob("*.py"):
            read |= set(re.findall(r'state\.ROOT\s*/\s*"([^"/]+)', path.read_text(encoding="utf-8")))
        read |= set(re.findall(r'^MIGRATIONS = state\.ROOT / "(\w+)"', (ROOT / "launch_control/migrations.py").read_text(encoding="utf-8"), re.M))  # fmt: skip
        spec = (ROOT / "packaging" / "LaunchControl.spec").read_text(encoding="utf-8")
        packaged = set(re.findall(r'\(str\(REPO / "(\w+)"\), "\1"\)', spec))
        self.assertEqual(read, {"static", "migrations", "templates"})
        self.assertLessEqual(read, packaged)

    def test_the_version_is_one_constant(self):
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        self.assertEqual(build_windows.version(), __version__)
        sources = [ROOT / "app.py", *(ROOT / "launch_control").rglob("*.py")]
        self.assertEqual(
            [p.name for p in sources if f'"{__version__}"' in p.read_text(encoding="utf-8")], ["__init__.py"]
        )

    def test_the_package_folder_is_redacted_from_the_log(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(state, "INSTALL", pathlib.Path(tmp) / "Apps LC"):
            formatter = logs.RedactingFormatter("%(message)s")
            record = logging.LogRecord("t", logging.INFO, __file__, 1, f"read {state.INSTALL / 'README.txt'}", (), None)
            self.assertEqual(formatter.format(record), "read <app>\\README.txt")


class Window(unittest.TestCase):
    """The package's console window closes when the program ends; after a failure it waits for Enter."""

    def hold(self, code, frozen=True, console=True, prompt=None):
        prompt = prompt or mock.Mock()
        result = launcher.hold_window(
            code, frozen=frozen, stdin=io.StringIO(), prompt=prompt, console=lambda s: console
        )
        return result, prompt

    def test_waits_after_a_failure_in_the_package(self):
        code, prompt = self.hold(3)
        self.assertEqual(code, 3)
        prompt.assert_called_once_with("Press Enter to close this window.")

    def test_does_not_wait_otherwise(self):
        for code, frozen, console in [(0, True, True), (3, False, True), (3, True, False)]:
            with self.subTest(code=code, frozen=frozen, console=console):
                self.assertEqual(self.hold(code, frozen, console)[1].call_count, 0)

    def test_end_of_input_or_ctrl_c_closes_it(self):
        for error in (EOFError, KeyboardInterrupt):
            self.assertEqual(self.hold(1, prompt=mock.Mock(side_effect=error))[0], 1)

    def test_nul_and_text_are_not_a_console(self):
        """On Windows, isatty() is true for NUL; nobody can press Enter there."""
        self.assertFalse(launcher.typed_at_console(io.StringIO()))
        self.assertFalse(launcher.typed_at_console(None))
        with open("NUL" if sys.platform == "win32" else "/dev/null") as nul:
            self.assertFalse(launcher.typed_at_console(nul, nul))
            self.assertFalse(launcher.typed_at_console(nul, io.StringIO()))

    def test_run_passes_codes_through_and_prints_an_unexpected_error(self):
        with mock.patch.object(launcher, "hold_window", side_effect=lambda c: c):
            self.assertEqual(launcher.run([], start=lambda argv: 4), 4)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(launcher.run(["--bogus"]), 2)
                self.assertIn("unrecognized arguments", err.getvalue())

                def broken(argv):
                    raise LookupError("no such thing")

                self.assertEqual(launcher.run([], start=broken), 1)
            self.assertIn("LookupError: no such thing", err.getvalue())


def dist_info(site, name, version, licence_files=("LICENSE",), meta=""):
    folder = site / f"{name.replace('-', '_')}-{version}.dist-info"
    (folder / "licenses").mkdir(parents=True)
    (folder / "METADATA").write_text(f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n{meta}\n", "utf-8")
    for file in licence_files:
        (folder / "licenses" / file).write_text(f"{name} licence\n", encoding="utf-8")
    return folder


class Build(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.site = self.tmp / "site-packages"

    def test_the_names_in_the_runtime_lock(self):
        names = build_windows.locked_names((ROOT / "requirements.lock").read_text(encoding="utf-8"))
        self.assertIn("fastapi", names)
        self.assertIn("typing-extensions", names)
        self.assertNotIn("pyinstaller", names)  # a build tool, not part of the program
        self.assertNotIn("playwright", names)
        build = build_windows.locked_names((ROOT / "requirements-build.lock").read_text(encoding="utf-8"))
        self.assertIn("pyinstaller", build)
        self.assertFalse(set(build) & set(names), "the build lock repeats a package of the program")

    def test_licence_files_are_copied_and_listed(self):
        dist_info(self.site, "Some_Pkg", "1.2", ("LICENSE.txt", "NOTICE"), "License-Expression: MIT")
        dist_info(self.site, "other", "3.0", ("COPYING",), "Classifier: License :: OSI Approved :: BSD License")
        dist_info(self.site, "not-shipped", "9.9")
        found = build_windows.collect_notices(self.site, ["some-pkg", "other"], self.tmp / "out")
        self.assertEqual(found, [("other", "3.0", "BSD License"), ("Some_Pkg", "1.2", "MIT")])
        self.assertEqual(
            sorted(p.name for p in (self.tmp / "out" / "some-pkg-1.2").iterdir()), ["LICENSE.txt", "NOTICE"]
        )
        self.assertFalse((self.tmp / "out" / "not-shipped-9.9").exists())

    def test_no_package_without_its_notice(self):
        dist_info(self.site, "bare", "1.0", ())
        with self.assertRaisesRegex(build_windows.BuildError, "bare 1.0 has no licence file"):
            build_windows.collect_notices(self.site, ["bare"], self.tmp / "out")
        with self.assertRaisesRegex(build_windows.BuildError, "Not installed .*: missing"):
            build_windows.collect_notices(self.site, ["missing"], self.tmp / "out")

    def test_the_zip_has_one_top_folder_and_the_same_files_make_the_same_zip(self):
        folder = self.tmp / "LaunchControl"
        (folder / "_internal" / "static").mkdir(parents=True)
        (folder / "LaunchControl.exe").write_bytes(b"MZ")
        (folder / "_internal" / "static" / "index.html").write_text("<html>", encoding="utf-8")
        first, second = self.tmp / "a.zip", self.tmp / "b.zip"
        self.assertEqual(build_windows.write_zip(folder, first), 2)
        build_windows.write_zip(folder, second)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as z:
            self.assertEqual(
                z.namelist(), ["LaunchControl/LaunchControl.exe", "LaunchControl/_internal/static/index.html"]
            )
        self.assertEqual(build_windows.sha256_file(first), build_windows.sha256_file(second))

    def test_the_version_resource(self):
        text = build_windows.version_info("1.4.2")
        self.assertIn("filevers=(1, 4, 2, 0)", text)
        self.assertIn("StringStruct('ProductVersion', '1.4.2')", text)
        compile(text, "version_info.txt", "eval")  # PyInstaller evaluates it as one expression

    def test_the_inventory_lists_everything_bundled(self):
        libraries = build_windows.runtime_libraries(["python312.dll", "libssl-3-x64.dll", "libcrypto-3-x64.dll"])
        versions = {"Python": "3.12.16", "OpenSSL": "3.5.10", "zlib": "1.4", "Expat": "2.9.0"}
        text = build_windows.inventory_text("0.1.0", versions, [("fastapi", "1.0", "MIT")], libraries)
        for part in (
            "Python 3.12.16: PSF-2.0, python\\LICENSE.txt",
            "OpenSSL 3.5.10: Apache-2.0, runtime\\openssl-LICENSE.txt",
            "      libcrypto-3-x64.dll\n      libssl-3-x64.dll",
            "zlib 1.4 (python3*.dll): Zlib",
            "Expat 2.9.0 (pyexpat.pyd): MIT",
            "libmpdec (_decimal.pyd): BSD-2-Clause",
            "fastapi 1.0: MIT",
            "PyInstaller's bootloader",
            "LICENSE.txt and NOTICE.txt",
        ):
            self.assertIn(part, text)
        self.assertNotIn("LC-19", text)

    def test_every_dll_of_the_runtime_has_a_known_licence(self):
        dlls = ["VCRUNTIME140.dll", "api-ms-win-crt-heap-l1-1-0.dll", "libffi-8.dll", "sqlite3.dll", "ucrtbase.dll"]
        found = {library: names for library, _licence, _notice, names in build_windows.runtime_libraries(dlls)}
        self.assertEqual(
            found["Microsoft C runtime"], ["api-ms-win-crt-heap-l1-1-0.dll", "ucrtbase.dll", "VCRUNTIME140.dll"]
        )
        self.assertEqual((found["libffi"], found["SQLite"]), (["libffi-8.dll"], ["sqlite3.dll"]))
        with self.assertRaisesRegex(build_windows.BuildError, "libzstd.dll: a DLL whose licence is not known"):
            build_windows.runtime_libraries(["sqlite3.dll", "libzstd.dll"])

    def test_this_python_has_the_runtime_the_notices_are_for(self):
        versions = build_windows.runtime_versions()
        self.assertTrue(versions["OpenSSL"].startswith("3."))
        self.assertEqual(set(versions), {"Python", "OpenSSL", "SQLite", "zlib", "Expat", "libmpdec"})
        with mock.patch.object(build_windows.ssl, "OPENSSL_VERSION", "OpenSSL 1.1.1w  11 Sep 2023"):
            with self.assertRaisesRegex(build_windows.BuildError, "OpenSSL 1.1.1w"):
                build_windows.runtime_versions()

    def toc(self, *sources):
        """A TOC in PyInstaller's form: nested tuples of (name, source, kind)."""
        entries = [(pathlib.Path(s).stem, str(s), "PYMODULE") for s in sources]
        path = self.tmp / "Analysis-00.toc"
        path.write_text(repr(([str(self.tmp)], [("app", str(self.tmp / "app.py"), "PYSOURCE")], entries)), "utf-8")
        return path

    def record(self, info, *files):
        (info / "RECORD").write_text("".join(f"{f},sha256=x,1\n" for f in files), encoding="utf-8")

    def test_the_bundled_packages_are_found_by_their_files(self):
        self.record(dist_info(self.site, "fastapi", "1.0"), "fastapi/__init__.py", "fastapi-1.0.dist-info/METADATA")
        self.record(dist_info(self.site, "typing_extensions", "4.0"), "typing_extensions.py")
        self.record(dist_info(self.site, "setuptools", "80"), "setuptools/__init__.py", "_distutils_hack/__init__.py")
        self.record(dist_info(self.site, "unused", "1"), "unused/__init__.py")
        toc = self.toc(
            self.site / "fastapi" / "routing.py",
            self.site / "typing_extensions.py",
            self.site / "typing_extensions-4.0.dist-info" / "METADATA",
            self.site / "_distutils_hack" / "__init__.py",
            pathlib.Path(sys.base_prefix) / "Lib" / "json" / "__init__.py",
        )
        self.assertEqual(
            build_windows.bundled_distributions(toc, self.site), {"fastapi", "typing-extensions", "setuptools"}
        )
        stray = self.toc(self.site / "mystery" / "__init__.py")
        with self.assertRaisesRegex(build_windows.BuildError, "mystery in the program belongs to no installed package"):
            build_windows.bundled_distributions(stray, self.site)

    def test_a_bundled_package_without_its_licence_stops_the_build(self):
        build_windows.check_bundled({"fastapi", "pyinstaller"}, ["fastapi", "uvicorn"])
        with self.assertRaisesRegex(
            build_windows.BuildError, "contains packaging, setuptools, which requirements.lock"
        ):
            build_windows.check_bundled({"fastapi", "setuptools", "packaging"}, ["fastapi"])

    def test_the_build_tools_are_kept_out_of_the_program(self):
        spec = (ROOT / "packaging" / "LaunchControl.spec").read_text(encoding="utf-8")
        for name in ("setuptools", "pkg_resources", "_distutils_hack", "distutils", "packaging"):
            self.assertIn(f'"{name}"', spec[spec.index("excludes=") : spec.index("noarchive")])

    def test_the_private_words_are_given_or_left_out_on_purpose(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            build_windows.main([])
        self.assertEqual(stop.exception.code, 2)


class SmokeEnvironment(unittest.TestCase):
    def test_the_program_gets_no_python_and_no_settings(self):
        with mock.patch.dict(
            "os.environ",
            {"PYTHONPATH": "x", "VIRTUAL_ENV": "y", "LC_DATA": "z", "LC_PORT": "1", "SystemRoot": r"C:\Windows"},
        ):
            env = smoke_package.clean_env(pathlib.Path(r"C:\t\local"), pathlib.Path(r"C:\t\b.bat"))
        self.assertFalse({k for k in env if k.startswith(("PYTHON", "LC_")) or k == "VIRTUAL_ENV"})
        self.assertEqual(env["PATH"], r"C:\Windows\System32;C:\Windows\System32\Wbem")
        self.assertEqual((env["LOCALAPPDATA"], env["BROWSER"]), (r"C:\t\local", r"C:\t\b.bat"))

    def test_python_on_the_path_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (pathlib.Path(tmp) / "python.exe").write_bytes(b"")
            with self.assertRaisesRegex(smoke_package.SmokeError, "python.exe is on the PATH"):
                smoke_package.no_python_on(rf"C:\nothing;{tmp}")
            smoke_package.no_python_on(r"C:\nothing")


if __name__ == "__main__":
    unittest.main()
