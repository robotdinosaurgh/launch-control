"""Stored files and the backups that contain them (LC-09b, D-044).

A file is kept under its SHA-256 in DATA/blobs, so its name never comes from the user and equal files are kept
once. Nothing here deletes a stored file: a row may be archived, and an older backup may be restored.

A backup of a workspace with files is a ZIP: workspace.sqlite, blobs/<sha256> and manifest.json, which lists the
size and hash of every entry. Extracted, it is a working data folder. Its entry names are checked against that exact shape and never used as paths."""

import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import sqlite3
import zipfile
import zlib
from contextlib import closing
from typing import Any

from launch_control import state
from launch_control.errors import fail
from launch_control.logs import log
from launch_control.repository import uid

MAX_FILE = 8_000_000  # a request body holds 12 MB, and base64 adds a third
SHA = re.compile(r"[0-9a-f]{64}")
DATABASE, MANIFEST, BLOBS = "workspace.sqlite", "manifest.json", "blobs/"
FORMAT, VERSION = "launch-control-backup", 1
CHUNK = 1 << 20
DAMAGED = "The backup is damaged: "


def blob_path(sha: str) -> pathlib.Path:
    if not SHA.fullmatch(sha):
        raise ValueError("not a SHA-256")
    return state.DATA / "blobs" / sha


def read_blob(sha: str) -> bytes | None:
    """The stored file, or None when it is missing or is no longer what was stored."""
    try:
        data = blob_path(sha).read_bytes()
    except (OSError, ValueError):
        return None
    return data if hashlib.sha256(data).hexdigest() == sha else None


