"""Time worked: sessions entered by hand, and one timer (LC-16a, D-064).

A session is stored in one of three forms. With a start and an end, both in UTC. With only a day and the time worked,
when the hours are not known: a day is never turned into made-up hours. Or with only a start, which is the running
timer. So the timer is a row in the database: a page reload, a closed browser or a restart cannot stop it."""

import datetime
import sqlite3
import zoneinfo
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services.budget import active, owner
from launch_control.services.events import UTC, to_local, to_utc, zones

Row = dict[str, Any]
TIMES = ("start_local", "end_local", "timezone", "start_fold", "end_fold")
# The fields that say when and how long. They are written together, so one left out is blank.
WHEN = frozenset(("day", "duration_minutes", *TIMES))
MAX_MINUTES = 24 * 60
_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
_KEPT = ("task_id", "started_at", "ended_at", "duration_minutes")  # what the audit log keeps; never the notes
_TIMED = "length(started_at)>10"  # otherwise it is only a day
_SESSIONS = (
    "SELECT s.*,s.rowid AS n,t.external_id AS task_external_id,t.title AS task_title,t.status AS task_status"
    " FROM time_sessions s LEFT JOIN tasks t ON t.project_id=s.project_id AND t.id=s.task_id"
    " WHERE s.project_id=? AND s.archived_at IS NULL"
)


def now() -> str:
    """The minute it is now. Sessions are counted in whole minutes, so the timer works in them too."""
    return datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:00Z")


def _minutes(start: str, end: str) -> int:
    a, b = (datetime.datetime.strptime(x, _FORMAT) for x in (start, end))
    return int((b - a).total_seconds()) // 60


def _zone(name: str | None) -> zoneinfo.ZoneInfo:
    if name is None or name not in zones():
        fail("Choose a time zone, for example Europe/Berlin", field="timezone")
    return zoneinfo.ZoneInfo(name)


# Overlaps -------------------------------------------------------------------


def _overlaps(c: sqlite3.Connection, p: str) -> dict[str, list[Row]]:
    """Every session that shares time with another, with those others. The timer counts until now. A session with only
    a day cannot be compared."""
    timed = rows(
        c,
        "SELECT id,started_at,ended_at FROM time_sessions"
        f" WHERE project_id=? AND archived_at IS NULL AND {_TIMED} ORDER BY started_at,rowid",
        (p,),
    )
    out: dict[str, list[Row]] = {}
    still: list[tuple[str, Row]] = []
    for x in timed:
        end = x["ended_at"] or now()
        if end <= x["started_at"]:
            continue  # a timer that started in this minute
        still = [(until, y) for until, y in still if until > x["started_at"]]
        for _, y in still:
            out.setdefault(x["id"], []).append(y)
            out.setdefault(y["id"], []).append(x)
        still.append((end, x))
    return out


def _warn(c: sqlite3.Connection, p: str, i: str | None, d: Row, zone: zoneinfo.ZoneInfo) -> None:
    """Refuse a session that shares time with another, until the user says that it is meant."""
    end = d["ended_at"] or now()
    shared = rows(
        c,
        f"SELECT started_at,ended_at FROM time_sessions WHERE project_id=? AND archived_at IS NULL AND {_TIMED}"
        " AND id IS NOT ? AND started_at<? AND coalesce(ended_at,?)>? ORDER BY started_at,rowid",
        (p, i, end, now(), d["started_at"]),
    )
    if not shared or end <= d["started_at"]:
        return
    named = []
    for x in shared[:3]:
        start = to_local(x["started_at"], zone)[0].replace("T", " ")
        until = to_local(x["ended_at"], zone)[0].replace("T", " ") if x["ended_at"] else "now (the running timer)"
        named.append(f"{start} to {until}")
    more = f", and {len(shared) - 3} more" if len(shared) > 3 else ""
    fail(f"This shares time with another session: {', '.join(named)}{more}", field="allow_overlap")


# Reading --------------------------------------------------------------------


def _view(row: Row, shared: dict[str, list[Row]]) -> Row:
    task = {"id": row["task_id"], **{k: row[f"task_{k}"] for k in ("external_id", "title", "status")}}
    return {**row, "task": task if row["task_id"] else None, "overlaps": shared.get(row["id"], [])}


def between(first: str, last: str, since: str, until: str) -> tuple[str, list[Any]]:
    """The sessions that started on one of these days. `since` and `until` are when the first day starts and the last
    one ends, in UTC. A session past midnight belongs to the day it started on, with all its time."""
    sql = f"(CASE WHEN {_TIMED} THEN started_at>=? AND started_at<? ELSE started_at>=? AND started_at<=? END)"
    return sql, [since, until, first, last]


