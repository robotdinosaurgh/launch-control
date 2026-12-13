"""Decision routes: questions, what was decided, and what replaced it (LC-11b)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, DecisionArchivedOut, DecisionOut, Page, SavedOut
from launch_control.schemas import DecisionIn, DecisionPatch, DecisionStatus
from launch_control.services import decisions
from launch_control.api.tasks import Today


router = APIRouter()


@router.get("/api/v1/projects/{p}/decisions", response_model=Page[DecisionOut])
def list_decisions(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status: DecisionStatus | None = None,
    revisit_overdue: bool | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Open questions first, then decisions, then superseded ones, each with the latest decision date first. `q`
    searches every text field. `today` is the user's local day, for `revisit_overdue`."""
    with db() as c:
        c.execute("BEGIN")
        return decisions.list_decisions(
            c,
            p,
            q=q,
            status=status,
            revisit_overdue=revisit_overdue,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/decisions/{i}", response_model=DecisionOut)
def get_decision(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        return decisions.get(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/decisions", status_code=201, response_model=CreatedOut)
def add_decision(p: str, body: DecisionIn):
    """With `supersedes_id`, the new decision replaces that one, which is kept and can no longer be changed."""
    with db() as c:
        write_tx(c)
        return {"id": decisions.add(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/decisions/{i}", response_model=SavedOut)
def edit_decision(p: str, i: str, body: DecisionPatch):
    """Partial update. Changes of what was decided are kept in the audit log. A superseded decision is refused (409)."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": decisions.edit(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/decisions/{i}", response_model=DecisionArchivedOut)
def archive_decision(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports. A superseded decision is refused (409)."""
    with db() as c:
        write_tx(c)
        return decisions.archive(c, p, i, revision)
