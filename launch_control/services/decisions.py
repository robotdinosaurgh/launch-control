"""Decisions and what replaced them (LC-11b, D-050).

A decision is superseded while another one that is not archived names it in supersedes_id. That is worked out when
read, never stored, and is set only when the newer decision is made, so a chain never forks or loops."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import STALE, audit, insert, rows, uid, update, utc_now
from launch_control.services import links
from launch_control.services.budget import active, owner

Row = dict[str, Any]
TEXTS = ("question", "alternatives", "rationale", "decision", "evidence")
# What was decided and why: once there is a decision, the audit log keeps every change of these.
RECORDED = (*TEXTS, "decision_date")
LINKS = ("task_ids", "milestone_ids")
# Not EXISTS, which would read every decision again for each decision (D-068).
_SUPERSEDED = (
    "((decisions.project_id,decisions.id) IN (SELECT n.project_id,n.supersedes_id FROM decisions n"
    " WHERE n.supersedes_id IS NOT NULL AND n.archived_at IS NULL))"
)
_STATUS = f"CASE WHEN {_SUPERSEDED} THEN 'superseded' WHEN decision IS NULL THEN 'open' ELSE 'decided' END"


def _columns(today: datetime.date) -> tuple[str, str]:
    """The columns of a decision, and whether its revisit day has passed. A superseded one is not revisited."""
    late = f"(NOT {_SUPERSEDED} AND coalesce(revisit_date<'{today.isoformat()}',0))"
    return f"*,{_STATUS} AS status,{late} AS revisit_overdue", late


def complete(c: sqlite3.Connection, p: str, found: list[Row]) -> list[Row]:
    """Add the linked tasks and milestones, and the decisions before and after each one."""
    ids = [d["id"] for d in found]
    tasks, milestones = (get(c, p, "decision", ids) for get in (links.tasks, links.milestones))
    sql = (
        "SELECT supersedes_id,id FROM decisions WHERE project_id=? AND archived_at IS NULL"
        f" AND supersedes_id IN ({','.join('?' for _ in ids)})"
    )
    newer = {r["supersedes_id"]: r["id"] for r in rows(c, sql, [p, *ids])}
    found = [{**d, "superseded_by_id": newer.get(d["id"])} for d in found]
    near = [d[k] for d in found for k in ("supersedes_id", "superseded_by_id") if d[k]]
    marks = ",".join("?" for _ in near)
    sql = f"SELECT id,question,decision,decision_date FROM decisions WHERE project_id=? AND id IN ({marks})"
    by_id = {r["id"]: r for r in rows(c, sql, [p, *near])}
    return [
        {
            **d,
            "supersedes": by_id.get(d["supersedes_id"]),
            "superseded_by": by_id.get(d["superseded_by_id"]),
            "tasks": tasks[d["id"]],
            "milestones": milestones[d["id"]],
        }
        for d in found
    ]


def list_decisions(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    status: str | None,
    revisit_overdue: bool | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """Open questions, then decisions, then superseded ones; in each group the latest decision date first."""
    owner(c, p)
    columns, late = _columns(today)
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if status:
        where.append(f"{_STATUS}=?")
        args.append(status)
    if revisit_overdue is not None:
        where.append(late if revisit_overdue else f"NOT {late}")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(TEXTS)})")
    out = page(
        c,
        name="decisions",
        columns=columns,
        source="decisions",
        where=" AND ".join(where),
        args=args,
        keys=[
            (f"CASE {_STATUS} WHEN 'open' THEN 0 WHEN 'decided' THEN 1 ELSE 2 END", int),
            ("(-CAST(replace(coalesce(decision_date,'0'),'-','') AS INTEGER))", int),  # without a date: last
            ("(-rowid)", int),
        ],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = complete(c, p, out["items"])
    return out


def get(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    sql = f"SELECT {_columns(today)[0]} FROM decisions WHERE project_id=? AND id=? AND archived_at IS NULL"
    found = rows(c, sql, (p, i))
    if not found:
        fail("Record not found", 404)
    return complete(c, p, found)[0]


def _check(d: Row) -> None:
    """The rules for a whole record, as it will be stored."""
    if d["supersedes_id"] and not d["decision"]:
        fail("A decision that replaces an earlier one needs the new decision", field="decision")
    if d["decision_date"] and not d["decision"]:
        fail("A decision date needs a decision. Enter the decision, or clear the date", field="decision_date")


def _superseded(c: sqlite3.Connection, p: str, i: str) -> bool:
    return bool(rows(c, f"SELECT 1 FROM decisions WHERE project_id=? AND id=? AND {_SUPERSEDED}", (p, i)))


def _replace(c: sqlite3.Connection, p: str, i: str, rev: int | None) -> None:
    """Check that decision i can be superseded, as the user saw it, and raise its revision."""
    found = rows(c, "SELECT * FROM decisions WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("The earlier decision does not exist in this project", code="invalid_reference", field="supersedes_id")
    if _superseded(c, p, i):
        fail("This decision was already superseded. Reload, and supersede the latest one", 409)
    if rev is None:
        fail("Say which revision of the earlier decision is replaced", field="supersedes_revision")
    if found[0]["revision"] != rev:
        fail(STALE, 409)
    if not found[0]["decision"]:
        fail("This question has no decision yet, so there is nothing to supersede. Edit it", field="supersedes_id")
    update(c, "decisions", i, p, rev, {}, touch=True)


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    d = {k: v for k, v in b.items() if k not in (*LINKS, "supersedes_revision")}
    _check(d)
    if d["supersedes_id"]:
        _replace(c, p, d["supersedes_id"], b["supersedes_revision"])
    elif b["supersedes_revision"] is not None:
        fail("A revision without an earlier decision means nothing", field="supersedes_revision")
    i: str = uid()
    insert(c, "decisions", {"id": i, "project_id": p, **d})
    links.set_tasks(c, p, "decision", i, b["task_ids"])
    links.set_milestones(c, p, "decision", i, b["milestone_ids"])
    if d["supersedes_id"]:
        audit(c, p, "decision.superseded", "decision", d["supersedes_id"], superseded_by=i)
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "decisions", i, p, rev)
    if _superseded(c, p, i):
        fail("This decision was superseded, so it stays as it was. Edit the decision that replaced it", 409)
    tasks = "task_ids" in b and links.set_tasks(c, p, "decision", i, b["task_ids"])
    milestones = "milestone_ids" in b and links.set_milestones(c, p, "decision", i, b["milestone_ids"])
    d = {k: v for k, v in b.items() if k not in LINKS and v != row[k]}
    _check({**row, **d})
    new: int = update(c, "decisions", i, p, rev, d, touch=tasks or milestones)
    changed = [k for k in RECORDED if k in d]
    if changed and row["decision"]:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "decision.changed", "decision", i, before=before, after=after)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> Row:
    """For an entry made by mistake. The decision it superseded, if any, is the current one again."""
    owner(c, p)
    row = active(c, "decisions", i, p, rev)
    if _superseded(c, p, i):
        fail("This decision was superseded, so it is kept. Only the latest decision can be archived", 409)
    new: int = update(c, "decisions", i, p, rev, {"archived_at": utc_now()})
    earlier = row["supersedes_id"]
    if earlier:
        c.execute(
            "UPDATE decisions SET revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE project_id=? AND id=?",
            (p, earlier),
        )
    audit(c, p, "decision.archived", "decision", i, supersedes_id=earlier, **{k: row[k] for k in RECORDED})
    return {"ok": True, "revision": new, "current_again": earlier}
