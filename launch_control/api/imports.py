"""Phase I import route."""

import sqlite3
from typing import Any
from fastapi import APIRouter, Response


from launch_control.errors import ApiError, fail
from launch_control.logs import log
from launch_control.repository import audit, db
from launch_control.responses import ImportCommitOut, ImportPreviewOut
from launch_control.schemas import ImportCommitIn, ImportIn
from launch_control.services import backups
from launch_control.services.importer import (
    ROW_GROUPS,
    canonical_digest,
    import_data,
    load_import,
    parse_source,
    source_warnings,
)


router = APIRouter()


@router.post("/api/v1/imports/preview", response_model=ImportPreviewOut, response_model_exclude_unset=True)
def preview_import(body: ImportIn):
    """Check a Phase I archive and report what an import would create. Nothing is saved.

    `duplicate: true` means it is already imported; `id` is then the existing project. Pass `clone: true` to
    preview a separate copy anyway."""
    return run_import(body.archive, body.clone, None)


@router.post(
    "/api/v1/imports/commit",
    status_code=201,
    response_model=ImportCommitOut,
    response_model_exclude_unset=True,
    responses={200: {"model": ImportCommitOut, "description": "Already imported: nothing was changed"}},
)
def commit_import(body: ImportCommitIn, response: Response):
    """Import a previewed archive. The archive is sent again with the digest from its preview; a different
    archive is refused. The database is backed up only once every check has passed, just before it commits."""
    out = run_import(body.archive, body.clone, body.digest)
    if out["duplicate"]:
        response.status_code = 200
    return out


def run_import(archive: str, clone: bool, confirmed: str | None) -> dict[str, Any]:
    """Preview (confirmed is None) or commit (confirmed is the preview's digest) an archive."""
    text, raw, guides, ignored, archive_digest = load_import(archive)
    s = parse_source(raw)
    digest = canonical_digest(raw, guides)
    if confirmed is not None and confirmed != digest:
        fail("Preview digest mismatch: preview the archive again before importing", 409)
    summary = {
        "counts": {k: len(getattr(s, k)) for k in ROW_GROUPS},
        "resources": len(guides),
        "digest": digest,
        "warnings": source_warnings(s, ignored),
    }
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        # The raw-archive digest matches projects imported before GA-8, which stored that instead.
        existing = c.execute(
            "SELECT i.project_id, p.archived_at IS NOT NULL FROM imports i JOIN projects p ON p.id=i.project_id"
            " WHERE i.digest IN (?,?) ORDER BY i.rowid LIMIT 1",
            (digest, archive_digest),
        ).fetchone()
        if existing and not clone:
            # `archived`: the existing project is archived, so it must be unarchived before it can be opened.
            return {"duplicate": True, "id": existing[0], "archived": bool(existing[1]), **summary}
        try:
            p = import_data(c, s, guides, digest, text)
        except (KeyError, TypeError, ValueError, OverflowError, sqlite3.InterfaceError, sqlite3.ProgrammingError):
            fail("Invalid source fields or references")
        if confirmed is None:
            c.rollback()
            return {"duplicate": False, **summary}
        audit(
            c,
            p,
            "project.imported",
            "project",
            p,
            digest=digest,
            clone_of=existing[0] if existing else None,
            counts=summary["counts"],
            resources=len(guides),
        )
        # Taken while this transaction holds the write lock, so the copy is exactly the state before
        # the import. A rejected import never reaches this point and leaves no backup.
        try:
            saved = backups.backup("pre-import")
        except (OSError, sqlite3.Error):
            log.exception("backup before import failed")
            raise ApiError(500, "The backup before import failed, so nothing was imported.") from None
        return {"duplicate": False, "id": p, "backup": saved, **summary}
