"""Import of a file exported from GitHub (LC-16b). Nothing here makes a connection."""

import sqlite3
from fastapi import APIRouter


from launch_control.errors import ApiError
from launch_control.logs import log
from launch_control.repository import db, write_tx
from launch_control.responses import GithubImportedOut, GithubPreviewOut
from launch_control.schemas import GithubImportIn, GithubPreviewIn
from launch_control.services import backups, github


router = APIRouter()


@router.post("/api/v1/projects/{p}/github-import/preview", response_model=GithubPreviewOut)
def preview_github_import(p: str, body: GithubPreviewIn):
    """What an import of this file would do with each issue and milestone. Changes nothing."""
    with db() as c:
        c.execute("BEGIN")
        return github.preview(c, p, body.content, body.rules.model_dump() if body.rules else None)


@router.post("/api/v1/projects/{p}/github-import/commit", status_code=201, response_model=GithubImportedOut)
def commit_github_import(p: str, body: GithubImportIn):
    """Import a previewed file. It is sent again with the digest of its preview: 409 if any item would now be treated
    differently. Of the differences, only the fields in `take` are changed here. The database is backed up once every
    check has passed."""
    with db() as c:
        write_tx(c)
        done = github.commit(c, p, body.content, body.rules.model_dump(), body.digest, body.take)
        # Taken while this transaction holds the write lock, so the copy is the state before the import.
        try:
            saved = backups.backup("pre-import")
        except (OSError, sqlite3.Error):
            log.exception("backup before import failed")
            raise ApiError(500, "The backup before import failed, so nothing was imported.") from None
        return {**done, "backup": saved}
