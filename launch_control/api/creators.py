"""Creator and outreach routes (LC-12c). Nothing here sends anything: a contact is a record of what the user did."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, CreatorOut, OutreachOut, Page, SavedOut
from launch_control.schemas import AiPolicy, CreatorIn, CreatorPatch, OutreachIn, OutreachPatch
from launch_control.services import creators
from launch_control.api.tasks import Today


router = APIRouter()
Rev = Annotated[int, Query(ge=1)]


@router.get("/api/v1/projects/{p}/creators", response_model=Page[CreatorOut])
def list_creators(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    ai_policy: AiPolicy | None = None,
    opted_out: bool | None = None,
    suggested: bool | None = None,
    follow_up_due: bool | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Creators with the contacts with them: due follow-ups first, then those not contacted yet, and those who opted
    out last. `suggested` lists who is worth writing to now, which never includes a creator who opted out. `q` searches
    names, platforms, contacts and fit notes. `today` is the user's local day."""
    with db() as c:
        c.execute("BEGIN")
        return creators.list_creators(
            c,
            p,
            q=q,
            ai_policy=ai_policy,
            opted_out=opted_out,
            suggested=suggested,
            follow_up_due=follow_up_due,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/creators/{i}", response_model=CreatorOut)
def get_creator(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        return creators.get_creator(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/creators", status_code=201, response_model=CreatedOut)
def add_creator(p: str, body: CreatorIn, today: Today = None):
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": creators.add_creator(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/creators/{i}", response_model=SavedOut)
def edit_creator(p: str, i: str, body: CreatorPatch, today: Today = None):
    """Partial update. A change of the AI policy or the opt-out is kept in the audit log."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": creators.edit_creator(c, p, i, body.revision, b, day)}


@router.delete("/api/v1/projects/{p}/creators/{i}", response_model=SavedOut)
def archive_creator(p: str, i: str, revision: Rev):
    """Archived, not deleted. Refused (409) for a creator who opted out, so the opt-out is not lost."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": creators.archive_creator(c, p, i, revision)}


@router.get("/api/v1/projects/{p}/outreach", response_model=Page[OutreachOut])
def list_outreach(
    p: str,
    creator_id: Annotated[str | None, Query(max_length=64)] = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Drafts first, then the latest contact."""
    with db() as c:
        c.execute("BEGIN")
        return creators.list_outreach(c, p, creator=creator_id, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/outreach/{i}", response_model=OutreachOut)
def get_outreach(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return creators.get_outreach(c, p, i)


@router.post("/api/v1/projects/{p}/outreach", status_code=201, response_model=CreatedOut)
def add_outreach(p: str, body: OutreachIn, today: Today = None):
    """A record of one contact with one creator, or a draft without a day. Nothing is sent: the user does that.
    Refused (409) for a creator who opted out."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": creators.add_outreach(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/outreach/{i}", response_model=SavedOut)
def edit_outreach(p: str, i: str, body: OutreachPatch, today: Today = None):
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": creators.edit_outreach(c, p, i, body.revision, b, day)}


@router.delete("/api/v1/projects/{p}/outreach/{i}", response_model=SavedOut)
def archive_outreach(p: str, i: str, revision: Rev):
    """Archived, not deleted: it stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": creators.archive_outreach(c, p, i, revision)}
