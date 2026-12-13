"""Marketing routes: campaigns, content and its posts (LC-12a). Nothing here sends anything anywhere."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CampaignOut, ContentOut, CreatedOut, Page, PostOut, SavedOut
from launch_control.schemas import (
    CampaignIn,
    CampaignPatch,
    ContentIn,
    ContentPatch,
    ContentStatus,
    PostIn,
    PostPatch,
    PostState,
)
from launch_control.services import marketing
from launch_control.api.tasks import Today


router = APIRouter()
Search = Annotated[str | None, Query(max_length=200)]
OneId = Annotated[str | None, Query(max_length=64)]
Rev = Annotated[int, Query(ge=1)]


@router.get("/api/v1/projects/{p}/campaigns", response_model=Page[CampaignOut])
def list_campaigns(
    p: str,
    q: Search = None,
    is_open: Annotated[bool | None, Query(alias="open")] = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Planned and active campaigns first, then by start day; `open` lists only those, or only the others. `q` searches
    titles and objectives."""
    with db() as c:
        c.execute("BEGIN")
        return marketing.list_campaigns(c, p, q=q, is_open=is_open, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/campaigns/{i}", response_model=CampaignOut)
def get_campaign(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return marketing.get_campaign(c, p, i)


@router.post("/api/v1/projects/{p}/campaigns", status_code=201, response_model=CreatedOut)
def add_campaign(p: str, body: CampaignIn):
    with db() as c:
        write_tx(c)
        return {"id": marketing.add_campaign(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/campaigns/{i}", response_model=SavedOut)
def edit_campaign(p: str, i: str, body: CampaignPatch):
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": marketing.edit_campaign(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/campaigns/{i}", response_model=SavedOut)
def archive_campaign(p: str, i: str, revision: Rev):
    """Archived, not deleted. Refused (409) while content belongs to it."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": marketing.archive_campaign(c, p, i, revision)}


@router.get("/api/v1/projects/{p}/content", response_model=Page[ContentOut])
def list_content(
    p: str,
    q: Search = None,
    campaign_id: OneId = None,
    status: ContentStatus | None = None,
    overdue: bool | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Content with its posts and linked assets, the newest first. `overdue` lists only content with a post whose
    planned day or time has passed. `q` searches titles, concepts, campaign titles and platforms."""
    with db() as c:
        c.execute("BEGIN")
        return marketing.list_content(
            c,
            p,
            q=q,
            campaign=campaign_id,
            status=status,
            overdue=overdue,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/content/{i}", response_model=ContentOut)
def get_content(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        return marketing.get_content(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/content", status_code=201, response_model=CreatedOut)
def add_content(p: str, body: ContentIn):
    with db() as c:
        write_tx(c)
        return {"id": marketing.add_content(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/content/{i}", response_model=SavedOut)
def edit_content(p: str, i: str, body: ContentPatch):
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": marketing.edit_content(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/content/{i}", response_model=SavedOut)
def archive_content(p: str, i: str, revision: Rev):
    """Archived, not deleted. Its posts leave the lists with it."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": marketing.archive_content(c, p, i, revision)}


@router.get("/api/v1/projects/{p}/posts", response_model=Page[PostOut])
def list_posts(
    p: str,
    content_id: OneId = None,
    state: PostState | None = None,
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Posts still to be published, by plan, then the published ones, the latest first."""
    with db() as c:
        c.execute("BEGIN")
        day = today or datetime.date.today()
        return marketing.list_posts(c, p, content=content_id, state=state, today=day, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/posts/{i}", response_model=PostOut)
def get_post(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        return marketing.get_post(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/posts", status_code=201, response_model=CreatedOut)
def add_post(p: str, body: PostIn, today: Today = None):
    """A record of a post on one platform. Nothing is posted: the user does that, and enters when."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": marketing.add_post(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/posts/{i}", response_model=SavedOut)
def edit_post(p: str, i: str, body: PostPatch, today: Today = None):
    """Partial update. The fields for when it is planned belong together: if any is sent, they replace all of them."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": marketing.edit_post(c, p, i, body.revision, b, day)}


@router.delete("/api/v1/projects/{p}/posts/{i}", response_model=SavedOut)
def archive_post(p: str, i: str, revision: Rev, today: Today = None):
    """Archived, not deleted. Nothing is removed from the platform."""
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": marketing.archive_post(c, p, i, revision, day)}