def period(start: datetime.date | None, end: datetime.date | None, timezone: str | None) -> tuple[str, list[Any]]:
    """The days from start to end, both included, in the user's time zone. Without them: all sessions."""
    if start is None and end is None:
        return "1", []
    if start is None or end is None:
        fail("Give the first and the last day, or neither", field="start" if start is None else "end")
    if end < start:
        fail("The last day is before the first", field="end")
    if start.year < 1900 or end.year >= 2200:
        fail("The years must be from 1900 to 2199", field="start")
    zone = _zone(timezone)
    days = (start, end + datetime.timedelta(days=1))
    since, until = (datetime.datetime.combine(d, datetime.time(), zone).astimezone(UTC).strftime(_FORMAT) for d in days)
    return between(start.isoformat(), end.isoformat(), since, until)


def list_sessions(
    c: sqlite3.Connection, p: str, when: tuple[str, list[Any]], *, q: str | None, cursor: str | None, limit: int
) -> Row:
    """Recorded sessions, the latest first. The running timer is not one yet."""
    owner(c, p)
    where, args = ["duration_minutes IS NOT NULL", when[0]], [p, *when[1]]
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append("lc_found(notes,task_title,task_external_id)")
    out = page(
        c,
        name="time_sessions",
        columns="*",
        source=f"({_SESSIONS})",
        where=" AND ".join(where),
        args=args,
        keys=[("(-CAST(strftime('%s',started_at) AS INTEGER))", int), ("(-n)", int)],
        cursor=cursor,
        limit=limit,
    )
    shared = _overlaps(c, p)
    out["items"] = [_view(r, shared) for r in out["items"]]
    return out


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"{_SESSIONS} AND s.id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    return _view(found[0], _overlaps(c, p))


def _running(c: sqlite3.Connection, p: str) -> list[Row]:
    return rows(c, f"{_SESSIONS} AND s.duration_minutes IS NULL", (p,))


def timer(c: sqlite3.Connection, p: str) -> Row:
    owner(c, p)
    found = _running(c, p)
    return {"running": _view(found[0], _overlaps(c, p)) if found else None}


def summary(c: sqlite3.Connection, p: str, when: tuple[str, list[Any]]) -> Row:
    owner(c, p)
    found = rows(
        c,
        "SELECT id,task_id,duration_minutes AS minutes FROM time_sessions"
        f" WHERE project_id=? AND archived_at IS NULL AND duration_minutes IS NOT NULL AND {when[0]}",
        [p, *when[1]],
    )
    shared = _overlaps(c, p)
    return {
        "minutes": sum(x["minutes"] for x in found),
        "sessions": len(found),
        "minutes_without_task": sum(x["minutes"] for x in found if x["task_id"] is None),
        "overlapping": sum(x["id"] in shared for x in found),
    }


def by_task(c: sqlite3.Connection, p: str, when: tuple[str, list[Any]], *, cursor: str | None, limit: int) -> Row:
    """Each task worked on in the period, the most time first, with its time in total beside its estimate."""
    owner(c, p)
    source = (
        "SELECT t.id,t.external_id,t.title,t.status,t.estimate_minutes,t.rowid AS n,"
        f"sum(CASE WHEN {when[0]} THEN s.duration_minutes ELSE 0 END) AS minutes,"
        "sum(s.duration_minutes) AS total_minutes"
        " FROM time_sessions s JOIN tasks t ON t.project_id=s.project_id AND t.id=s.task_id"
        " WHERE s.project_id=? AND s.archived_at IS NULL AND s.duration_minutes IS NOT NULL GROUP BY t.id"
    )
    return page(
        c,
        name="time_by_task",
        columns="*",
        source=f"({source})",
        where="minutes>0",
        args=[*when[1], p],
        keys=[("(-minutes)", int), ("n", int)],
        cursor=cursor,
        limit=limit,
    )


def recorded(c: sqlite3.Connection, p: str, when: tuple[str, list[Any]]) -> int:
    """The minutes of these sessions."""
    sql = f"SELECT coalesce(sum(duration_minutes),0) FROM time_sessions WHERE project_id=? AND archived_at IS NULL AND {when[0]}"
    found: int = c.execute(sql, [p, *when[1]]).fetchone()[0]
    return found


# Writing --------------------------------------------------------------------


