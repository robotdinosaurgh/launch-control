"""Risk routes: the risk register (LC-10c)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, Page, RiskOut, SavedOut
from launch_control.schemas import RiskIn, RiskPatch, RiskStatus
from launch_control.services import risks
from launch_control.api.tasks import Today


router = APIRouter()


@router.get("/api/v1/projects/{p}/risks", response_model=Page[RiskOut])
def list_risks(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status: RiskStatus | None = None,
    unresolved: bool | None = None,
    review_overdue: bool | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Risks: unresolved ones first, then the highest score first and those without a score last. `q` searches
    every text field of a risk. `today` is the user's local day, for `review_overdue`."""
    with db() as c:
        c.execute("BEGIN")
        return risks.list_risks(
            c,
            p,
            q=q,
            status=status,
            unresolved=unresolved,
            review_overdue=review_overdue,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/risks/{i}", response_model=RiskOut)
def get_risk(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        return risks.get(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/risks", status_code=201, response_model=CreatedOut)
def add_risk(p: str, body: RiskIn):
    with db() as c:
        write_tx(c)
        return {"id": risks.add(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/risks/{i}", response_model=SavedOut)
def edit_risk(p: str, i: str, body: RiskPatch):
    """Partial update. A change of the likelihood, impact, rationale or status is kept in the audit log."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": risks.edit(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/risks/{i}", response_model=SavedOut)
def archive_risk(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": risks.archive(c, p, i, revision)}
