"""Resources: guides and notes in Markdown, their versions, files, tags and linked tasks (LC-11a, D-049).

The text is kept exactly as it was written or imported. Once it changes, resource_versions holds every text the
resource had, the current one included, and nothing in the app edits or removes a version."""

import json
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import attachments, links
from launch_control.services.budget import active, owner
from launch_control.services.projects import stored

Row = dict[str, Any]
MAX_FILES = 20  # per resource
FILE = attachments.Holder("resources", "resource", "file", "files", text=True)
SEARCHED = ("title", "filename", "source_url", "body_markdown")
EXCERPT = 200  # characters
# A list leaves the text out: 100 long guides would be a very large answer.
_LISTED = (
    "id,project_id,external_id,source_namespace,created_at,updated_at,revision,title,source_url,source_date,"
    "filename,tags_json"
)


def _tags(text: str | None) -> list[str]:
    return [t for t in stored(text, list) if isinstance(t, str)]


def _excerpt(body: str | None, wanted: str) -> str | None:
    """The first line with the searched words, cut around them when it is long."""
    for line in (body or "").splitlines():
        at = line.casefold().find(wanted)
        if at >= 0:
            start = max(0, at - EXCERPT // 4) if len(line) > EXCERPT else 0
            end = start + EXCERPT
            return ("…" if start else "") + line[start:end].strip() + ("…" if end < len(line) else "")
    return None


def complete(c: sqlite3.Connection, p: str, found: list[Row]) -> list[Row]:
    """Add to each resource its tags, files and linked tasks."""
    ids = [r["id"] for r in found]
    files = attachments.listed(c, FILE, p, ids)
    tasks = links.tasks(c, p, "resource", ids)
    return [{**r, "tags": _tags(r["tags_json"]), "files": files[r["id"]], "tasks": tasks[r["id"]]} for r in found]


def list_resources(
    c: sqlite3.Connection, p: str, *, q: str | None, tag: str | None, cursor: str | None, limit: int
) -> Row:
    """Resources as created or imported, without their text. With q, the line of the text that matches."""
    owner(c, p)
    columns, where, args = f"{_LISTED},NULL AS excerpt", ["project_id=?", "archived_at IS NULL"], [p]
    if tag:
        one = tag.casefold()
        c.create_function("lc_tagged", 1, lambda text: any(t.casefold() == one for t in _tags(text)))
        where.append("lc_tagged(tags_json)")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function(
            "lc_found",
            -1,
            lambda tags, *fields: any(wanted in f.casefold() for f in (*_tags(tags), *fields) if f),
        )
        c.create_function("lc_excerpt", 1, lambda body: _excerpt(body, wanted))
        where.append(f"lc_found(tags_json,{','.join(SEARCHED)})")
        columns = f"{_LISTED},lc_excerpt(body_markdown) AS excerpt"
    out = page(
        c,
        name="resources",
        columns=columns,
        source="resources",
        where=" AND ".join(where),
        args=args,
        keys=[("rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = complete(c, p, out["items"])
    return out


def tags(c: sqlite3.Connection, p: str) -> Row:
    """Every tag in use and how many resources have it. Capitals do not make another tag."""
    owner(c, p)
    found: dict[str, Row] = {}
    for r in rows(c, "SELECT tags_json FROM resources WHERE project_id=? AND archived_at IS NULL ORDER BY rowid", (p,)):
        for t in _tags(r["tags_json"]):
            found.setdefault(t.casefold(), {"tag": t, "count": 0})["count"] += 1
    return {"items": [found[k] for k in sorted(found)]}


def _row(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, "SELECT * FROM resources WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return found[0]


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    return complete(c, p, [_row(c, p, i)])[0]


def _columns(b: Row) -> Row:
    d = {k: v for k, v in b.items() if k not in ("task_ids", "tags")}
    if "tags" in b:
        d["tags_json"] = json.dumps(b["tags"], ensure_ascii=False) if b["tags"] else None
    return d


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    i: str = uid()
    insert(c, "resources", {"id": i, "project_id": p, **_columns(b)})
    links.set_tasks(c, p, "resource", i, b["task_ids"])
    return i


def _keep(c: sqlite3.Connection, p: str, row: Row, text: str | None) -> None:
    """Keep the new text as a version. The first change also keeps the text before it, so an imported guide
    needs no version until then and its original is never lost."""
    now = utc_now()
    there = rows(c, "SELECT 1 FROM resource_versions WHERE project_id=? AND resource_id=? LIMIT 1", (p, row["id"]))
    texts = [(now, text or "")]
    if not there and row["body_markdown"]:
        texts.insert(0, (row["created_at"], row["body_markdown"]))
    for at, body in texts:
        version = dict(id=uid(), project_id=p, resource_id=row["id"], body_markdown=body, created_at=at, updated_at=at)
        insert(c, "resource_versions", version)


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "resources", i, p, rev)
    linked = "task_ids" in b and links.set_tasks(c, p, "resource", i, b["task_ids"])
    d = {k: v for k, v in _columns(b).items() if v != row[k]}
    if "body_markdown" in d and (d["body_markdown"] or "") != (row["body_markdown"] or ""):
        _keep(c, p, row, d["body_markdown"])
    new: int = update(c, "resources", i, p, rev, d, touch=linked)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Archived, not deleted: its versions and files stay too."""
    owner(c, p)
    row = active(c, "resources", i, p, rev)
    new: int = update(c, "resources", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "resource.archived", "resource", i, title=row["title"])
    return new


def _version(r: Row) -> Row:
    return {**r, "saved_at": r["saved_at"].replace(" ", "T") + "Z"}


def versions(c: sqlite3.Connection, p: str, i: str, cursor: str | None, limit: int) -> Row:
    """When each text was saved, newest first: the first one is the current text. Empty until a text changes."""
    _row(c, p, i)
    out = page(
        c,
        name="resource_versions",
        columns="id,created_at AS saved_at,length(body_markdown) AS characters",
        source="resource_versions",
        where="project_id=? AND resource_id=?",
        args=[p, i],
        keys=[("(-rowid)", int)],
        cursor=cursor,
        limit=limit,
    )
    return {**out, "items": [_version(r) for r in out["items"]]}


def version(c: sqlite3.Connection, p: str, i: str, v: str) -> Row:
    _row(c, p, i)
    found = rows(
        c,
        "SELECT id,created_at AS saved_at,length(body_markdown) AS characters,body_markdown FROM resource_versions"
        " WHERE project_id=? AND resource_id=? AND id=?",
        (p, i, v),
    )
    if not found:
        fail("Record not found", 404)
    return _version(found[0])


def add_file(c: sqlite3.Connection, p: str, i: str, filename: str, data: bytes) -> str:
    return attachments.add(c, FILE, p, i, filename, data, MAX_FILES)


def remove_file(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    return attachments.remove(c, FILE, p, i, rev)[0]
