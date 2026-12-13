"""The read-only list of a project's months."""

from fastapi import APIRouter


from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page
from launch_control.repository import db, project
from launch_control.responses import MonthOut, Page


router = APIRouter()


@router.get("/api/v1/projects/{p}/months", response_model=Page[MonthOut])
def list_months(p: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Monthly objectives, by month."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        return page(
            c,
            name="months",
            columns="*",
            source="months",
            where="project_id=? AND archived_at IS NULL",
            args=[p],
            keys=[("month", str), ("rowid", int)],
            cursor=cursor,
            limit=limit,
        )
