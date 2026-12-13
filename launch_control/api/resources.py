"""Resource routes: Markdown guides and notes, their versions, tags and files (LC-11a)."""

from typing import Annotated
from fastapi import APIRouter, Query, Response


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import (
    CreatedOut,
    Page,
    ResourceItemOut,
    ResourceOut,
    ResourceVersionItemOut,
    ResourceVersionOut,
    SavedOut,
    TagsOut,
)
from launch_control.schemas import FileIn, ResourceIn, ResourcePatch
from launch_control.services import attachments, resources


router = APIRouter()


@router.get("/api/v1/projects/{p}/resources", response_model=Page[ResourceItemOut])
def list_resources(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Resources as created or imported, without their text. `q` searches the title, text, tags, file name and
    source address, and `excerpt` is the first line of the text that matches."""
    with db() as c:
        c.execute("BEGIN")
        return resources.list_resources(c, p, q=q, tag=tag, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/resource-tags", response_model=TagsOut)
def list_resource_tags(p: str):
    """Every tag in use in this project, by name."""
    with db() as c:
        c.execute("BEGIN")
        return resources.tags(c, p)


@router.get("/api/v1/projects/{p}/resources/{i}", response_model=ResourceOut)
def get_resource(p: str, i: str):
    """One resource with its text, exactly as written or imported."""
    with db() as c:
        c.execute("BEGIN")
        return resources.get(c, p, i)


@router.post("/api/v1/projects/{p}/resources", status_code=201, response_model=CreatedOut)
def add_resource(p: str, body: ResourceIn):
    with db() as c:
        write_tx(c)
        return {"id": resources.add(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/resources/{i}", response_model=SavedOut)
def edit_resource(p: str, i: str, body: ResourcePatch):
    """Partial update. A changed text becomes a new version, and the earlier ones stay."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": resources.edit(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/resources/{i}", response_model=SavedOut)
def archive_resource(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports, with its versions."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": resources.archive(c, p, i, revision)}


@router.get("/api/v1/projects/{p}/resources/{i}/versions", response_model=Page[ResourceVersionItemOut])
def list_resource_versions(p: str, i: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """When each text was saved, newest first. The first is the current text. Empty until the text changes."""
    with db() as c:
        c.execute("BEGIN")
        return resources.versions(c, p, i, cursor, limit)


@router.get("/api/v1/projects/{p}/resources/{i}/versions/{v}", response_model=ResourceVersionOut)
def get_resource_version(p: str, i: str, v: str):
    with db() as c:
        c.execute("BEGIN")
        return resources.version(c, p, i, v)


@router.post("/api/v1/projects/{p}/resources/{i}/files", status_code=201, response_model=CreatedOut)
def add_resource_file(p: str, i: str, body: FileIn):
    """Attach a PDF, picture or plain text of at most 8 MB, as base64."""
    data = attachments.decode(body.content)
    with db() as c:
        write_tx(c)
        return {"id": resources.add_file(c, p, i, body.filename, data)}


@router.get("/api/v1/projects/{p}/resource-files/{i}", response_class=Response)
def download_resource_file(p: str, i: str):
    """The file, checked against its stored hash. Always a download, never shown by the browser."""
    with db() as c:
        c.execute("BEGIN")
        row, data = attachments.read(c, resources.FILE, p, i)
    headers = {"Content-Disposition": attachments.disposition(row["filename"])}
    return Response(data, media_type="application/octet-stream", headers=headers)


@router.delete("/api/v1/projects/{p}/resource-files/{i}", response_model=SavedOut)
def remove_resource_file(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: the file stays stored and in backups. `revision` is the file's."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": resources.remove_file(c, p, i, revision)}
