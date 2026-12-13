"""Routes for the checks of the release gate (LC-15b), the launch-day checklist and the support reviews (LC-15c)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, Page, ReleaseCheckOut, SavedOut
from launch_control.schemas import ReleaseCheckIn, ReleaseCheckKind, ReleaseCheckPatch
from launch_control.services import release_checks
from launch_control.api.tasks import Today


router = APIRouter()


@router.get("/api/v1/projects/{p}/release-checks", response_model=Page[ReleaseCheckOut])
def list_release_checks(
    p: str,
    kind: ReleaseCheckKind = "gate",
    blocking: bool | None = None,
    overdue: bool | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """One of the three lists: the checks of the release gate as they were entered, the launch-day checklist or the
    support reviews by day. `blocking` keeps the required checks of the gate that are still open, `overdue` the open
    entries whose day has passed. `today` is the user's local day."""
    with db() as c:
        c.execute("BEGIN")
        return release_checks.list_checks(
            c,
            p,
            kind=kind,
            blocking=blocking,
            overdue=overdue,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.post("/api/v1/projects/{p}/release-checks", status_code=201, response_model=CreatedOut)
def add_release_check(p: str, body: ReleaseCheckIn):
    """An entry of the list `kind`. Only a check of the release gate can be required, and only the other two have
    `relative_days`, the days from the release."""
    b = body.model_dump(exclude={"revision"})
    if "required" not in body.model_fields_set:
        del b["required"]
    with db() as c:
        write_tx(c)
        return {"id": release_checks.add(c, p, b)}


@router.patch("/api/v1/projects/{p}/release-checks/{i}", response_model=SavedOut)
def edit_release_check(p: str, i: str, body: ReleaseCheckPatch):
    """Partial update. `waived` needs a reason, and `done` needs evidence, or the findings of a support review. The
    audit log keeps every change of these, of the days from the release, and of whether a check is required."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": release_checks.edit(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/release-checks/{i}", response_model=SavedOut)
def archive_release_check(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports. The release gate no longer checks it, and
    it no longer has a day."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": release_checks.archive(c, p, i, revision)}
