"""Files attached to a record: receipts on expenses (LC-09b, D-044), license evidence on assets (LC-10a, D-046) and
files on resources (LC-11a, D-049).

The kind of a file is decided from its content, never from its name or what the client says, and only documents
and pictures are accepted. An attached file is only ever sent as a download."""

import base64
import binascii
import re
import sqlite3
import unicodedata
import urllib.parse
from dataclasses import dataclass
from typing import Any

from launch_control.errors import fail
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import files
from launch_control.services.budget import active, owner

Row = dict[str, Any]
EXTENSIONS = {
    "application/pdf": (".pdf",),
    "image/png": (".png",),
    "image/jpeg": (".jpg", ".jpeg"),
    "image/webp": (".webp",),
    "image/heic": (".heic", ".heif"),
    "text/plain": (".txt", ".md"),
}


@dataclass(frozen=True)
class Holder:
    """What files are attached to. Every value is a name from code, never from a request."""

    table: str
    entity: str  # in entity_links and the audit log
    relation: str
    files: str  # what the files are called in a message
    text: bool = False  # plain text is accepted too


def _join(h: Holder) -> str:
    return (
        "FROM entity_links l JOIN attachments a ON a.project_id=l.project_id AND a.id=l.to_id"
        f" WHERE l.project_id=? AND l.from_type='{h.entity}' AND l.to_type='attachment'"
        f" AND l.relation='{h.relation}' AND l.archived_at IS NULL AND a.archived_at IS NULL"
    )


def kind(data: bytes) -> str | None:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"hevc", b"mif1"):
        return "image/heic"
    return None


def is_text(data: bytes) -> bool:
    """UTF-8 text with something in it. Markup counts as text: it is named .txt and never shown."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False
    return bool(text.strip()) and all(ch in "\t\n\r\f" or unicodedata.category(ch) != "Cc" for ch in text)


def safe_name(name: str, mime: str, fallback: str) -> str:
    """The user's file name without folders or characters Windows refuses, ending as its content requires."""
    name = re.split(r"[\\/]", name)[-1]
    name = "".join("_" if ch in '<>:"|?*' or not ch.isprintable() else ch for ch in name).strip(" .")
    stem, dot, ending = name.rpartition(".")
    if dot and f".{ending.lower()}" in EXTENSIONS[mime]:
        name, suffix = stem.strip(" ."), "." + ending
    else:
        suffix = EXTENSIONS[mime][0]
    return (name[:150].strip(" .") or fallback) + suffix


def disposition(name: str) -> str:
    """A download header that works for any name: an ASCII one, and the real one encoded."""
    ascii_name = re.sub(r"[^A-Za-z0-9 ._-]", "_", name)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{urllib.parse.quote(name, safe='')}"


def decode(content: str) -> bytes:
    try:
        data = base64.b64decode(content, validate=True)
    except (binascii.Error, ValueError):
        fail("The file could not be read", field="content")
    if not data:
        fail("The file is empty", field="content")
    if len(data) > files.MAX_FILE:
        fail(f"The file is too large (at most {files.MAX_FILE // 1_000_000} MB)", field="content")
    return data


def add(c: sqlite3.Connection, h: Holder, p: str, record: str, filename: str, data: bytes, limit: int) -> str:
    """Attach a file. It is stored before the rows that refer to it, so a row never points to nothing; if the
    rows then fail, an unused file stays behind, which does no harm."""
    owner(c, p)
    found = rows(c, f"SELECT 1 FROM {h.table} WHERE project_id=? AND id=? AND archived_at IS NULL", (p, record))
    if not found:
        fail("Record not found", 404)
    mime = kind(data) or ("text/plain" if h.text and is_text(data) else None)
    if mime is None:
        kinds = "PDF, PNG, JPEG, WebP, HEIC and plain text (UTF-8)" if h.text else "PDF, PNG, JPEG, WebP and HEIC"
        fail(f"Only {kinds} files can be attached", field="content")
    there = rows(c, f"SELECT a.sha256 {_join(h)} AND l.from_id=?", (p, record))
    if len(there) >= limit:
        fail(f"At most {limit} {h.files} can be attached to one {h.entity}", field="content")
    sha = files.store(data)
    if any(r["sha256"] == sha for r in there):
        fail(f"This file is already attached to this {h.entity}", field="content")
    i: str = uid()
    name = safe_name(filename, mime, h.relation)
    insert(c, "attachments", dict(id=i, project_id=p, sha256=sha, filename=name, mime=mime, size_bytes=len(data)))
    link = dict(from_type=h.entity, from_id=record, to_type="attachment", to_id=i, relation=h.relation)
    insert(c, "entity_links", {"id": uid(), "project_id": p, **link})
    audit(c, p, f"{h.relation}.added", "attachment", i, **{f"{h.entity}_id": record}, sha256=sha)
    return i


def remove(c: sqlite3.Connection, h: Holder, p: str, i: str, rev: int) -> tuple[int, str]:
    """Take a file off its record; return the file's new revision and the id of the record. The file itself
    stays, for backups and the audit history."""
    owner(c, p)
    active(c, "attachments", i, p, rev)
    link = rows(c, f"SELECT l.id,l.from_id,l.revision {_join(h)} AND a.id=?", (p, i))
    if not link:
        fail("Record not found", 404)
    now = {"archived_at": utc_now()}
    update(c, "entity_links", link[0]["id"], p, link[0]["revision"], now)
    new = update(c, "attachments", i, p, rev, now)
    audit(c, p, f"{h.relation}.removed", "attachment", i, **{f"{h.entity}_id": link[0]["from_id"]})
    return new, link[0]["from_id"]


def listed(c: sqlite3.Connection, h: Holder, p: str, ids: list[str]) -> dict[str, list[Row]]:
    """The files of each record, oldest first."""
    by_id: dict[str, list[Row]] = {i: [] for i in ids}
    columns = "l.from_id,a.id,a.filename,a.mime,a.size_bytes,a.revision,a.sha256"
    marks = ",".join("?" for _ in by_id)
    for r in rows(c, f"SELECT {columns} {_join(h)} AND l.from_id IN ({marks}) ORDER BY a.rowid", [p, *by_id]):
        by_id[r.pop("from_id")].append(r)
    return by_id


def read(c: sqlite3.Connection, h: Holder, p: str, i: str) -> tuple[Row, bytes]:
    owner(c, p)
    found = rows(c, f"SELECT a.* {_join(h)} AND a.id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    data = files.read_blob(found[0]["sha256"])
    if data is None:
        fail("The stored file is missing or damaged. Attach it again, or restore a backup that has it.", 409)
    return found[0], data
