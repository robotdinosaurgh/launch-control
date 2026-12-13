"""Dates counted from the release (LC-08c, D-041; milestones LC-08d, D-042; planned and actual day LC-15b, D-062;
launch-day checklist and support reviews LC-15c, D-063).

The release day is the actual one once the user has recorded it, and the planned one until then.

A task or milestone with `relative_days` is due that many days after (or before) the release day. While only the preferred
release month is known, it has no date of its own, only a tentative span: a month is not a day (spec §5). The dates
of open tasks and of milestones not yet passed follow the release day, and that day changes only through a preview and a
confirmation. An entry of the launch-day checklist or a support review stores no date: its day is worked out when read,
while it is open. It moves with the release too, so a preview lists it like the others."""

import calendar
import datetime
import hashlib
import json
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.repository import STALE, audit, current, rows, update

CLOSED = ("done", "canceled")
SHOWN = 100
_DAY = "coalesce(actual_release_date,planned_release_date)"
# The two days: the field of the request, its column, and how the audit log calls a change of it.
DAYS = {
    "release_date": ("planned_release_date", "project.release_day_changed"),
    "actual_release_date": ("actual_release_date", "project.release_recorded"),
}


def due_date(release: str | None, days: int) -> str | None:
    """The day counted from a known release day, otherwise None."""
    if release is None:
        return None
    due = datetime.date.fromisoformat(release) + datetime.timedelta(days=days)
    if not 1900 <= due.year < 2200:
        fail("Counted from the release, this falls outside the years 1900 to 2199", field="relative_days")
    return due.isoformat()


def target_columns(day: str | None) -> dict[str, str | None]:
    """A milestone's target day and month are one target (D-039)."""
    return {"target_month": day[:7] if day else None, "target_date": day}


def span(release: str | None, month: str | None, days: int) -> dict[str, str] | None:
    """Earliest and latest day: the same day when the release day is known, a month's width when only the
    preferred month is, and None when neither is."""
    if release is not None:
        day = due_date(release, days)
        return {"earliest": str(day), "latest": str(day)}
    if not month:
        return None
    try:
        first = datetime.date.fromisoformat(month + "-01")
        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        found = [(d + datetime.timedelta(days=days)).isoformat() for d in (first, last)]
    except (ValueError, OverflowError):  # a month such as 0000-01 or 9999-12
        return None
    return {"earliest": found[0], "latest": found[1]}


def release_day(c: sqlite3.Connection, p: str) -> str | None:
    return c.execute(f"SELECT {_DAY} FROM projects WHERE id=?", (p,)).fetchone()[0]


def add_tentative(c: sqlite3.Connection, p: str, items: list[dict[str, Any]], date: str) -> None:
    """Set `tentative` on each task or milestone: its span while `date`, its own date column, has to wait."""
    release, month = c.execute(f"SELECT {_DAY},preferred_release_month FROM projects WHERE id=?", (p,)).fetchone()
    for x in items:
        waits = x["relative_days"] is not None and x[date] is None and release is None
        x["tentative"] = span(None, month, x["relative_days"]) if waits else None


def resolve_due(c: sqlite3.Connection, p: str, d: dict[str, Any], old: dict[str, Any] | None = None) -> None:
    """Make the request fields d agree with the release, for a new task or an edit of old.

    A date that contradicts relative_days is refused, never replaced, and a done or canceled task keeps the date
    it had until it is reopened."""
    stored = old or {"relative_days": None, "due_date": None, "status": None}
    days = d.get("relative_days", stored["relative_days"])
    if days is None:
        return
    changed = days != stored["relative_days"]
    reopened = stored["status"] in CLOSED and d.get("status", stored["status"]) not in CLOSED
    if changed or reopened:
        wanted = due_date(release_day(c, p), days)
    else:
        wanted = stored["due_date"]
    # A date the user once chose is not dropped unless the request says so.
    given = d["due_date"] if "due_date" in d else (stored["due_date"] if stored["relative_days"] is None else wanted)
    if given != wanted and not (given is None and changed):
        fail(
            "This task is counted from the release, so its due date cannot be set by hand. Clear the due date, or "
            "clear the days from release",
            field="due_date",
        )
    d.pop("due_date", None)
    if wanted != stored["due_date"]:
        d["due_date"] = wanted


