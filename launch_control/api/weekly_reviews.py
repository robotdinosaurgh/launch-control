"""Weekly review routes (LC-11c). The reviews of a milestone are in gates.py."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, Page, SavedOut, WeeklyReviewItemOut, WeeklyReviewOut
from launch_control.schemas import ArchiveIn, FinishIn, WeeklyReviewIn, WeeklyReviewPatch
from launch_control.services import weekly_reviews
from launch_control.api.tasks import Today


router = APIRouter()


@router.get("/api/v1/projects/{p}/reviews", response_model=Page[WeeklyReviewItemOut])
def list_weekly_reviews(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    finished: bool | None = None,
    archived: bool = False,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Weekly reviews, the latest week first, without their figures. `q` searches the texts and priorities;
    `archived` lists only archived reviews."""
    with db() as c:
        c.execute("BEGIN")
        return weekly_reviews.list_reviews(c, p, q=q, finished=finished, archived=archived, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/reviews/{i}", response_model=WeeklyReviewOut)
def get_weekly_review(p: str, i: str, today: Today = None):
    """One review. The figures of a draft are worked out now; those of a finished review are as it stored them."""
    with db() as c:
        c.execute("BEGIN")
        return weekly_reviews.get(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/reviews", status_code=201, response_model=CreatedOut)
def add_weekly_review(p: str, body: WeeklyReviewIn, today: Today = None):
    """A draft. Each week has one review, and an archived one keeps its week (409)."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": weekly_reviews.add(c, p, b, today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/reviews/{i}", response_model=SavedOut)
def edit_weekly_review(p: str, i: str, body: WeeklyReviewPatch):
    """Partial update. Changes of a finished review are kept in the audit log, and never change its figures."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": weekly_reviews.edit(c, p, i, body.revision, b)}


@router.post("/api/v1/projects/{p}/reviews/{i}/finish", response_model=SavedOut)
def finish_weekly_review(p: str, i: str, body: FinishIn, today: Today = None):
    """Store the figures as they are now. They never change after that, and a review is finished only once."""
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": weekly_reviews.finish(c, p, i, body.revision, day)}


@router.delete("/api/v1/projects/{p}/reviews/{i}", response_model=SavedOut)
def archive_weekly_review(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it keeps its figures and can be brought back."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": weekly_reviews.archive(c, p, i, revision)}


@router.post("/api/v1/projects/{p}/reviews/{i}/unarchive", response_model=SavedOut)
def unarchive_weekly_review(p: str, i: str, body: ArchiveIn):
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": weekly_reviews.unarchive(c, p, i, body.revision)}
