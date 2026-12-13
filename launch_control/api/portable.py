"""Routes for the portable project file (LC-17): export, and an import in parts with a preview."""

from typing import Annotated
from fastapi import APIRouter, Query, Response


from launch_control.responses import OkOut, ProjectFileImportedOut, ProjectFilePreviewOut, UploadOut, UploadPartOut
from launch_control.schemas import ProjectFileImportIn, UploadIn, UploadPartIn
from launch_control.services import portable, uploads


router = APIRouter()


@router.get("/api/v1/exports/{p}/file")
def export_project_file(p: str, with_files: Annotated[bool, Query()] = True):
    """The project as one ZIP that another Launch Control can import, active or archived. It has every record, also
    archived ones, and the audit history, but no session secrets, and no folders of this computer."""
    name, data, held, left = portable.export(p, with_files)
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Attached-Files": str(held),
            "X-Missing-Files": str(left),
        },
    )


@router.post("/api/v1/project-imports", status_code=201, response_model=UploadOut)
def start_project_import(body: UploadIn):
    """Say how large the project file is. Its parts come next. A file that was still on its way is given up."""
    return {"upload_id": uploads.start(body.size), "part_size": uploads.PART}


@router.post("/api/v1/project-imports/{u}/parts", response_model=UploadPartOut)
def add_project_import_part(u: str, body: UploadPartIn):
    return {"received": uploads.add(u, body.offset, body.content)}


@router.post("/api/v1/project-imports/{u}/preview", response_model=ProjectFilePreviewOut)
def preview_project_import(u: str):
    """Check the whole file and say what an import would do. Changes nothing."""
    with uploads.LOCK:
        return portable.preview(uploads.complete(u))


@router.post("/api/v1/project-imports/{u}/commit", status_code=201, response_model=ProjectFileImportedOut)
def commit_project_import(u: str, body: ProjectFileImportIn):
    """Add the project, with the digest of its preview: 409 if the import would now do something else. It is checked
    again, and the database is backed up, before anything is written."""
    with uploads.LOCK:
        done = portable.commit(uploads.complete(u), body.digest, body.as_copy, body.name)
        uploads.discard(u)
        return done


@router.delete("/api/v1/project-imports/{u}", response_model=OkOut)
def discard_project_import(u: str):
    """Give up the file: its copy is deleted."""
    uploads.discard(u)
    return {"ok": True}