# The day of a release check, which has no column of its own. Only an open one has a day: the others are records.
OPEN_CHECK = "coalesce(release_checks.status,'open')='open'"
CHECK_DAY = (
    f"(SELECT date({_DAY},release_checks.relative_days||' days') FROM projects"
    f" WHERE projects.id=release_checks.project_id AND {OPEN_CHECK})"
)
# What follows the release day: table, date (a column, or worked out), and the rows that still move. A closed task and
# a passed milestone are records.
MOVING = {
    "task": ("tasks", "due_date", "status NOT IN ('done','canceled')"),
    "milestone": ("milestones", "target_date", "status<>'passed'"),
    "launch": ("release_checks", CHECK_DAY, f"kind='launch' AND {OPEN_CHECK}"),
    "support": ("release_checks", CHECK_DAY, f"kind='support' AND {OPEN_CHECK}"),
}


def impact(c: sqlite3.Connection, row: dict[str, Any], release: str | None, month: str | None) -> list[dict[str, Any]]:
    """Everything in MOVING whose date changes when project `row` gets this release day and preferred month."""
    out = []
    for kind, (table, date, moving) in MOVING.items():
        found = rows(
            c,
            f"SELECT id,external_id,title,revision,relative_days,{date} AS stored FROM {table} WHERE project_id=?"
            f" AND relative_days IS NOT NULL AND archived_at IS NULL AND {moving} ORDER BY rowid",
            (row["id"],),
        )
        for x in found:
            stored = x.pop("stored")
            before = (
                {"earliest": stored, "latest": stored}
                if stored
                else span(None, row["preferred_release_month"], x["relative_days"])
            )
            after = span(release, month, x["relative_days"])
            if before != after:
                out.append({"type": kind, **x, "before": before, "after": after})
    return sorted(out, key=lambda x: x["relative_days"])


def digest(row: dict[str, Any], days: dict[str, str | None], changes: list[dict[str, Any]]) -> str:
    """Identifies exactly what a preview showed: the project, the new days and every changed date."""
    return hashlib.sha256(json.dumps([row["id"], row["revision"], days, changes]).encode()).hexdigest()


def _days(row: dict[str, Any], b: dict[str, Any]) -> dict[str, str | None]:
    """The planned and the actual day of project `row` with the request fields b, as columns."""
    days = {column: b.get(field, row[column]) for field, (column, _) in DAYS.items()}
    actual = days["actual_release_date"]
    if actual != row["actual_release_date"] and actual and actual > datetime.date.today().isoformat():
        fail("This day has not come yet. Enter it as the planned day", field="actual_release_date")
    if actual and days["planned_release_date"] != row["planned_release_date"]:
        fail(
            "The game is released, so the planned day stays as it was. Take back the release first",
            field="release_date",
        )
    return days


def _release(days: dict[str, str | None]) -> str | None:
    return days["actual_release_date"] or days["planned_release_date"]


def preview(c: sqlite3.Connection, row: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    days = _days(row, b)
    changes = impact(c, row, _release(days), b.get("preferred_release_month", row["preferred_release_month"]))
    return {
        "revision": row["revision"],
        "digest": digest(row, days, changes),
        "total": len(changes),
        "items": changes[:SHOWN],
    }


def rebaseline(c: sqlite3.Connection, p: str, rev: int, b: dict[str, Any], seen: str) -> dict[str, Any]:
    """Set or clear the planned or the actual day and move what is counted from the release, exactly as previewed."""
    if len(b) != 1:
        fail("Send the planned day or the actual one, one at a time", field="release_date")
    row = current(c, "projects", p, None, rev)
    days = _days(row, b)
    release = _release(days)
    changes = impact(c, row, release, row["preferred_release_month"])
    if digest(row, days, changes) != seen:
        fail(STALE, 409)
    column, action = DAYS[next(iter(b))]
    if days[column] == row[column]:
        return {"ok": True, "revision": rev, "moved": 0}
    moved: dict[str, list[dict[str, Any]]] = {kind: [] for kind in MOVING}
    for x in changes:
        table, date, _ = MOVING[x["type"]]
        new = due_date(release, x["relative_days"])
        old = c.execute(f"SELECT {date} FROM {table} WHERE id=?", (x["id"],)).fetchone()[0]
        if new != old:
            if table != "release_checks":
                d = {"due_date": new} if x["type"] == "task" else target_columns(new)
                update(c, table, x["id"], p, x["revision"], d)
            moved[x["type"]].append({f"{table[:-1]}_id": x["id"], "before": old, "after": new})
    revision = update(c, "projects", p, None, rev, {column: days[column]})
    audit(
        c, p, action, "project", p,
        before=row[column], after=days[column],
        tasks=moved["task"], milestones=moved["milestone"], release_checks=moved["launch"] + moved["support"],
    )  # fmt: skip
    return {"ok": True, "revision": revision, "moved": sum(len(m) for m in moved.values())}
