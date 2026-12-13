"""Reading tasks: the spec §3 order, filters and derived values, worked out by the server (D-036)."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import rows
from launch_control.services.release import add_tentative

OPEN = "tasks.status NOT IN ('done','canceled')"

# Waiting on a predecessor that is neither done nor waived. A canceled predecessor still blocks (spec §5).
WAITING = (
    "EXISTS(SELECT 1 FROM task_dependencies d JOIN tasks q ON q.project_id=d.project_id AND q.id=d.predecessor_id"
    " WHERE d.project_id=tasks.project_id AND d.task_id=tasks.id AND q.status!='done'"
    " AND trim(coalesce(d.waiver_note,''))='')"
)

BLOCKED = f"({OPEN} AND (coalesce(tasks.blocker,'')!='' OR tasks.status='blocked' OR {WAITING}))"


def overdue(today: datetime.date) -> str:
    """SQL: a day is overdue after that day, a month only once it has ended. Both values are formatted from a
    date, so they are safe to place in the statement."""
    day = today.isoformat()
    return (
        f"({OPEN} AND CASE WHEN tasks.due_date IS NOT NULL THEN tasks.due_date<'{day}'"
        f" ELSE coalesce(tasks.planning_month<'{day[:7]}',0) END)"
    )


def order(sort: str, today: datetime.date) -> list[tuple[str, type]]:
    if sort == "created":
        return [("tasks.rowid", int)]
    if sort == "release":
        return [("(tasks.relative_days IS NULL)", int), ("coalesce(tasks.relative_days,0)", int), ("tasks.rowid", int)]
    # Spec §3 (D-024): pinned, overdue, priority, due date (a month counts as its last day), creation.
    return [
        ("(tasks.pinned_rank IS NULL)", int),
        ("coalesce(tasks.pinned_rank,0)", int),
        (f"(NOT {overdue(today)})", int),
        ("tasks.priority", str),
        ("coalesce(tasks.due_date,tasks.planning_month||'-99','9999')", str),
        ("tasks.rowid", int),
    ]


# What the user wrote, not ids or hidden fields (F14, D-024).
SEARCHED = ["external_id", "title", "description", "workstream", "acceptance_criteria", "completion_note", "blocker"]


def _matches(wanted: str, *fields: str | None) -> bool:
    return any(wanted in f.casefold() for f in fields if f)


def _columns(today: datetime.date) -> str:
    return f"tasks.*,{BLOCKED} AS blocked,{overdue(today)} AS overdue"


def _complete(c: sqlite3.Connection, p: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add each task's tentative dates, and its predecessors with what a client needs to show them without
    loading every task."""
    by_id = {t["id"]: t for t in items}
    add_tentative(c, p, items, "due_date")
    for t in items:
        t["dependencies"] = []
    found = rows(
        c,
        "SELECT d.task_id,d.predecessor_id,d.waiver_note,q.external_id,q.title,q.status FROM task_dependencies d"
        " JOIN tasks q ON q.project_id=d.project_id AND q.id=d.predecessor_id"
        f" WHERE d.project_id=? AND d.task_id IN ({','.join('?' for _ in items)}) ORDER BY q.rowid",
        [p, *by_id],
    )
    for d in found:
        by_id[d.pop("task_id")]["dependencies"].append(d)
    return items


def list_tasks(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None = None,
    status: str | None = None,
    is_open: bool | None = None,
    blocked: bool | None = None,
    relative: bool | None = None,
    sort: str = "next",
    today: datetime.date,
    cursor: str | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    where, args = ["tasks.project_id=?", "tasks.archived_at IS NULL"], [p]
    if status:
        where.append("tasks.status=?")
        args.append(status)
    if is_open is not None:
        where.append(OPEN if is_open else f"NOT {OPEN}")
    if blocked is not None:
        where.append(BLOCKED if blocked else f"NOT {BLOCKED}")
    if relative is not None:
        where.append(f"tasks.relative_days IS {'NOT ' if relative else ''}NULL")
    if q:
        # Python's casefold, because SQLite's own lower() only knows ASCII letters.
        c.create_function("lc_matches", -1, _matches, deterministic=True)
        where.append(f"lc_matches(?,{','.join('tasks.' + f for f in SEARCHED)})")
        args.append(q.casefold())
    out = page(
        c,
        # The order depends on today, so a cursor only continues a list read for the same day.
        name="tasks" if sort == "created" else f"tasks:{sort}:{today.isoformat()}",
        columns=_columns(today),
        source="tasks",
        where=" AND ".join(where),
        args=args,
        keys=order(sort, today),
        cursor=cursor,
        limit=limit,
    )
    _complete(c, p, out["items"])
    return out


def get_task(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> dict[str, Any]:
    found = rows(c, f"SELECT {_columns(today)} FROM tasks WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return _complete(c, p, found)[0]
