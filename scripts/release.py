"""Check a release of Launch Control before it is published (LC-19c, D-074). Standard library only.

Usage, from the repository root, at docs/RELEASE.md's step 6:
    python scripts\\release.py --private-words FILE

It publishes nothing and changes nothing in Git. It checks, and reports every check that fails:
  1. CHANGELOG.md has an entry for the version, `## X.Y.Z — YYYY-MM-DD`, with a real date.
  2. The working tree is clean, and v<version> is an annotated tag on HEAD that `main` contains.
  3. dist\\LaunchControl-<version>-windows-x64.zip matches its .sha256, holds one folder LaunchControl with
     LaunchControl.exe, and its BUILD.txt names this version and the tag's commit, built from a clean tree.
  4. scripts\\check_package.py finds nothing in the unpacked ZIP and in the working tree, with the private words.
Then it writes dist\\LaunchControl-<version>-release-notes.md from the CHANGELOG entry and prints the command for a
draft GitHub release. The private words are required: a release is never checked without them (D-070).
"""

import argparse
import datetime
import importlib.util
import pathlib
import re
import subprocess
import sys
import tempfile
import zipfile

REPO = pathlib.Path(__file__).resolve().parents[1]
DIST = REPO / "dist"
MAIN = "main"


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_windows = load("build_windows")
check_package = load("check_package")
NAME = build_windows.NAME


class ReleaseError(Exception):
    pass


def tag_name(ver):
    return f"v{ver}"


def zip_name(ver):
    return f"{NAME}-{ver}-windows-x64.zip"


def changelog_entry(text, ver):
    """(date, body) of the version's entry. The heading must carry a real date, not "not yet released"."""
    heading = re.search(rf"(?m)^## {re.escape(ver)}(?: (?:—|-) (.*))?$", text)
    if heading is None:
        raise ReleaseError(f"CHANGELOG.md has no entry for {ver}.")
    when = (heading.group(1) or "").strip()
    try:
        date = datetime.date.fromisoformat(when) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) else None
    except ValueError:
        date = None
    if date is None:
        raise ReleaseError(f"CHANGELOG.md's entry for {ver} has no release date ({when or 'none'}): give it one.")
    following = re.search(r"(?m)^## ", text[heading.end() :])
    body = text[heading.end() : heading.end() + following.start() if following else len(text)]
    return date, body.strip() + "\n"


def git(repo, *args):
    return build_windows.git(repo, *args)


def tag_problems(repo, ver):
    """What is wrong with the source of the release: [message]. The tag's commit, or None."""
    tag = tag_name(ver)
    problems = []
    commit, modified = build_windows.source_state(repo)
    if commit is None:
        return [f"{repo} is not a Git repository with a commit."], None
    if modified:
        problems.append("The working tree has changes or untracked files: commit or remove them.")
    try:
        kind = git(repo, "cat-file", "-t", f"refs/tags/{tag}")
    except subprocess.CalledProcessError:
        return problems + [f"There is no tag {tag}."], None
    if kind != "tag":
        problems.append(f"{tag} is a lightweight tag: make it an annotated one (git tag -a).")
    tagged = git(repo, "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}")
    if tagged != commit:
        problems.append(f"{tag} is on {tagged[:12]}, not on HEAD ({commit[:12]}).")
    try:
        git(repo, "merge-base", "--is-ancestor", tagged, f"refs/heads/{MAIN}")
    except subprocess.CalledProcessError:
        problems.append(f"{MAIN} does not contain {tag}: fast-forward {MAIN} to it.")
    return problems, tagged


