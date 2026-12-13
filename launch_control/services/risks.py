"""The risk register (LC-10c, D-048). The score is likelihood times impact: worked out when read, never stored."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import links
from launch_control.services.budget import active, owner

Row = dict[str, Any]
# The judgement on a risk: the audit log keeps every change of these.
ASSESSED = ("likelihood", "impact", "rationale", "status")
SEARCHED = ("title", "rationale", "mitigation", "trigger", "owner")
_UNRESOLVED = "status<>'resolved'"
_SCORE = "likelihood*impact"  # NULL while either is not known


def _columns(today: datetime.date) -> tuple[str, str]:
    """The columns of a risk, and whether its review day has passed. A resolved risk needs no more reviews."""
    late = f"({_UNRESOLVED} AND coalesce(review_date<'{today.isoformat()}',0))"
    return f"*,{_SCORE} AS score,{late} AS review_overdue", late


def complete(c: sqlite3.Connection, p: str, risks: list[Row]) -> list[Row]:
    tasks = links.tasks(c, p, "risk", [r["id"] for r in risks])
    return [{**r, "tasks": tasks[r["id"]]} for r in risks]


def list_risks(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    status: str | None,
    unresolved: bool | None,
    review_overdue: bool | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """Unresolved risks first, then by score: the highest first, and those without a score last."""
    owner(c, p)
    columns, late = _columns(today)
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if status:
        where.append("status=?")
        args.append(status)
    if unresolved is not None:
        where.append(_UNRESOLVED if unresolved else f"NOT {_UNRESOLVED}")
    if review_overdue is not None:
        where.append(late if review_overdue else f"NOT {late}")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="risks",
        columns=columns,
        source="risks",
        where=" AND ".join(where),
        args=args,
        keys=[("(status='resolved')", int), (f"(-coalesce({_SCORE},0))", int), ("rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = complete(c, p, out["items"])
    return out


def get(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    sql = f"SELECT {_columns(today)[0]} FROM risks WHERE project_id=? AND id=? AND archived_at IS NULL"
    found = rows(c, sql, (p, i))
    if not found:
        fail("Record not found", 404)
    return complete(c, p, found)[0]


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    i: str = uid()
    insert(c, "risks", {"id": i, "project_id": p, **{k: v for k, v in b.items() if k != "task_ids"}})
    links.set_tasks(c, p, "risk", i, b["task_ids"])
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "risks", i, p, rev)
    linked = "task_ids" in b and links.set_tasks(c, p, "risk", i, b["task_ids"])
    d = {k: v for k, v in b.items() if k != "task_ids" and v != row[k]}
    new: int = update(c, "risks", i, p, rev, d, touch=linked)
    changed = [k for k in ASSESSED if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "risk.assessed", "risk", i, before=before, after=after)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """For an entry made by mistake. A risk that is over is resolved, and stays in the list (spec §4)."""
    owner(c, p)
    row = active(c, "risks", i, p, rev)
    new: int = update(c, "risks", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "risk.archived", "risk", i, title=row["title"], **{k: row[k] for k in ASSESSED})
    return new
