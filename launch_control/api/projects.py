"""Project routes."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse


from launch_control.logs import log
from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page_sorted
from launch_control.repository import db, project, rows
from launch_control.responses import ArchivedOut, CreatedOut, Page, ProjectOut, SavedOut
from launch_control.schemas import ArchiveIn, ProjectIn, ProjectPatch
from launch_control.services.projects import (
    EXPORT_FORMAT,
    EXPORT_VERSION,
    create,
    edit,
    export_filename,
    project_order,
    project_view,
    read_project,
    set_archived,
)


router = APIRouter()


@router.get("/api/v1/projects", response_model=Page[ProjectOut])
def list_projects(include_archived: Annotated[bool, Query()] = False, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Active projects; with include_archived=true, archived ones follow (archived_at is set on them)."""
    with db() as c:
        found = rows(c, "SELECT * FROM projects" + ("" if include_archived else " WHERE archived_at IS NULL"))
    return page_sorted(
        [project_view(r) for r in found],
        name="projects",
        key=project_order,
        kinds=(int, str, str, str, str),
        cursor=cursor,
        limit=limit,
    )


@router.post("/api/v1/projects/{p}/archive", response_model=ArchivedOut)
def archive_project(p: str, body: ArchiveIn):
    return set_archived(p, body.revision, True)


@router.post("/api/v1/projects/{p}/unarchive", response_model=ArchivedOut)
def unarchive_project(p: str, body: ArchiveIn):
    return set_archived(p, body.revision, False)


@router.get("/api/v1/exports/{p}")
def export_project(p: str):
    """The project as readable JSON (GA-10, F15): the project row and every row it owns, archived rows
    included, read in one snapshot. Rows are in creation order. It cannot be imported: that is what the
    project file is for (LC-17). It holds no session secrets."""
    with db() as c:
        c.execute("BEGIN")  # one read snapshot for every table
        found, tables = read_project(c, p)
        body = {
            "format": EXPORT_FORMAT,
            "version": EXPORT_VERSION,
            "exported_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "schema_version": c.execute("PRAGMA user_version").fetchone()[0],
            "project": found,
            "tables": tables,
            # Spec 02: an export without the attached files says so. The project file and backups hold them.
            "files_not_included": sorted({a["sha256"] for a in tables["attachments"]}),
        }
    log.info("project %s exported", p)
    name = export_filename(found["name"])
    return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/api/v1/projects", status_code=201, response_model=CreatedOut)
def create_project(body: ProjectIn):
    return {"id": create(body.model_dump(exclude={"revision"}))}


@router.get("/api/v1/projects/{p}", response_model=ProjectOut)
def get_project(p: str):
    """The project itself. Its tasks, milestones and other records are separate lists (D-036)."""
    with db() as c:
        project(c, p)
        return project_view(rows(c, "SELECT * FROM projects WHERE id=?", (p,))[0])


@router.patch("/api/v1/projects/{p}", response_model=SavedOut)
def edit_project(p: str, body: ProjectPatch):
    return {"ok": True, "revision": edit(p, body.revision, body.model_dump(exclude_unset=True, exclude={"revision"}))}