def _when(b: Row, today: datetime.date, running: bool) -> Row:
    """The columns for a complete set of the WHEN fields."""
    worked = b.get("duration_minutes")
    if not b.get("start_local"):
        if any(b.get(k) is not None for k in TIMES):
            fail("Enter when the session started", field="start_local")
        if not b.get("day"):
            fail("Enter the day of the session", field="day")
        if b["day"] > today.isoformat():
            fail("This day has not come yet", field="day")
        if worked is None:
            fail("Enter the time worked, or when the session started and ended", field="duration_minutes")
        return {"started_at": b["day"], "ended_at": None, "duration_minutes": worked}
    if b.get("day"):
        fail("A session has a start time or only a day, not both", field="day")
    zone = _zone(b.get("timezone"))
    start = to_utc(b["start_local"], zone, b.get("start_fold"), "start")
    if start > now():
        fail("This time has not come yet", field="start_local")
    if not b.get("end_local"):
        if not running or worked is not None:
            fail("Enter when the session ended", field="end_local")
        return {"started_at": start, "ended_at": None, "duration_minutes": None}
    end = to_utc(b["end_local"], zone, b.get("end_fold"), "end")
    if end <= start:
        fail(
            "The session must end after it starts. If it went past midnight, enter the day it ended", field="end_local"
        )
    if end > now():
        fail("This time has not come yet", field="end_local")
    span = _minutes(start, end)
    if span > MAX_MINUTES:
        fail("A session can have at most 24 hours. Enter a longer one as several", field="end_local")
    if worked is not None and worked > span:
        fail("The time worked is longer than the time from start to end", field="duration_minutes")
    return {"started_at": start, "ended_at": end, "duration_minutes": span if worked is None else worked}


def _task(c: sqlite3.Connection, p: str, i: str | None) -> None:
    if i and not rows(c, "SELECT 1 FROM tasks WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i)):
        fail("This task does not exist in this project", code="invalid_reference", field="task_id")


def add(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    _task(c, p, b["task_id"])
    d = _when(b, today, running=False)
    if d["ended_at"] and not b["allow_overlap"]:
        _warn(c, p, None, d, _zone(b["timezone"]))
    i: str = uid()
    insert(c, "time_sessions", {"id": i, "project_id": p, "task_id": b["task_id"], "notes": b["notes"], **d})
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    """Also the way to stop a forgotten timer at the time the work really ended."""
    owner(c, p)
    row = active(c, "time_sessions", i, p, rev)
    d: Row = {k: b[k] for k in ("task_id", "notes") if k in b}
    if "task_id" in d and d["task_id"] != row["task_id"]:
        _task(c, p, d["task_id"])  # a task that was archived since keeps its sessions
    if WHEN & b.keys():
        d.update(_when(b, today, running=row["duration_minutes"] is None))
    d = {k: v for k, v in d.items() if v != row[k]}
    after = {**row, **d}
    if ("started_at" in d or "ended_at" in d) and b.get("start_local") and not b.get("allow_overlap"):
        _warn(c, p, i, after, _zone(b["timezone"]))
    new: int = update(c, "time_sessions", i, p, rev, d)
    changed = [k for k in _KEPT if k in d]
    if changed:
        before, then = ({k: r[k] for k in changed} for r in (row, after))
        audit(c, p, "time_session.changed", "time_session", i, before=before, after=then)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Also the way to discard the running timer."""
    owner(c, p)
    row = active(c, "time_sessions", i, p, rev)
    new: int = update(c, "time_sessions", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "time_session.archived", "time_session", i, **{k: row[k] for k in _KEPT})
    return new


def start(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    _task(c, p, b["task_id"])
    if _running(c, p):
        fail("The timer of this project is already running. Stop it first", 409)
    i: str = uid()
    insert(c, "time_sessions", {"id": i, "project_id": p, "started_at": now(), **b})
    return i


def stop(c: sqlite3.Connection, p: str, i: str, rev: int) -> Row:
    """The work ended now. Nothing is recorded that nobody can have meant: the timer then keeps running."""
    owner(c, p)
    row = active(c, "time_sessions", i, p, rev)
    if row["duration_minutes"] is not None:
        fail("This timer was already stopped", 409)
    end = now()
    if end < row["started_at"]:
        fail("The timer started later than the clock shows now. Edit the session and enter when you stopped", 409)
    span = _minutes(row["started_at"], end)
    if not span:
        fail("The timer has run for less than a minute. Let it run on, or discard it", 409)
    if span > MAX_MINUTES:
        fail("The timer has run for more than 24 hours. Edit the session and enter when you stopped", 409)
    new: int = update(c, "time_sessions", i, p, rev, {"ended_at": end, "duration_minutes": span})
    return {"ok": True, "revision": new, "minutes": span, "overlaps": len(_overlaps(c, p).get(i, []))}
