"""Time routes: sessions, the timer and the totals (LC-16a)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.api.tasks import Today
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import (
    CreatedOut,
    Page,
    SavedOut,
    TaskTimeOut,
    TimerOut,
    TimerStoppedOut,
    TimeSessionOut,
    TimeSummaryOut,
)
from launch_control.schemas import ArchiveIn, TimerIn, TimeSessionIn, TimeSessionPatch
from launch_control.services import time_sessions


router = APIRouter()
# The first and the last day of a period, and the user's time zone, which says when those days start and end.
PeriodDay = Annotated[datetime.date | None, Query()]
Zone = Annotated[str | None, Query(max_length=64)]


@router.get("/api/v1/projects/{p}/time-sessions", response_model=Page[TimeSessionOut])
def list_time_sessions(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    start: PeriodDay = None,
    end: PeriodDay = None,
    timezone: Zone = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Recorded sessions, the latest first, of all days or of those from `start` to `end`. The running timer is not
    in it. `q` searches the notes and the task."""
    with db() as c:
        c.execute("BEGIN")
        when = time_sessions.period(start, end, timezone)
        return time_sessions.list_sessions(c, p, when, q=q, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/time-summary", response_model=TimeSummaryOut)
def time_summary(p: str, start: PeriodDay = None, end: PeriodDay = None, timezone: Zone = None):
    """The totals of the same sessions. Time that two sessions share is counted in both."""
    with db() as c:
        c.execute("BEGIN")
        return time_sessions.summary(c, p, time_sessions.period(start, end, timezone))


@router.get("/api/v1/projects/{p}/time-by-task", response_model=Page[TaskTimeOut])
def time_by_task(
    p: str,
    start: PeriodDay = None,
    end: PeriodDay = None,
    timezone: Zone = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """The tasks worked on in the period, the most time first, each with its estimate and all its time so far."""
    with db() as c:
        c.execute("BEGIN")
        return time_sessions.by_task(c, p, time_sessions.period(start, end, timezone), cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/timer", response_model=TimerOut)
def get_timer(p: str):
    """The running timer, or null."""
    with db() as c:
        c.execute("BEGIN")
        return time_sessions.timer(c, p)


@router.post("/api/v1/projects/{p}/timer", status_code=201, response_model=CreatedOut)
def start_timer(p: str, body: TimerIn):
    """Start the timer now. A project has one; a second is refused (409)."""
    with db() as c:
        write_tx(c)
        return {"id": time_sessions.start(c, p, body.model_dump())}


@router.get("/api/v1/projects/{p}/time-sessions/{i}", response_model=TimeSessionOut)
def get_time_session(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return time_sessions.get(c, p, i)


@router.post("/api/v1/projects/{p}/time-sessions", status_code=201, response_model=CreatedOut)
def add_time_session(p: str, body: TimeSessionIn, today: Today = None):
    """A session that is over. One that shares time with another is refused, naming `allow_overlap`, until that is
    true. `today` is the user's local day."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": time_sessions.add(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/time-sessions/{i}", response_model=SavedOut)
def edit_time_session(p: str, i: str, body: TimeSessionPatch, today: Today = None):
    """Partial update, but the fields that say when and how long are written together. An end stops a running timer at
    that time."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": time_sessions.edit(c, p, i, body.revision, b, day)}


@router.post("/api/v1/projects/{p}/time-sessions/{i}/stop", response_model=TimerStoppedOut)
def stop_timer(p: str, i: str, body: ArchiveIn):
    """Stop the running timer now."""
    with db() as c:
        write_tx(c)
        return time_sessions.stop(c, p, i, body.revision)


@router.delete("/api/v1/projects/{p}/time-sessions/{i}", response_model=SavedOut)
def archive_time_session(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports. A running timer is discarded this way."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": time_sessions.archive(c, p, i, revision)}
