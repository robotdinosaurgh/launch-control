"""The checks of the release gate (LC-15b, D-062), the launch-day checklist and the support reviews (LC-15c, D-063).

An entry is open until it is done or waived, with a reason. A check of the gate needs evidence to be done, and the
release gate does not pass while a required one is open. The other two lists hold up nothing: their entries have a day
counted from the release, which is worked out when read and only while they are open."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services.budget import active, owner
from launch_control.services.release import CHECK_DAY, OPEN_CHECK, add_tentative, due_date, release_day

Row = dict[str, Any]
# What was decided about an entry, and when it is due: the audit log keeps every change of these.
ASSESSED = ("required", "relative_days", "status", "evidence", "waiver_note")
# The columns allow null. A check without a status is open, and one that does not say is required.
_REQUIRED = "(kind='gate' AND coalesce(required,1)<>0)"
_BLOCKING = f"({_REQUIRED} AND {OPEN_CHECK})"
_LIST = "project_id=? AND kind=? AND archived_at IS NULL"
_GATE = "project_id=? AND kind='gate' AND archived_at IS NULL"
# What the text of a done entry is called in each list.
_RESULT = {"gate": "evidence", "launch": "note", "support": "findings"}


def _plain(row: Row) -> Row:
    return {
        **row,
        "required": row["kind"] == "gate" and row["required"] != 0,
        "status": row["status"] or "open",
    }


def list_checks(
    c: sqlite3.Connection,
    p: str,
    *,
    kind: str,
    blocking: bool | None,
    overdue: bool | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """By day, then in the order they were entered. The checks of the gate have no day."""
    owner(c, p)
    late = f"coalesce({CHECK_DAY}<'{today.isoformat()}',0)"
    where = _LIST
    for wanted, sql in ((blocking, _BLOCKING), (overdue, late)):
        if wanted is not None:
            where += f" AND {'' if wanted else 'NOT '}{sql}"
    out = page(
        c,
        name=f"release_checks:{kind}",
        columns=f"*,{_BLOCKING} AS blocking,{CHECK_DAY} AS due_date,{late} AS overdue",
        source="release_checks",
        where=where,
        args=[p, kind],
        keys=[("coalesce(relative_days,0)", int), ("rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = [_plain(x) for x in out["items"]]
    add_tentative(c, p, out["items"], "due_date")
    for x in out["items"]:
        if x["status"] != "open":
            x["tentative"] = None
    return out


def blocking(c: sqlite3.Connection, p: str) -> list[Row]:
    """The required checks that are still open."""
    return rows(c, f"SELECT id,title FROM release_checks WHERE {_GATE} AND {_BLOCKING} ORDER BY rowid", (p,))


def waived(c: sqlite3.Connection, p: str) -> list[Row]:
    """The required checks that were waived, with the reasons, for the history of the gate."""
    sql = f"SELECT id,title,waiver_note FROM release_checks WHERE {_GATE} AND {_REQUIRED} AND status='waived'"
    return rows(c, f"{sql} ORDER BY rowid", (p,))


def _check(c: sqlite3.Connection, p: str, d: Row) -> None:
    """The rules for a whole entry, as it will be stored."""
    kind, days = d["kind"], d["relative_days"]
    if kind == "gate":
        if days is not None:
            fail(
                "A check of the release gate has no day of its own. It must be settled for the gate",
                field="relative_days",
            )
    else:
        if d["required"]:
            fail("Only a check of the release gate can be required", field="required")
        if days is None:
            fail("Enter the days from the release", field="relative_days")
        if kind == "launch" and days > 0:
            fail("This is after the release. Enter it as a support review", field="relative_days")
        if kind == "support" and days < 1:
            fail("A support review is at least 1 day after the release", field="relative_days")
        if d["status"] == "open":
            due_date(release_day(c, p), days)  # refused when it falls outside the years the app knows
    if d["status"] == "done" and not d["evidence"]:
        if kind == "gate":
            fail("Say what shows that this check is done", field="evidence")
        if kind == "support":
            fail("Say what this review found", field="evidence")
    if d["status"] == "waived" and not d["waiver_note"]:
        fail("Say why this is waived", field="waiver_note")
    if d["status"] != "done" and d["evidence"]:
        fail(f"This is not done, so clear the {_RESULT[kind]}. The audit log keeps it", field="evidence")
    if d["status"] != "waived" and d["waiver_note"]:
        fail("This is not waived, so clear the reason. The audit log keeps it", field="waiver_note")


def _active(c: sqlite3.Connection, p: str, i: str, rev: int) -> Row:
    return _plain(active(c, "release_checks", i, p, rev))


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    b = {"required": b["kind"] == "gate", **b}
    _check(c, p, b)
    i: str = uid()
    insert(c, "release_checks", {"id": i, "project_id": p, **b})
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = _active(c, p, i, rev)
    d = {k: v for k, v in b.items() if v != row[k]}
    _check(c, p, {**row, **d})
    new: int = update(c, "release_checks", i, p, rev, d)
    changed = [k for k in ASSESSED if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "release_check.assessed", "release_check", i, title=row["title"], before=before, after=after)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """For an entry made by mistake. The release gate no longer checks it."""
    owner(c, p)
    row = _active(c, p, i, rev)
    new: int = update(c, "release_checks", i, p, rev, {"archived_at": utc_now()})
    audit(
        c, p, "release_check.archived", "release_check", i, title=row["title"], **{k: row[k] for k in ASSESSED}
    )  # fmt: skip
    return new
