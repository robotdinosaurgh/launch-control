"""The release (LC-19c, D-074): what the build records in BUILD.txt, and scripts\\release.py's checks of the
CHANGELOG, the tag, the ZIP and the private words. Git runs in temporary repositories; nothing here builds."""

import contextlib
import datetime
import importlib.util
import io
import pathlib
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
GIT = shutil.which("git")
C1 = "1" * 40


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_windows = load("build_windows")
release = load("release")

CHANGELOG = """# Changelog

Intro.

## 0.2.0 — not yet released

- Later.

## 0.1.0 — 2026-12-12

The first version.

### Projects
- Several projects.

## 0.0.9 — 2026-11-01

- Old.
"""


class Changelog(unittest.TestCase):
    def test_a_dated_entry_gives_its_date_and_only_its_own_text(self):
        date, body = release.changelog_entry(CHANGELOG, "0.1.0")
        self.assertEqual(date, datetime.date(2026, 12, 12))
        self.assertEqual(body, "The first version.\n\n### Projects\n- Several projects.\n")

    def test_the_last_entry_runs_to_the_end(self):
        self.assertEqual(release.changelog_entry(CHANGELOG, "0.0.9")[1], "- Old.\n")

    def test_an_entry_without_a_real_date_is_refused(self):
        for heading in ("## 0.2.0 — not yet released", "## 0.2.0", "## 0.2.0 — 2026-13-01", "## 0.2.0 — 12/12/2026"):
            with self.subTest(heading=heading), self.assertRaisesRegex(release.ReleaseError, "no release date"):
                release.changelog_entry(heading + "\n\n- x\n", "0.2.0")

    def test_a_missing_version_is_refused_and_a_longer_one_is_not_taken_for_it(self):
        with self.assertRaisesRegex(release.ReleaseError, "no entry for 0.1"):
            release.changelog_entry(CHANGELOG, "0.1")
        with self.assertRaisesRegex(release.ReleaseError, "no entry for 1.0.0"):
            release.changelog_entry(CHANGELOG, "1.0.0")

    def test_the_repository_changelog_has_an_entry_for_the_current_version(self):
        # Dated only in the release commit (docs/RELEASE.md, step 1); until then the entry says so.
        from launch_control import __version__

        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        try:
            release.changelog_entry(text, __version__)
        except release.ReleaseError as e:
            self.assertIn("no release date (not yet released)", str(e))


class BuildText(unittest.TestCase):
    def test_round_trip(self):
        for commit, modified in ((C1, False), (C1, True), (None, True)):
            with self.subTest(commit=commit, modified=modified):
                text = build_windows.build_text("0.1.0", commit, modified)
                self.assertEqual(
                    build_windows.read_build_text(text), {"version": "0.1.0", "commit": commit, "clean": not modified}
                )

    def test_the_text_says_a_modified_tree_is_not_a_release_build(self):
        self.assertEqual(
            build_windows.build_text("0.1.0", C1, True),
            f"Launch Control 0.1.0\nSource commit: {C1}\nSource tree: modified (not a release build)\n",
        )

    def test_anything_else_is_refused(self):
        good = build_windows.build_text("0.1.0", C1, False)
        for text in ("", good.replace("0.1.0", "0.1"), good.replace(C1, C1[:12]), good.replace("clean", "Clean"),
                     good + "More: x\n", "\n".join(good.splitlines()[:2])):  # fmt: skip
            with self.subTest(text=text), self.assertRaises(ValueError):
                build_windows.read_build_text(text)