def zip_problems(zip_path, ver, commit):
    """What is wrong with the package: [message]."""
    zip_path = pathlib.Path(zip_path)
    if not zip_path.is_file():
        return [f"There is no {zip_path.name} in {zip_path.parent}: build it (docs/RELEASE.md, step 3)."]
    problems = []
    sums = pathlib.Path(f"{zip_path}.sha256")
    digest = build_windows.sha256_file(zip_path)
    if not sums.is_file():
        problems.append(f"There is no {sums.name}.")
    elif sums.read_text(encoding="ascii", errors="replace").split() != [digest, zip_path.name]:
        problems.append(f"{sums.name} does not match the ZIP (SHA-256 {digest}).")
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        tops = {n.split("/", 1)[0] for n in names}
        if tops != {NAME}:
            problems.append(f"The ZIP must hold one folder {NAME}, not {', '.join(sorted(tops)) or 'nothing'}.")
        if f"{NAME}/{NAME}.exe" not in names:
            problems.append(f"The ZIP has no {NAME}.exe.")
        try:
            build = build_windows.read_build_text(archive.read(f"{NAME}/BUILD.txt").decode("ascii"))
        except KeyError:
            return problems + ["The ZIP has no BUILD.txt: it was built before LC-19c. Build it again."]
        except (UnicodeDecodeError, ValueError) as e:
            return problems + [f"The ZIP's BUILD.txt cannot be read: {e}."]
    if build["version"] != ver:
        problems.append(f"The ZIP is version {build['version']}, not {ver}.")
    if build["commit"] != commit:
        problems.append(f"The ZIP was built from {build['commit'] or 'no commit'}, not the tag's {commit}.")
    if not build["clean"]:
        problems.append("The ZIP was built from a modified working tree.")
    return problems


def private_findings(zip_path, repo, words):
    """check_package's findings in the unpacked ZIP and in the working tree, with the private words."""
    words = words + check_package.account_words()
    with tempfile.TemporaryDirectory(prefix="lc-release-") as tmp:
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(tmp)
        found = [f"ZIP: {f}" for f in check_package.check(check_package.files(tmp), words)]
    found += [f"Working tree: {f}" for f in check_package.check(check_package.files(root=repo), words)]
    return found


def read_private_words(path, repo=REPO):
    path = pathlib.Path(path)
    if not path.is_file():
        raise ReleaseError(f"No such file: {path}")
    if path.resolve().is_relative_to(repo.resolve()):
        raise ReleaseError("The private words file must be outside the repository.")
    words = check_package.read_words(path)
    if not words:
        raise ReleaseError(f"No words in {path}.")
    return words


def release_command(ver, notes):
    z = f"dist\\{zip_name(ver)}"
    return (
        f'gh release create {tag_name(ver)} --draft --verify-tag --title "Launch Control {ver}" '
        f"--notes-file dist\\{notes.name} {z} {z}.sha256"
    )


def check_release(repo, dist, ver, words):
    """Every check: ([problem], notes text or None)."""
    problems = []
    notes = None
    try:
        date, body = changelog_entry((repo / "CHANGELOG.md").read_text(encoding="utf-8"), ver)
        notes = f"Launch Control {ver}, released {date.isoformat()}.\n\n{body}"
    except ReleaseError as e:
        problems.append(str(e))
    found, commit = tag_problems(repo, ver)
    problems += found
    zip_path = dist / zip_name(ver)
    if commit is not None:
        problems += zip_problems(zip_path, ver, commit)
    if zip_path.is_file():
        problems += [f"Private data: {f}" for f in private_findings(zip_path, repo, words)]
    return problems, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--private-words", metavar="FILE", required=True, help="words that must not be released")
    args = parser.parse_args(argv)
    ver = build_windows.version()
    try:
        words = read_private_words(args.private_words)
    except ReleaseError as e:
        parser.error(str(e))
    problems, notes = check_release(REPO, DIST, ver, words)
    if problems:
        print(f"Launch Control {ver} is not ready to release:")
        for p in problems:
            print(f"- {p}")
        return 1
    notes_path = DIST / f"{NAME}-{ver}-release-notes.md"
    notes_path.write_text(notes, encoding="utf-8")
    zip_path = DIST / zip_name(ver)
    print(f"Launch Control {ver}: every check passed.")
    print(f"Tag {tag_name(ver)} on {git(REPO, 'rev-parse', 'HEAD')}")
    print(f"{zip_path.name}: {zip_path.stat().st_size:,} bytes, SHA-256 {build_windows.sha256_file(zip_path)}")
    print(f"Release notes: {notes_path.relative_to(REPO)}")
    print("After pushing main and the tag, a draft release (not published until you publish it on GitHub):")
    print(f"    {release_command(ver, notes_path)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
