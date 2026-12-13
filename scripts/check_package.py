"""Check that a Launch Control package carries no private data (spec §9; LC-18c). Standard library only.

Usage (from the repository root, any Python 3.11+):
    python scripts\\check_package.py --private-words FILE [FOLDER]
    python scripts\\check_package.py --without-private-words [FOLDER]

FOLDER is a built package, unpacked: every file in it is read. Without FOLDER, the files of this working tree that a
package is made from are read (SHIPPED below, untracked files included, `__pycache__` left out).

It refuses:
  - data files: databases, logs, backups, unfinished backups, .env files and keys;
  - tokens in their published forms (GitHub, private keys, AWS, Slack, Stripe, Google, OpenAI and Anthropic);
  - paths into a user's own folder (C:\\Users\\name, /home/name, /Users/name) other than the generic ones;
  - the private words: one per line in FILE, `#` starts a comment. Keep FILE outside the repository: it names what
    must never be in it, such as a game, a company or a person. Case does not matter, and a word is found only as a
    whole word. The name of the account this runs under is always one of them.

Nothing found is printed in full: only where it is, what kind it is, and its first characters.
Exit status: 0 nothing found, 1 something found, 2 wrong use.
"""

import argparse
import getpass
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

# What a package is made from, until LC-18d decides how it is built.
SHIPPED = (
    "launch_control",
    "migrations",
    "static",
    "templates",
    "start.bat",
    "requirements.txt",
    "requirements.lock",
    "README.md",
    "LICENSE",
    "NOTICE",
    "packaging/README.txt",
    "packaging/licenses",
)

DATA_FILES = re.compile(
    r"(\.(sqlite3?|db|db-wal|db-shm|sqlite-wal|sqlite-shm|sqlite-journal|log|partial|bak|pem|key|pfx|p12|kdbx)"
    r"|\.log\.\d+|(^|[\\/])\.env(\.\w+)?|(^|[\\/])id_(rsa|ed25519|ecdsa)|(^|[\\/])instance\.lock|\.launchcontrol\.zip)$",
    re.I,
)
TOKENS = {
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})",
    "private key": r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----",
    "AWS access key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "Slack token": r"\bxox[abposr]-[A-Za-z0-9-]{10,}",
    "Stripe key": r"\b[rs]k_live_[0-9A-Za-z]{16,}",
    "Google API key": r"\bAIza[0-9A-Za-z_-]{35}",
    "AI provider key": r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{32,}",
    "Discord webhook": r"discord(?:app)?\.com/api/webhooks/\d+",
}
HOME = re.compile(
    r"(?:\b[A-Za-z]:[\\/]{1,2}Users|(?<![\w.])/(?:home|Users))[\\/]{1,2}([^\\/\s\"'<>|*?:;,`)\]}]+)", re.I
)
# Folders of every computer, the user names of CI runners, Windows' built-in Administrator account (also in its
# short form) whose build paths are inside Python's own DLLs, placeholders and examples in the app's own code, and
# the example in a docstring of Python's ntpath module.
GENERIC_HOMES = {"public", "default", "default user", "all users", "runneradmin", "runner", "administrator",
                 "admini~1", "user", "username", "name", "you", "<name>", "<user>", "%username%", "$user",
                 "${user}", "barney"}  # fmt: skip


class Finding(tuple):
    __slots__ = ()

    def __new__(cls, path, line, kind, text):
        return super().__new__(cls, (path, line, kind, text))

    def __str__(self):
        path, line, kind, text = self
        where = f"{path}:{line}" if line else path
        shown = text[:4] + "…" if len(text) > 4 else text
        return f"{where}: {kind}" + (f" ({shown})" if text else "")


def files(folder=None, root=ROOT):
    """(name shown, path) of every file to read: in `folder`, or what a package is made from in the tree `root`."""
    if folder is not None:
        base = pathlib.Path(folder)
        return [(p.relative_to(base).as_posix(), p) for p in sorted(base.rglob("*")) if p.is_file()]
    out = []
    for name in SHIPPED:
        p = root / name
        found = [p] if p.is_file() else sorted(q for q in p.rglob("*") if q.is_file() and "__pycache__" not in q.parts)
        out += [(q.relative_to(root).as_posix(), q) for q in found]
    return out


def word_pattern(words):
    words = sorted({w.strip() for w in words if w.strip()}, key=len, reverse=True)
    if not words:
        return None
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(w) for w in words) + r")(?!\w)", re.I)


def read_words(path):
    lines = pathlib.Path(path).read_text(encoding="utf-8-sig").splitlines()
    return [line.split("#", 1)[0].strip() for line in lines if line.split("#", 1)[0].strip()]


def account_words():
    """The account's login name and the name of its home folder: a build must not carry either."""
    names = {pathlib.Path.home().name}
    try:
        names.add(getpass.getuser())
    except Exception:  # no login name in this environment
        pass
    return [n for n in names if len(n) >= 3 and n.lower() not in GENERIC_HOMES]


def check(listed, words):
    """Findings in the files: [(name, path)]. `words` are the private words, the account's names included."""
    private = word_pattern(words)
    tokens = [(kind, re.compile(p, re.ASCII)) for kind, p in TOKENS.items()]  # bytes over 127 are not letters
    found = []
    for name, path in listed:
        if DATA_FILES.search(name):
            found.append(Finding(name, 0, "data file", ""))
        if private and private.search(name):
            found.append(Finding(name, 0, "private word in the file name", private.search(name).group()))
        data = path.read_bytes()
        # Latin-1 maps every byte to one character, so binary files are read too; UTF-8 for non-ASCII private words.
        texts = [data.decode("latin-1")]
        utf8 = data.decode("utf-8", errors="ignore")
        if utf8 != texts[0]:
            texts.append(utf8)
        seen = set()

        def add(kind, m, text):
            line = text.count("\n", 0, m.start()) + 1
            key = (line, kind, m.group().lower())
            if key not in seen:
                seen.add(key)
                found.append(Finding(name, line, kind, m.group()))

        for i, text in enumerate(texts):
            if i == 0:
                for kind, pattern in tokens:
                    for m in pattern.finditer(text):
                        add(kind, m, text)
                for m in HOME.finditer(text):
                    if m.group(1).strip().lower() not in GENERIC_HOMES:
                        add("path into a user's folder", m, text)
            if private:
                for m in private.finditer(text):
                    add("private word", m, text)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", nargs="?", help="a built package, unpacked; without it, this working tree")
    words = parser.add_mutually_exclusive_group(required=True)
    words.add_argument("--private-words", metavar="FILE", help="words that must not be in the package")
    words.add_argument("--without-private-words", action="store_true", help="only the generic checks")
    args = parser.parse_args(argv)

    if args.folder is not None and not pathlib.Path(args.folder).is_dir():
        parser.error(f"not a folder: {args.folder}")
    listed = files(args.folder)
    if not listed:
        parser.error("no files to check")
    if args.private_words:
        path = pathlib.Path(args.private_words)
        if not path.is_file():
            parser.error(f"no such file: {args.private_words}")
        if path.resolve().is_relative_to(ROOT):
            parser.error("the private words file must be outside the repository")
        words = read_words(path)
        if not words:
            parser.error(f"no words in {args.private_words}")
    else:
        words = []
        print("No private words given: only the generic checks and the account's name were used.")

    found = check(listed, words + account_words())
    for f in found:
        print(f)
    print(f"{len(listed)} files read, {len(found)} found.")
    return 1 if found else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
