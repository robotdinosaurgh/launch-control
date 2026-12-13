"""Weekly reviews and the figures they keep (LC-11c, D-051).

A draft shows figures worked out when it is read. Finishing stores them once in snapshot_json, and nothing in the app
writes that column again: later changes of tasks, expenses or the review's own texts never reach them."""

import datetime
import json
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import risks, task_list, time_sessions
from launch_control.services.assets import without_rights
from launch_control.services.budget import active, owner, summary
from launch_control.services.money import to_text
from launch_control.services.projects import stored

Row = dict[str, Any]
TEXTS = ("accomplishments", "blockers", "lessons", "rest_plan")
# The audit log keeps every change of these once the review is finished.
WRITTEN = (*TEXTS, "minutes_worked", "priorities")
_LISTED = (
    "id,project_id,external_id,source_namespace,created_at,updated_at,revision,archived_at,week_start,accomplishments,"
    "blockers,lessons,rest_plan,minutes_worked,priorities_json,json_extract(snapshot_json,'$.finished_at') AS finished_at"
)


def _priorities(text: str | None) -> list[str]:
    return [x for x in stored(text, list) if isinstance(x, str)]


def _view(row: Row) -> Row:
    start = datetime.date.fromisoformat(row["week_start"])
    return {
        **row,
        "week_end": (start + datetime.timedelta(days=6)).isoformat(),
        "priorities": _priorities(row["priorities_json"]),
    }


def _utc(day: datetime.date) -> str:
    """When a day starts on this computer, in the form of created_at. The server runs on the user's own computer."""
    start = datetime.datetime.combine(day, datetime.time()).astimezone(datetime.timezone.utc)
    return start.strftime("%Y-%m-%d %H:%M:%S")


def figures(c: sqlite3.Connection, p: str, week_start: str, today: datetime.date) -> Row:
    """What happened in the week, and how the project stands now."""
    monday = datetime.date.fromisoformat(week_start)
    after = monday + datetime.timedelta(days=7)
    days = (week_start, after.isoformat())
    times = (_utc(monday), _utc(after))
    completed = rows(
        c,
        # A task that was reopened and done again counts in the week it was last completed.
        "SELECT t.id,t.external_id,t.title FROM tasks t JOIN (SELECT entity_id,max(created_at) AS at FROM audit_events"
        " WHERE project_id=? AND action='task.completed' GROUP BY entity_id) e ON e.entity_id=t.id"
        " WHERE t.project_id=? AND t.archived_at IS NULL AND t.status='done' AND e.at>=? AND e.at<?"
        " ORDER BY e.at,t.rowid",
        (p, p, *times),
    )
    gates = rows(
        c,
        "SELECT m.id,m.external_id,m.title,json_extract(e.detail_json,'$.status') AS decision FROM audit_events e"
        " JOIN milestones m ON m.project_id=e.project_id AND m.id=e.entity_id WHERE e.project_id=?"
        " AND e.action='milestone.reviewed' AND e.created_at>=? AND e.created_at<? ORDER BY e.rowid",
        (p, *times),
    )
    decided = rows(
        c,
        "SELECT id,question,decision FROM decisions WHERE project_id=? AND archived_at IS NULL AND decision IS NOT NULL"
        " AND decision_date>=? AND decision_date<? ORDER BY decision_date,rowid",
        (p, *days),
    )
    spent, entries = c.execute(
        "SELECT coalesce(sum(amount_minor),0),count(*) FROM expenses WHERE project_id=? AND archived_at IS NULL"
        " AND excluded=0 AND date>=? AND date<?",
        (p, *days),
    ).fetchone()
    last = rows(
        c,
        "SELECT priorities_json FROM weekly_reviews WHERE project_id=? AND archived_at IS NULL AND week_start=?",
        (p, (monday - datetime.timedelta(days=7)).isoformat()),
    )
    budget = summary(c, p)
    since, until = (t.replace(" ", "T") + "Z" for t in times)
    worked = time_sessions.between(week_start, (after - datetime.timedelta(days=1)).isoformat(), since, until)

    def tasks(**only: Any) -> int:
        n: int = task_list.list_tasks(c, p, today=today, limit=1, **only)["total"]
        return n

    late = f"SELECT count(*) FROM tasks WHERE project_id=? AND archived_at IS NULL AND {task_list.overdue(today)}"
    unresolved = risks.list_risks(
        c, p, q=None, status=None, unresolved=True, review_overdue=None, today=today, cursor=None, limit=1
    )
    return {
        "completed": completed,
        "gate_reviews": gates,
        "decisions": decided,
        "planned": _priorities(last[0]["priorities_json"]) if last else [],
        "currency": budget["currency"],
        "spent_in_week": {"minor": spent, "text": to_text(spent, budget["currency"])},
        "entries_in_week": entries,
        "spent": budget["spent"],
        "remaining": budget["remaining"],
        "tasks": tasks(),
        "tasks_done": tasks(status="done"),
        "tasks_open": tasks(is_open=True),
        "tasks_blocked": tasks(blocked=True),
        "tasks_overdue": c.execute(late, (p,)).fetchone()[0],
        "unresolved_risks": unresolved["total"],
        "highest_risk": unresolved["items"][0]["score"] if unresolved["items"] else None,  # the list starts with it
        "unresolved_assets": len(without_rights(c, p)),
        "minutes_recorded": time_sessions.recorded(c, p, worked),
    }


