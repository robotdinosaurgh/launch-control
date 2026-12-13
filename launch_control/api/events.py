"""Event and calendar routes (LC-08a)."""

import datetime
from typing import Annotated, Literal
from fastapi import APIRouter, Query


from launch_control.errors import fail
from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page
from launch_control.repository import audit, current, db, insert, project, rows, uid, update, utc_now, write_tx
from launch_control.responses import CalendarItem, CreatedOut, EventOut, Page, SavedOut
from launch_control.schemas import EventIn, EventPatch
from launch_control.services.calendar import calendar
from launch_control.services.events import WHEN, event_view, when
from launch_control.api.tasks import Today


router = APIRouter()


@router.get("/api/v1/projects/{p}/calendar", response_model=Page[CalendarItem])
def read_calendar(
    p: str,
    start: Annotated[datetime.date, Query()],
    end: Annotated[datetime.date, Query()],
    precision: Literal["day", "month"] = "day",
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Tasks, milestones, events, campaigns, posts, and open entries of the launch-day checklist and the support reviews
    from start up to, not including, end, by date. precision=month lists the tasks and milestones that have a month but no day. `today` decides which posts are overdue."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        day = today or datetime.date.today()
        return calendar(c, p, start=start, end=end, precision=precision, today=day, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/events", response_model=Page[EventOut])
def list_events(p: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Events, by start."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        out = page(
            c,
            name="events",
            columns="*",
            source="events",
            where="project_id=? AND archived_at IS NULL",
            args=[p],
            keys=[("coalesce(start_date,start_utc,'')", str), ("rowid", int)],
            cursor=cursor,
            limit=limit,
        )
    out["items"] = [event_view(r) for r in out["items"]]
    return out


@router.get("/api/v1/projects/{p}/events/{i}", response_model=EventOut)
def get_event(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        found = rows(c, "SELECT * FROM events WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return event_view(found[0])


@router.post("/api/v1/projects/{p}/events", status_code=201, response_model=CreatedOut)
def add_event(p: str, body: EventIn):
    b = body.model_dump(exclude={"revision"})
    i = uid()
    d = {k: v for k, v in b.items() if k not in WHEN}
    with db() as c:
        write_tx(c)
        project(c, p)
        insert(c, "events", {"id": i, "project_id": p, **d, **when(b)})
    return {"id": i}


@router.patch("/api/v1/projects/{p}/events/{i}", response_model=SavedOut)
def edit_event(p: str, i: str, body: EventPatch):
    """Partial update. The fields that say when belong together: if any is sent, they replace all of them."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    d = {k: v for k, v in b.items() if k not in WHEN}
    if WHEN & b.keys():
        d.update(when(b))
    with db() as c:
        write_tx(c)
        project(c, p)
        if current(c, "events", i, p, body.revision)["archived_at"] is not None:
            fail("Record not found", 404)
        return {"ok": True, "revision": update(c, "events", i, p, body.revision, d)}


@router.delete("/api/v1/projects/{p}/events/{i}", response_model=SavedOut)
def archive_event(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Take an event off the calendar. The row is archived, not deleted (spec §8), and stays in exports."""
    with db() as c:
        write_tx(c)
        project(c, p)
        if current(c, "events", i, p, revision)["archived_at"] is not None:
            fail("Record not found", 404)
        rev = update(c, "events", i, p, revision, {"archived_at": utc_now()})
        audit(c, p, "event.archived", "event", i)
    return {"ok": True, "revision": rev}
