r"""LC-18c: `scripts/check_package.py` finds private data in a package, and the files a package is made from have none.

Run alone: .venv\Scripts\python.exe -m unittest discover -s tests -p test_package_check.py -v"""

import contextlib
import importlib.util
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_package", ROOT / "scripts" / "check_package.py")
check_package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_package)

# Built from parts, so that this file itself carries no token in a published form.
GITHUB = "gh" + "p_" + "A1b2C3d4" * 5
KEY = "-----BEGIN " + "OPENSSH PRIVATE KEY-----"
AWS = "AKIA" + "Q3EXAMPLE7ZK2M4P"


class Planted(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="lc-package ü ")
        self.addCleanup(tmp.cleanup)
        self.folder = pathlib.Path(tmp.name)

    def put(self, name, content):
        p = self.folder / name
        p.parent.mkdir(parents=True, exist_ok=True)
        (p.write_bytes if isinstance(content, bytes) else lambda t: p.write_text(t, encoding="utf-8"))(content)

    def found(self, words=()):
        return [(f[0], f[2]) for f in check_package.check(check_package.files(self.folder), list(words))]

    def test_a_clean_package_passes(self):
        self.put("app/main.py", "print('hello')\n# C:\\Users\\Public\\Documents and /home/runner/work are generic\n")
        self.put("static/app.js", "const ns = 'http://www.w3.org/2000/svg'\n")
        self.put("README.md", "Your data is in %LOCALAPPDATA%\\LaunchControl, C:\\Users\\<name>\\AppData\\Local.\n")
        self.assertEqual(self.found(["Northwind"]), [])

    def test_data_files_are_found_by_name(self):
        names = [
            "workspace.sqlite", "data/workspace.sqlite-wal", "logs/launch-control.log", "logs/launch-control.log.1",
            "backups/daily-2026-12-11.zip.partial", ".env", "config/.env.local", "keys/id_ed25519", "sign.pfx",
            "instance.lock", "launch-control-game-2026-12-11.launchcontrol.zip", "x.db",
        ]  # fmt: skip
        for name in names:
            self.put(name, b"")
        self.put("environment.py", "")  # not a .env file
        self.assertEqual(sorted(self.found()), sorted((n, "data file") for n in names))

    def test_tokens_in_text_and_in_binary_files(self):
        self.put("a/settings.py", f"TOKEN = '{GITHUB}'\n")
        self.put("a/key.txt", f"line one\n{KEY}\nabc\n")
        self.put("b/blob.bin", b"\x00\x01" + AWS.encode() + b"\xff\xfe")
        self.put("b/compiled.pyc", b"\x00" + ("sk-" + "ant-" + "x" * 40).encode() + b"\x00")
        self.assertEqual(
            sorted(self.found()),
            [("a/key.txt", "private key"), ("a/settings.py", "GitHub token"), ("b/blob.bin", "AWS access key"),
             ("b/compiled.pyc", "AI provider key")],
        )  # fmt: skip
        # Where it is, what kind, and only the first characters.
        [f] = [f for f in check_package.check(check_package.files(self.folder), []) if f[0] == "a/settings.py"]
        self.assertEqual(str(f), "a/settings.py:1: GitHub token (ghp_…)")
        self.assertNotIn(GITHUB[4:], str(f))

    def test_paths_into_a_users_folder(self):
        self.put("one.py", "BUILT = 'C:\\\\Users\\\\Robin Hale\\\\src\\\\launcher.py'\n")
        self.put("two.txt", "/home/robin/build\nD:/Users/robin/x\n/Users/robin.hale/Desktop\n")
        self.put("three.pyc", b"\x00F:\\Users\\robin\\AppData\\x.py\x00")
        self.put("fine.txt", "/usr/home/x is not one, nor is http://example.com/Users/robin, nor C:\\Users\\Public\n")
        # Python's own DLLs carry the build paths of the machines they were built on (D-071).
        self.put(
            "python312.dll", b"\x00C:\\Users\\Administrator\\AppData\\Local\\Temp\\x\x00C:\\Users\\ADMINI~1\\y\x00"
        )
        found = self.found()
        self.assertEqual(
            sorted(found),
            [("one.py", "path into a user's folder"), ("three.pyc", "path into a user's folder")]
            + [("two.txt", "path into a user's folder")] * 3,
        )

    def test_private_words_whole_words_any_case(self):
        self.put("notes.md", "Made for NORTHWIND Quest.\nnorthwinds are not it, nor is northwind_x\n")
        self.put("names/northwind-art.png", b"\x89PNG")
        self.put("ünï.txt", "Kontakt: Zoë Bräuer\n")
        found = self.found(["northwind", "Zoë Bräuer"])
        self.assertEqual(
            sorted(found),
            [("names/northwind-art.png", "private word in the file name"), ("notes.md", "private word"),
             ("ünï.txt", "private word")],
        )  # fmt: skip

    def test_the_accounts_own_name_is_a_private_word(self):
        with mock.patch.object(check_package.getpass, "getuser", return_value="rhale"):
            words = check_package.account_words()
        self.assertIn("rhale", words)
        self.put("x.txt", "built by RHale\n")
        self.assertEqual(self.found(words), [("x.txt", "private word")])

    def test_generic_account_names_are_not_private_words(self):
        with (
            mock.patch.object(check_package.getpass, "getuser", return_value="runneradmin"),
            mock.patch.object(check_package.pathlib.Path, "home", return_value=pathlib.Path("C:/Users/runneradmin")),
        ):
            self.assertEqual(check_package.account_words(), [])


