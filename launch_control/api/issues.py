"""Issue routes: the defects of the game and the evidence for them (LC-13a)."""

from typing import Annotated
from fastapi import APIRouter, Query, Response


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import CreatedOut, IssueOut, Page, SavedOut
from launch_control.schemas import FileIn, IssueIn, IssuePatch, IssueSeverity, IssueStatus
from launch_control.services import attachments, issues


router = APIRouter()


@router.get("/api/v1/projects/{p}/issues", response_model=Page[IssueOut])
def list_issues(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    severity: IssueSeverity | None = None,
    status: IssueStatus | None = None,
    unresolved: bool | None = None,
    duplicate: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Issues: unresolved ones first, the most severe on top and unrated ones last. `status` leaves duplicates
    out, because only their original counts. `q` searches every text field of an issue."""
    with db() as c:
        c.execute("BEGIN")
        return issues.list_issues(
            c,
            p,
            q=q,
            severity=severity,
            status=status,
            unresolved=unresolved,
            duplicate=duplicate,
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/issues/{i}", response_model=IssueOut)
def get_issue(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return issues.get(c, p, i)


@router.post("/api/v1/projects/{p}/issues", status_code=201, response_model=CreatedOut)
def add_issue(p: str, body: IssueIn):
    with db() as c:
        write_tx(c)
        return {"id": issues.add(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/issues/{i}", response_model=SavedOut)
def edit_issue(p: str, i: str, body: IssuePatch):
    """Partial update. Closing needs a verification. A change of the severity, status, verification or original is
    kept in the audit log."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": issues.edit(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/issues/{i}", response_model=SavedOut)
def archive_issue(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports. Refused while other issues are duplicates of it."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": issues.archive(c, p, i, revision)}


@router.post("/api/v1/projects/{p}/issues/{i}/files", status_code=201, response_model=CreatedOut)
def add_issue_file(p: str, i: str, body: FileIn):
    """Attach a PDF, picture or plain text, such as a log, of at most 8 MB, as base64."""
    data = attachments.decode(body.content)
    with db() as c:
        write_tx(c)
        return {"id": issues.add_file(c, p, i, body.filename, data)}


@router.get("/api/v1/projects/{p}/issue-files/{i}", response_class=Response)
def download_issue_file(p: str, i: str):
    """The file, checked against its stored hash. Always a download, never shown by the browser."""
    with db() as c:
        c.execute("BEGIN")
        row, data = attachments.read(c, issues.FILE, p, i)
    headers = {"Content-Disposition": attachments.disposition(row["filename"])}
    return Response(data, media_type="application/octet-stream", headers=headers)


@router.delete("/api/v1/projects/{p}/issue-files/{i}", response_model=SavedOut)
def remove_issue_file(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: the file stays stored and in backups. `revision` is the file's."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": issues.remove_file(c, p, i, revision)}
