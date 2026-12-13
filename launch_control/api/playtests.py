"""Playtest routes: sessions, their sample size and the redacted report (LC-13b)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.api.tasks import Today
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, Page, PlaytestOut, PlaytestReportOut, PlaytestSummaryOut, SavedOut
from launch_control.schemas import PlaytestIn, PlaytestPatch, PlaytestReportIn
from launch_control.services import playtests


router = APIRouter()
Build = Annotated[str | None, Query(max_length=500)]


@router.get("/api/v1/projects/{p}/playtests", response_model=Page[PlaytestOut])
def list_playtests(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    build: Build = None,
    planned: bool | None = None,
    consent: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Sessions: planned ones first, then the latest. `consent` says whether there is a consent note. `q` searches
    every text field."""
    with db() as c:
        c.execute("BEGIN")
        return playtests.list_playtests(
            c, p, q=q, build=build, planned=planned, consent=consent, cursor=cursor, limit=limit
        )


@router.get("/api/v1/projects/{p}/playtest-summary", response_model=PlaytestSummaryOut)
def playtest_summary(p: str, build: Build = None):
    """The sample size and the figures of the sessions that took place. Planned ones are not counted."""
    with db() as c:
        c.execute("BEGIN")
        return playtests.summary(c, p, build)


@router.post("/api/v1/projects/{p}/playtest-report", response_model=PlaytestReportOut)
def playtest_report(p: str, body: PlaytestReportIn):
    """A report in plain text without tester codes, consent notes, exact days, addresses and the given words. Sessions
    without a consent note are left out. Nothing is stored or sent. It is a POST so that the words, which are often
    names, are in no address."""
    with db() as c:
        c.execute("BEGIN")
        return playtests.report(c, p, body.build, body.remove)


@router.get("/api/v1/projects/{p}/playtests/{i}", response_model=PlaytestOut)
def get_playtest(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return playtests.get(c, p, i)


@router.post("/api/v1/projects/{p}/playtests", status_code=201, response_model=CreatedOut)
def add_playtest(p: str, body: PlaytestIn, today: Today = None):
    """One session with one tester. Without a day it is planned, and has no results yet. `today` is the user's local
    day."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": playtests.add(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/playtests/{i}", response_model=SavedOut)
def edit_playtest(p: str, i: str, body: PlaytestPatch, today: Today = None):
    """Partial update. The audit log keeps that a consent note was added, changed or removed, but not its text."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": playtests.edit(c, p, i, body.revision, b, day)}


@router.delete("/api/v1/projects/{p}/playtests/{i}", response_model=SavedOut)
def archive_playtest(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": playtests.archive(c, p, i, revision)}
