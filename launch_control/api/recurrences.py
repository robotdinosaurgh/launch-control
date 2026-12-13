"""Recurring task routes (LC-08b)."""

import datetime
import sqlite3
from typing import Annotated, Any
from fastapi import APIRouter, Query


from launch_control.errors import fail
from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page
from launch_control.repository import audit, current, db, insert, project, rows, uid, update, utc_now, write_tx
from launch_control.responses import CreatedOut, OccurrencesOut, Page, RecurrenceOut, SavedOut, TasksCreatedOut
from launch_control.schemas import OccurrencesIn, RecurrenceIn, RecurrencePatch
from launch_control.services.recurrences import SCHEDULE, check_schedule, create_tasks, occurrences


router = APIRouter()


def _live(c: sqlite3.Connection, p: str, i: str, revision: int) -> dict[str, Any]:
    rule = current(c, "recurrences", i, p, revision)
    if rule["archived_at"] is not None:
        fail("Record not found", 404)
    return rule


@router.get("/api/v1/projects/{p}/recurrences", response_model=Page[RecurrenceOut])
def list_recurrences(p: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Recurring task rules, as created or imported. Without interval_days a rule has no schedule yet."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        return page(
            c,
            name="recurrences",
            columns="*",
            source="recurrences",
            where="project_id=? AND archived_at IS NULL",
            args=[p],
            keys=[("rowid", int)],
            cursor=cursor,
            limit=limit,
        )


@router.post("/api/v1/projects/{p}/recurrences", status_code=201, response_model=CreatedOut)
def add_recurrence(p: str, body: RecurrenceIn):
    """Create a rule. It creates no tasks."""
    d = body.model_dump(exclude={"revision"})
    check_schedule(d)
    i = uid()
    with db() as c:
        write_tx(c)
        project(c, p)
        insert(c, "recurrences", {"id": i, "project_id": p, **d})
    return {"id": i}


@router.patch("/api/v1/projects/{p}/recurrences/{i}", response_model=SavedOut)
def edit_recurrence(p: str, i: str, body: RecurrencePatch):
    """Partial update. Tasks already created from the rule are not changed."""
    d = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        project(c, p)
        old = _live(c, p, i, body.revision)
        if d.keys() & set(SCHEDULE):
            check_schedule({**old, **d})
        return {"ok": True, "revision": update(c, "recurrences", i, p, body.revision, d)}


@router.delete("/api/v1/projects/{p}/recurrences/{i}", response_model=SavedOut)
def archive_recurrence(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Stop a rule. The row is archived, not deleted (spec §8), and its tasks stay as they are."""
    with db() as c:
        write_tx(c)
        project(c, p)
        _live(c, p, i, revision)
        rev = update(c, "recurrences", i, p, revision, {"archived_at": utc_now()})
        audit(c, p, "recurrence.archived", "recurrence", i)
    return {"ok": True, "revision": rev}


@router.get("/api/v1/projects/{p}/recurrences/{i}/occurrences", response_model=OccurrencesOut)
def preview_occurrences(
    p: str, i: str, start: Annotated[datetime.date, Query()], end: Annotated[datetime.date, Query()]
):
    """The rule's days from start to end, both included, and which already have a task. Changes nothing."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        found = rows(c, "SELECT * FROM recurrences WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
        if not found:
            fail("Record not found", 404)
        return {"revision": found[0]["revision"], **occurrences(c, found[0], start, end)}


@router.post("/api/v1/projects/{p}/recurrences/{i}/tasks", response_model=TasksCreatedOut)
def create_recurring_tasks(p: str, i: str, body: OccurrencesIn):
    """Create one task for each day of the range that has none yet. Repeating the request creates nothing more;
    the rule's revision makes sure the tasks are those of the rule the user saw."""
    start, end = (datetime.date.fromisoformat(day) for day in (body.start, body.end))
    with db() as c:
        write_tx(c)
        project(c, p)
        return {"created": create_tasks(c, _live(c, p, i, body.revision), start, end)}
