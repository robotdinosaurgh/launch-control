"""Issues: defects of the game (LC-13a, D-055).

An issue is resolved only when its fix was verified or it turned out to be no defect. One that will not be fixed is still
in the game, so it stays unresolved. A duplicate is counted through its original; both are worked out when read."""

import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import attachments, links
from launch_control.services.budget import active, owner

Row = dict[str, Any]
MAX_FILES = 20  # per issue
FILE = attachments.Holder("issues", "issue", "evidence", "evidence files", text=True)
# From the worst on. An unrated one is none of these.
SEVERITIES = ("critical", "major", "minor", "trivial")
# Each of these ends the work on an issue, so each has to say why.
CLOSED = ("verified", "will_not_fix", "not_a_defect")
# The judgement on an issue: the audit log keeps every change of these.
ASSESSED = ("severity", "status", "verification", "duplicate_id")
SEARCHED = ("title", "reproduction", "expected", "actual", "build", "platform", "verification")
_UNRESOLVED = "(duplicate_id IS NULL AND status NOT IN ('verified','not_a_defect'))"
_RANK = "CASE severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 WHEN 'trivial' THEN 3 ELSE 4 END"
_COLUMNS = f"*,{_UNRESOLVED} AS unresolved"
_NEAR = "id,title,severity,status"


def complete(c: sqlite3.Connection, p: str, issues: list[Row]) -> list[Row]:
    """Add the evidence files, the linked tasks, the original of a duplicate and the duplicates of an original."""
    ids = [x["id"] for x in issues]
    marks = ",".join("?" for _ in ids)
    evidence = attachments.listed(c, FILE, p, ids)
    tasks = links.tasks(c, p, "issue", ids)
    originals = [x["duplicate_id"] for x in issues if x["duplicate_id"]]
    sql = f"SELECT {_NEAR} FROM issues WHERE project_id=? AND id IN ({','.join('?' for _ in originals)})"
    by_id = {r["id"]: r for r in rows(c, sql, [p, *originals])}
    copies: dict[str, list[Row]] = {i: [] for i in ids}
    for r in rows(
        c,
        f"SELECT {_NEAR},duplicate_id FROM issues WHERE project_id=? AND archived_at IS NULL"
        f" AND duplicate_id IN ({marks}) ORDER BY rowid",
        [p, *ids],
    ):
        copies[r.pop("duplicate_id")].append(r)
    return [
        {
            **x,
            "unresolved": bool(x["unresolved"]),
            "duplicate_of": by_id.get(x["duplicate_id"]),
            "duplicates": copies[x["id"]],
            "evidence": evidence[x["id"]],
            "tasks": tasks[x["id"]],
        }
        for x in issues
    ]


def list_issues(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    severity: str | None,
    status: str | None,
    unresolved: bool | None,
    duplicate: bool | None,
    cursor: str | None,
    limit: int,
) -> Row:
    """Unresolved issues first, the most severe on top and unrated ones last; then resolved ones and duplicates."""
    owner(c, p)
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if severity:
        where.append("severity=?")
        args.append(severity)
    if status:
        where.append("status=? AND duplicate_id IS NULL")  # a duplicate's own status means nothing
        args.append(status)
    if unresolved is not None:
        where.append(_UNRESOLVED if unresolved else f"NOT {_UNRESOLVED}")
    if duplicate is not None:
        where.append(f"duplicate_id IS {'NOT ' if duplicate else ''}NULL")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="issues",
        columns=_COLUMNS,
        source="issues",
        where=" AND ".join(where),
        args=args,
        keys=[(f"(NOT {_UNRESOLVED})", int), (_RANK, int), ("rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = complete(c, p, out["items"])
    return out


def critical(c: sqlite3.Connection, p: str) -> list[Row]:
    """Every unresolved critical issue, as the release gate checks them (D-055)."""
    return rows(
        c,
        "SELECT id,title,status,revision FROM issues"
        f" WHERE project_id=? AND archived_at IS NULL AND severity='critical' AND {_UNRESOLVED} ORDER BY rowid",
        (p,),
    )


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT {_COLUMNS} FROM issues WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return complete(c, p, found)[0]


def _copies(c: sqlite3.Connection, p: str, i: str) -> int:
    sql = "SELECT count(*) FROM issues WHERE project_id=? AND duplicate_id=? AND archived_at IS NULL"
    n: int = c.execute(sql, (p, i)).fetchone()[0]
    return n


def _rank(severity: str) -> int:
    return SEVERITIES.index(severity) if severity in SEVERITIES else len(SEVERITIES)


def _check(c: sqlite3.Connection, p: str, i: str, d: Row, changed: Row) -> None:
    """The rules for a whole issue, as it will be stored."""
    if d["status"] in CLOSED and not d["verification"]:
        fail("Say how the fix was checked, or why the issue is closed without one", field="verification")
    if d["status"] not in CLOSED and d["verification"]:
        fail("This issue is not closed, so clear the verification. The audit log keeps it", field="verification")
    if not d["duplicate_id"] or not changed.keys() & {"duplicate_id", "severity"}:
        return
    if d["duplicate_id"] == i:
        fail("An issue cannot be a duplicate of itself", field="duplicate_id")
    sql = "SELECT duplicate_id,severity FROM issues WHERE project_id=? AND id=? AND archived_at IS NULL"
    original = rows(c, sql, (p, d["duplicate_id"]))
    if not original:
        fail("The original does not exist in this project", code="invalid_reference", field="duplicate_id")
    if original[0]["duplicate_id"]:
        fail("That issue is a duplicate too. Choose its original", field="duplicate_id")
    if _copies(c, p, i):
        fail("Other issues are duplicates of this one. Link them to the other original first", field="duplicate_id")
    if _rank(d["severity"]) < _rank(original[0]["severity"]):
        fail(
            f"The original is {original[0]['severity']} and this issue is {d['severity']}. Only the original is "
            "counted, so raise its severity first",
            field="duplicate_id" if "duplicate_id" in changed else "severity",
        )


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    i: str = uid()
    d = {k: v for k, v in b.items() if k != "task_ids"}
    _check(c, p, i, d, d)
    insert(c, "issues", {"id": i, "project_id": p, **d})
    links.set_tasks(c, p, "issue", i, b["task_ids"])
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "issues", i, p, rev)
    d = {k: v for k, v in b.items() if k != "task_ids" and v != row[k]}
    _check(c, p, i, {**row, **d}, d)
    linked = "task_ids" in b and links.set_tasks(c, p, "issue", i, b["task_ids"])
    new: int = update(c, "issues", i, p, rev, d, touch=linked)
    changed = [k for k in ASSESSED if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "issue.assessed", "issue", i, before=before, after=after)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """For an entry made by mistake. An original is kept while it stands for other issues, so none is lost."""
    owner(c, p)
    row = active(c, "issues", i, p, rev)
    if _copies(c, p, i):
        fail("Other issues are duplicates of this one, so it is kept. Link them to another issue first", 409)
    new: int = update(c, "issues", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "issue.archived", "issue", i, title=row["title"], **{k: row[k] for k in ASSESSED})
    return new


def add_file(c: sqlite3.Connection, p: str, i: str, filename: str, data: bytes) -> str:
    return attachments.add(c, FILE, p, i, filename, data, MAX_FILES)


def remove_file(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    return attachments.remove(c, FILE, p, i, rev)[0]