@unittest.skipUnless(GIT, "git is not installed")
class GitTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="lc-release-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.repo / ".gitignore").write_text("dist/\n", encoding="utf-8")
        (self.repo / "CHANGELOG.md").write_text(CHANGELOG, encoding="utf-8")
        self.commit("first")

    def git(self, *args):
        config = ("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                  "-c", "tag.gpgsign=false", "-c", "core.hooksPath=nul", "-c", "core.autocrlf=false")  # fmt: skip
        done = subprocess.run([GIT, *config, *args], cwd=self.repo, capture_output=True, text=True, check=True)
        return done.stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


class SourceState(GitTestCase):
    def test_a_clean_tree_gives_its_commit(self):
        self.assertEqual(build_windows.source_state(self.repo), (self.git("rev-parse", "HEAD"), False))

    def test_a_changed_or_untracked_file_is_modified_but_an_ignored_one_is_not(self):
        (self.repo / "dist").mkdir()
        (self.repo / "dist" / "x.zip").write_bytes(b"x")
        self.assertFalse(build_windows.source_state(self.repo)[1])
        (self.repo / "new.txt").write_text("x", encoding="utf-8")
        self.assertTrue(build_windows.source_state(self.repo)[1])
        (self.repo / "new.txt").unlink()
        (self.repo / "CHANGELOG.md").write_text("changed", encoding="utf-8")
        self.assertTrue(build_windows.source_state(self.repo)[1])

    def test_outside_git_there_is_no_commit(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        self.assertEqual(build_windows.source_state(outside), (None, True))


class Tag(GitTestCase):
    def test_an_annotated_tag_on_head_that_main_contains_passes(self):
        head = self.git("rev-parse", "HEAD")
        self.git("tag", "-a", "v0.1.0", "-m", "Launch Control 0.1.0")
        self.assertEqual(release.tag_problems(self.repo, "0.1.0"), ([], head))

    def test_no_tag(self):
        problems, commit = release.tag_problems(self.repo, "0.1.0")
        self.assertEqual((problems, commit), (["There is no tag v0.1.0."], None))

    def test_a_lightweight_tag(self):
        self.git("tag", "v0.1.0")
        self.assertIn("lightweight", " ".join(release.tag_problems(self.repo, "0.1.0")[0]))

    def test_a_tag_that_is_not_on_head(self):
        self.git("tag", "-a", "v0.1.0", "-m", "x")
        (self.repo / "later.txt").write_text("x", encoding="utf-8")
        self.commit("later")
        problems, _ = release.tag_problems(self.repo, "0.1.0")
        self.assertEqual(len(problems), 1)
        self.assertIn("not on HEAD", problems[0])

    def test_a_tag_that_main_does_not_contain(self):
        self.git("switch", "-q", "-c", "lc-19c-release")
        (self.repo / "later.txt").write_text("x", encoding="utf-8")
        self.commit("later")
        self.git("tag", "-a", "v0.1.0", "-m", "x")
        self.assertEqual(
            release.tag_problems(self.repo, "0.1.0")[0], ["main does not contain v0.1.0: fast-forward main to it."]
        )

    def test_a_modified_tree(self):
        self.git("tag", "-a", "v0.1.0", "-m", "x")
        (self.repo / "stray.txt").write_text("x", encoding="utf-8")
        problems, commit = release.tag_problems(self.repo, "0.1.0")
        self.assertIsNotNone(commit)
        self.assertEqual(len(problems), 1)
        self.assertIn("untracked", problems[0])


def make_zip(path, files, sums=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    if sums:
        pathlib.Path(f"{path}.sha256").write_text(f"{build_windows.sha256_file(path)}  {path.name}\n", encoding="ascii")
    return path


def package(commit=C1, ver="0.1.0", modified=False, **extra):
    files = {
        "LaunchControl/LaunchControl.exe": b"MZ",
        "LaunchControl/BUILD.txt": build_windows.build_text(ver, commit, modified),
        "LaunchControl/README.txt": "Generic text.\n",
    }
    files.update(extra)
    return {k: v for k, v in files.items() if v is not None}


class Zip(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="lc-release-zip-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.path = self.tmp / "dist" / release.zip_name("0.1.0")

    def problems(self, files, sums=True):
        make_zip(self.path, files, sums)
        return release.zip_problems(self.path, "0.1.0", C1)

    def test_a_good_package_passes(self):
        self.assertEqual(self.problems(package()), [])

    def test_no_zip(self):
        self.assertIn("build it", release.zip_problems(self.path, "0.1.0", C1)[0])

    def test_the_checksum_file_must_be_there_and_match(self):
        self.assertEqual(self.problems(package(), sums=False), [f"There is no {self.path.name}.sha256."])
        pathlib.Path(f"{self.path}.sha256").write_text(f"{'0' * 64}  {self.path.name}\n", encoding="ascii")
        self.assertIn("does not match", release.zip_problems(self.path, "0.1.0", C1)[0])
        digest = build_windows.sha256_file(self.path)
        pathlib.Path(f"{self.path}.sha256").write_text(f"{digest}  other.zip\n", encoding="ascii")
        self.assertIn("does not match", release.zip_problems(self.path, "0.1.0", C1)[0])

    def test_one_top_folder_with_the_program(self):
        problems = self.problems(package(**{"Other/x.txt": "x", "LaunchControl/LaunchControl.exe": None}))
        self.assertEqual(len(problems), 2)
        self.assertIn("one folder LaunchControl, not LaunchControl, Other", problems[0])
        self.assertIn("no LaunchControl.exe", problems[1])

    def test_build_text_missing_or_unreadable(self):
        self.assertIn("built before LC-19c", self.problems(package(**{"LaunchControl/BUILD.txt": None}))[0])
        self.assertIn("cannot be read", self.problems(package(**{"LaunchControl/BUILD.txt": "nonsense"}))[0])

    def test_version_commit_and_clean_tree_must_be_the_release(self):
        self.assertIn("version 0.0.9, not 0.1.0", self.problems(package(ver="0.0.9"))[0])
        self.assertIn(f"built from {'2' * 40}, not the tag's {C1}", self.problems(package(commit="2" * 40))[0])
        self.assertIn("built from no commit", self.problems(package(commit=None, modified=True))[0])
        self.assertEqual(self.problems(package(modified=True)), ["The ZIP was built from a modified working tree."])


class PrivateWords(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="lc-release-words-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.tree = self.tmp / "tree"
        (self.tree / "launch_control").mkdir(parents=True)
        (self.tree / "launch_control" / "a.py").write_text("generic = 1\n", encoding="utf-8")

    def test_a_word_in_the_zip_or_the_tree_is_found_and_said_where(self):
        zip_path = make_zip(self.tmp / "p.zip", package(**{"LaunchControl/notes.txt": "about Zephyrine Quest\n"}))
        found = release.private_findings(zip_path, self.tree, ["Zephyrine Quest"])
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("ZIP: LaunchControl/notes.txt:1: private word"), found[0])
        (self.tree / "launch_control" / "b.py").write_text("# zephyrine quest\n", encoding="utf-8")
        found = release.private_findings(zip_path, self.tree, ["Zephyrine Quest"])
        self.assertTrue(found[1].startswith("Working tree: launch_control/b.py:1: private word"), found)

    def test_a_clean_package_and_tree_find_nothing(self):
        zip_path = make_zip(self.tmp / "p.zip", package())
        self.assertEqual(release.private_findings(zip_path, self.tree, ["Zephyrine Quest"]), [])

    def test_the_words_file_must_be_outside_the_repository_and_not_empty(self):
        inside = self.tree / "words.txt"
        inside.write_text("Zephyrine\n", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "outside the repository"):
            release.read_private_words(inside, repo=self.tree)
        empty = self.tmp / "empty.txt"
        empty.write_text("# only a comment\n\n", encoding="utf-8")
        with self.assertRaisesRegex(release.ReleaseError, "No words"):
            release.read_private_words(empty, repo=self.tree)
        with self.assertRaisesRegex(release.ReleaseError, "No such file"):
            release.read_private_words(self.tmp / "missing.txt", repo=self.tree)
        words = self.tmp / "words.txt"
        words.write_text("Zephyrine Quest  # the game\n", encoding="utf-8")
        self.assertEqual(release.read_private_words(words, repo=self.tree), ["Zephyrine Quest"])

    def test_the_command_line_requires_the_words(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            release.main([])
        self.assertEqual(raised.exception.code, 2)


class WholeRelease(GitTestCase):
    def ready(self):
        head = self.git("rev-parse", "HEAD")
        self.git("tag", "-a", "v0.1.0", "-m", "Launch Control 0.1.0")
        make_zip(self.repo / "dist" / release.zip_name("0.1.0"), package(commit=head))
        return head

    def test_everything_passes_and_the_notes_are_the_changelog_entry(self):
        self.ready()
        problems, notes = release.check_release(self.repo, self.repo / "dist", "0.1.0", ["Zephyrine Quest"])
        self.assertEqual(problems, [])
        self.assertEqual(notes, "Launch Control 0.1.0, released 2026-12-12.\n\nThe first version.\n\n"
                         "### Projects\n- Several projects.\n")  # fmt: skip

    def test_every_failure_is_reported_together(self):
        self.ready()
        (self.repo / "CHANGELOG.md").write_text("## 0.1.0 — not yet released\n", encoding="utf-8")
        problems, notes = release.check_release(self.repo, self.repo / "dist", "0.1.0", ["generic"])
        self.assertIsNone(notes)
        self.assertEqual(len(problems), 3, problems)
        self.assertIn("no release date", problems[0])
        self.assertIn("working tree has changes", problems[1])
        self.assertIn("Private data: ZIP: LaunchControl/README.txt:1: private word", problems[2])

    def test_without_a_tag_the_zip_is_not_compared_but_still_read_for_private_words(self):
        make_zip(self.repo / "dist" / release.zip_name("0.1.0"), package())
        problems, _ = release.check_release(self.repo, self.repo / "dist", "0.1.0", ["Generic text"])
        self.assertEqual(problems[0], "There is no tag v0.1.0.")
        self.assertIn("Private data: ZIP", problems[1])
        self.assertEqual(len(problems), 2)

    def test_the_command_is_a_draft_of_the_tag_with_the_zip_and_its_checksum(self):
        self.assertEqual(
            release.release_command("0.1.0", pathlib.Path("dist/LaunchControl-0.1.0-release-notes.md")),
            'gh release create v0.1.0 --draft --verify-tag --title "Launch Control 0.1.0" --notes-file '
            "dist\\LaunchControl-0.1.0-release-notes.md dist\\LaunchControl-0.1.0-windows-x64.zip "
            "dist\\LaunchControl-0.1.0-windows-x64.zip.sha256",
        )


class Documents(unittest.TestCase):
    def test_the_release_steps_name_the_scripts_and_the_checklist(self):
        text = (ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")
        for needed in ("scripts\\release.py --private-words", "scripts\\build_windows.py --private-words",
                       "scripts\\smoke_package.py", "packaging/CHECKLIST.md", "git tag -a v", "--draft", "--ff-only"):  # fmt: skip
            self.assertIn(needed, text)

    def test_the_checklist_names_build_txt_and_has_a_virtual_machine_section(self):
        text = (ROOT / "packaging" / "CHECKLIST.md").read_text(encoding="utf-8")
        self.assertIn("`BUILD.txt`", text)
        self.assertIn("## In a virtual machine", text)


if __name__ == "__main__":
    unittest.main()