def store(data: bytes) -> str:
    """Keep a file and return its hash. The file appears complete or not at all; a damaged copy is replaced."""
    sha = hashlib.sha256(data).hexdigest()
    if read_blob(sha) is not None:
        return sha
    path = blob_path(sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(f"{sha}.{uid()[:8]}.partial")
    try:
        with open(partial, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(partial, path)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    return sha


def clear_partial() -> None:
    """Remove what a crash left half written. Called at startup, when nothing else writes."""
    for f in (state.DATA / "blobs").glob("*.partial"):
        f.unlink(missing_ok=True)


def wanted(database: pathlib.Path) -> list[str]:
    """The hash of every file a database refers to, also from archived rows."""
    with closing(sqlite3.connect(database)) as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE name='attachments'").fetchone():
            return []
        return [r[0] for r in c.execute("SELECT DISTINCT sha256 FROM attachments ORDER BY sha256")]


def digest(path: pathlib.Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pack(database: pathlib.Path, target: pathlib.Path, shas: list[str]) -> None:
    """Write a backup ZIP from a finished database copy. A file that is missing or damaged is named in the
    manifest instead of stopping the backup: the rest of the data must still be saved."""
    entries = [{"path": DATABASE, "sha256": digest(database), "size": database.stat().st_size}]
    missing = []
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:
        # The lowest level: a database of 250 MB takes half the time, for a file that is a tenth larger (D-068).
        z.write(database, DATABASE, zipfile.ZIP_DEFLATED, compresslevel=1)
        for sha in shas:
            data = read_blob(sha)
            if data is None:
                missing.append(sha)
                continue
            z.writestr(BLOBS + sha, data)
            entries.append({"path": BLOBS + sha, "sha256": sha, "size": len(data)})
        created = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        manifest = {"format": FORMAT, "version": VERSION, "created_at": created, "files": entries, "missing": missing}
        z.writestr(MANIFEST, json.dumps(manifest, indent=1))
    with zipfile.ZipFile(target) as z:
        if z.testzip() is not None:
            raise OSError("backup verification failed (zip)")


def _entry(z: zipfile.ZipFile, name: str, size: int, out: Any = None) -> str:
    """Read one entry of exactly `size` bytes, optionally into a file, and return its hash. Reading stops at the
    size in the manifest, so an entry cannot expand without limit."""
    h, left = hashlib.sha256(), size
    with z.open(name) as f:
        while data := f.read(CHUNK):
            left -= len(data)
            if left < 0:
                fail(DAMAGED + "a file in it is larger than its list says")
            h.update(data)
            if out:
                out.write(data)
    if left:
        fail(DAMAGED + "a file in it is smaller than its list says")
    return h.hexdigest()


def read_manifest(z: zipfile.ZipFile) -> tuple[dict[str, int], list[str]]:
    """({entry: size}, missing hashes). Everything the ZIP holds must be listed, and nothing else."""
    names = [i.filename for i in z.infolist()]
    if MANIFEST not in names or z.getinfo(MANIFEST).file_size > 50_000_000:
        fail("The file is not a Launch Control backup")
    if any(i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) for i in z.infolist()):
        fail(DAMAGED + "it is not compressed as Launch Control does it")
    try:
        m = json.loads(z.read(MANIFEST))
        if m["format"] != FORMAT:
            fail("The file is not a Launch Control backup")
        if m["version"] != VERSION:
            fail("The backup is from a newer Launch Control")
        sizes = {}
        for e in m["files"]:
            path, sha, size = e["path"], e["sha256"], e["size"]
            named = path == DATABASE or (path.startswith(BLOBS) and path[len(BLOBS) :] == sha)
            if not (named and SHA.fullmatch(sha) and type(size) is int and size >= 0) or path in sizes:
                fail(DAMAGED + "its list of files is not valid")
            if path != DATABASE and size > MAX_FILE:
                fail(DAMAGED + "a file in it is too large")
            sizes[path] = size
        missing = [s for s in m["missing"] if SHA.fullmatch(s)]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        fail(DAMAGED + "its list of files cannot be read")
    if sorted(names) != sorted([*sizes, MANIFEST]) or DATABASE not in sizes:
        fail(DAMAGED + "it does not hold the files on its list")
    return sizes, missing


def unpack(source: pathlib.Path, database: pathlib.Path) -> set[str]:
    """Check every entry of a backup ZIP and write its database to `database`. Returns the hashes it holds."""
    try:
        with zipfile.ZipFile(source) as z:
            sizes, _ = read_manifest(z)
            if shutil.disk_usage(database.parent).free < sum(sizes.values()):
                fail("There is not enough free disk space to check this backup")
            listed = {e["path"]: e["sha256"] for e in json.loads(z.read(MANIFEST))["files"]}
            with open(database, "wb") as out:
                found = {DATABASE: _entry(z, DATABASE, sizes[DATABASE], out)}
            found.update((p, _entry(z, p, size)) for p, size in sizes.items() if p != DATABASE)
            if found != listed:
                fail(DAMAGED + "a file in it has changed")
            return {p[len(BLOBS) :] for p in sizes if p != DATABASE}
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, ValueError, OSError, zlib.error) as e:
        if isinstance(e, OSError) and not isinstance(e, EOFError) and e.errno:
            raise  # a disk problem here, not a problem of the backup
        fail("The file is not a readable backup")


def unpack_blobs(source: pathlib.Path) -> None:
    """Add the files of a checked backup ZIP to the store. Files already there stay."""
    with zipfile.ZipFile(source) as z:
        for path in read_manifest(z)[0]:
            if path != DATABASE:
                data = z.read(path)
                if store(data) != path[len(BLOBS) :]:
                    raise OSError("a file in the staged backup has changed")


def finish_backup(partial: pathlib.Path, target: pathlib.Path) -> str:
    """Give a verified database copy its final name: a .zip when it refers to  Returns that name."""
    shas = wanted(partial)
    if not shas:
        os.replace(partial, target)
        return target.name
    target = target.with_suffix(".zip")
    packed = target.with_name(target.name + ".partial")
    try:
        pack(partial, packed, shas)
        os.replace(packed, target)
    except BaseException:
        packed.unlink(missing_ok=True)
        raise
    partial.unlink(missing_ok=True)
    missing = contents(target)["missing_files"]
    if missing:
        log.warning("backup %s: %d attached files are missing or damaged and are not in it", target.name, missing)
    return target.name


def contents(backup: pathlib.Path) -> dict[str, int]:
    """How many files a backup holds, and how many were missing when it was made."""
    if backup.suffix != ".zip":
        return {"files": 0, "missing_files": 0}
    with zipfile.ZipFile(backup) as z:
        sizes, missing = read_manifest(z)
    return {"files": len(sizes) - 1, "missing_files": len(missing)}
