"""Release day routes (LC-08c, spec §8 rebaseline)."""

from fastapi import APIRouter


from launch_control.repository import db, project, rows, write_tx
from launch_control.responses import RebaselinedOut, RebaselinePreviewOut
from launch_control.schemas import RebaselineIn, RebaselinePreviewIn
from launch_control.services.release import preview, rebaseline


router = APIRouter()


@router.post("/api/v1/projects/{p}/rebaseline/preview", response_model=RebaselinePreviewOut)
def preview_rebaseline(p: str, body: RebaselinePreviewIn):
    """Which open tasks and milestones another planned day, an actual release day, or another preferred month would
    move. Changes nothing. An omitted field stays as it is."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        row = rows(c, "SELECT * FROM projects WHERE id=?", (p,))[0]
        return preview(c, row, body.model_dump(exclude_unset=True))


@router.post("/api/v1/projects/{p}/rebaseline/commit", response_model=RebaselinedOut)
def commit_rebaseline(p: str, body: RebaselineIn):
    """Set (or with null, clear) the planned day or the actual one, with the digest of its preview. Dates are counted
    from the actual day once it is known. 409 if the project or anything in the preview has changed since."""
    with db() as c:
        write_tx(c)
        project(c, p)
        days = body.model_dump(exclude_unset=True, exclude={"digest", "revision"})
        return rebaseline(c, p, body.revision, days, body.digest)