def list_reviews(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    finished: bool | None,
    archived: bool,
    cursor: str | None,
    limit: int,
) -> Row:
    """The latest week first, without the figures."""
    owner(c, p)
    where, args = ["project_id=?", f"archived_at IS {'NOT ' if archived else ''}NULL"], [p]
    if finished is not None:
        where.append(f"snapshot_json IS {'NOT ' if finished else ''}NULL")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function(
            "lc_found", -1, lambda last, *texts: any(wanted in t.casefold() for t in (*_priorities(last), *texts) if t)
        )
        where.append(f"lc_found(priorities_json,{','.join(TEXTS)})")
    out = page(
        c,
        name="weekly_reviews",
        columns=_LISTED,
        source="weekly_reviews",
        where=" AND ".join(where),
        args=args,
        keys=[("(-CAST(replace(week_start,'-','') AS INTEGER))", int)],  # a week has one review, so it is unique
        cursor=cursor,
        limit=limit,
    )
    out["items"] = [_view(r) for r in out["items"]]
    return out


def get(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    sql = f"SELECT {_LISTED},snapshot_json FROM weekly_reviews WHERE project_id=? AND id=? AND archived_at IS NULL"
    found = rows(c, sql, (p, i))
    if not found:
        fail("Record not found", 404)
    row = found[0]
    if row["snapshot_json"]:
        return {**_view(row), "figures": json.loads(row["snapshot_json"])["figures"]}
    return {**_view(row), "figures": figures(c, p, row["week_start"], today)}


def _columns(b: Row) -> Row:
    d = {k: v for k, v in b.items() if k != "priorities"}
    if "priorities" in b:
        d["priorities_json"] = json.dumps(b["priorities"], ensure_ascii=False) if b["priorities"] else None
    return d


def add(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    if b["week_start"] > today.isoformat():
        fail("This week has not started yet", field="week_start")
    there = rows(c, "SELECT archived_at FROM weekly_reviews WHERE project_id=? AND week_start=?", (p, b["week_start"]))
    if there:
        fail(
            "The review of this week was archived. Choose Archived in the list to bring it back"
            if there[0]["archived_at"]
            else "This week already has a review. Open that one instead",
            409,
            field="week_start",
        )
    i: str = uid()
    insert(c, "weekly_reviews", {"id": i, "project_id": p, **_columns(b)})
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    """The texts, time and priorities. The figures of a finished review stay as they are."""
    owner(c, p)
    row = active(c, "weekly_reviews", i, p, rev)
    old = {**row, "priorities": _priorities(row["priorities_json"])}
    changed = [k for k in WRITTEN if k in b and b[k] != old[k]]
    new: int = update(c, "weekly_reviews", i, p, rev, _columns({k: b[k] for k in changed}))
    if row["snapshot_json"] and changed:
        before, after = ({k: r[k] for k in changed} for r in (old, b))
        audit(c, p, "weekly_review.changed", "weekly_review", i, before=before, after=after)
    return new


def finish(c: sqlite3.Connection, p: str, i: str, rev: int, today: datetime.date) -> int:
    """Store the figures as they are now. This happens once and cannot be undone."""
    owner(c, p)
    row = active(c, "weekly_reviews", i, p, rev)
    if row["snapshot_json"]:
        fail("This review is already finished, and its figures stay as they are", 409)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    snapshot = {"finished_at": now, "figures": figures(c, p, row["week_start"], today)}
    new: int = update(c, "weekly_reviews", i, p, rev, {"snapshot_json": json.dumps(snapshot, ensure_ascii=False)})
    audit(c, p, "weekly_review.finished", "weekly_review", i, week_start=row["week_start"])
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    owner(c, p)
    row = active(c, "weekly_reviews", i, p, rev)
    new: int = update(c, "weekly_reviews", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "weekly_review.archived", "weekly_review", i, week_start=row["week_start"])
    return new


def unarchive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Bring a review back as it was. A week has one review, archived or not, so its place is still free."""
    owner(c, p)
    found = rows(c, "SELECT week_start,archived_at FROM weekly_reviews WHERE project_id=? AND id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    if not found[0]["archived_at"]:
        fail("This review is not archived", 409)
    new: int = update(c, "weekly_reviews", i, p, rev, {"archived_at": None})
    audit(c, p, "weekly_review.unarchived", "weekly_review", i, week_start=found[0]["week_start"])
    return new