class CommandLine(unittest.TestCase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = check_package.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue() + err.getvalue()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        (self.tmp / "package").mkdir()
        (self.tmp / "package" / "readme.txt").write_text("Northwind\n", encoding="utf-8")
        self.words = self.tmp / "private-words.txt"
        self.words.write_text("# a comment\nnorthwind  # the game\n\n", encoding="utf-8")

    def test_the_private_words_must_be_given_or_left_out_on_purpose(self):
        code, text = self.run_main(str(self.tmp / "package"))
        self.assertEqual(code, 2, text)
        code, text = self.run_main("--without-private-words", str(self.tmp / "package"))
        self.assertEqual(code, 0, text)
        self.assertIn("No private words given", text)

    def test_found_and_not_found(self):
        code, text = self.run_main("--private-words", str(self.words), str(self.tmp / "package"))
        self.assertEqual(code, 1, text)
        self.assertIn("readme.txt:1: private word (Nort…)", text)
        (self.tmp / "package" / "readme.txt").write_text("A game\n", encoding="utf-8")
        code, text = self.run_main("--private-words", str(self.words), str(self.tmp / "package"))
        self.assertEqual(code, 0, text)
        self.assertIn("1 files read, 0 found.", text)

    def test_wrong_use(self):
        empty = self.tmp / "empty.txt"
        empty.write_text("# nothing\n", encoding="utf-8")
        inside = ROOT / "tests" / "fixtures" / "__init__.py"  # any file in the repository
        for argv in (
            ["--private-words", str(self.tmp / "missing.txt")],
            ["--private-words", str(empty)],
            ["--private-words", str(inside)],
            ["--without-private-words", str(self.tmp / "no such folder")],
            ["--without-private-words", "--private-words", str(self.words)],
        ):
            code, text = self.run_main(*argv)
            self.assertEqual(code, 2, (argv, text))


class TheWorkingTree(unittest.TestCase):
    def test_the_files_a_package_is_made_from_carry_no_private_data(self):
        listed = check_package.files()
        for shipped in check_package.SHIPPED:
            self.assertTrue(any(name == shipped or name.startswith(f"{shipped}/") for name, _ in listed), shipped)
        self.assertFalse(
            [n for n, _ in listed if not any(n == s or n.startswith(f"{s}/") for s in check_package.SHIPPED)]
        )
        self.assertIn("packaging/licenses/openssl-LICENSE.txt", {name for name, _ in listed})
        self.assertTrue(any(name == "static/app.js" for name, _ in listed))
        self.assertFalse(any("__pycache__" in name or name.startswith("tests/") for name, _ in listed))
        found = check_package.check(listed, check_package.account_words())
        self.assertEqual([str(f) for f in found], [])

    def test_an_untracked_file_in_the_tree_is_read_too(self):
        stray = ROOT / "launch_control" / "stray-test-file.sqlite"
        self.addCleanup(stray.unlink, missing_ok=True)
        stray.write_bytes(b"SQLite format 3\x00")
        found = check_package.check(check_package.files(), [])
        self.assertIn(("launch_control/stray-test-file.sqlite", 0, "data file", ""), found)


if __name__ == "__main__":
    sys.exit(unittest.main())
