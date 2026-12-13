"""Backup and restore routes."""

import sqlite3
import zipfile
from contextlib import closing
from fastapi import APIRouter


from launch_control.errors import ApiError, fail
from launch_control.logs import log
from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page_sorted
from launch_control.repository import GATE, db, uid
from launch_control.responses import BackupMadeOut, BackupOut, Page, RestoredOut, RestorePreviewOut, StorageOut
from launch_control.schemas import RestoreIn, RestorePreviewIn
from launch_control.services import backups, files
from launch_control.services.backups import (
    STAGING,
    _restore_lock,
    backup_file,
    backups_dir,
    clear_staging,
    counts,
    inspect_staged,
    list_backups,
    staging_dir,
)
from launch_control import state


router = APIRouter()


@router.post("/api/v1/backups", status_code=201, response_model=BackupMadeOut)
def make_backup():
    name = backups.backup("manual")
    return {"filename": name, **files.contents(backups_dir() / name)}


@router.get("/api/v1/storage", response_model=StorageOut)
def storage():
    """Where the data and the backups are, so that the user can copy them."""
    with db() as c:
        version = c.execute("PRAGMA user_version").fetchone()[0]
    return {
        "data_folder": str(state.DATA.resolve()),
        "backups_folder": str(backups_dir().resolve()),
        "database_version": version,
    }


@router.get("/api/v1/backups", response_model=Page[BackupOut])
def get_backups(cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Backups, newest first."""
    return page_sorted(
        list_backups(),
        name="backups",
        key=lambda b: (b["created_local"], b["filename"]),
        kinds=(str, str),
        cursor=cursor,
        limit=limit,
        descending=True,
    )


@router.post("/api/v1/restore/preview", response_model=RestorePreviewOut)
def restore_preview(body: RestorePreviewIn):
    """Copy a backup to staging and check it. Nothing live is touched."""
    src = backup_file(body.filename)
    with _restore_lock:
        clear_staging()
        rid = uid()
        path = staging_dir() / f"{rid}.sqlite"
        try:
            zipped, held = backups.stage(src, path)
            summary = inspect_staged(path, held)
        except BaseException:
            clear_staging()
            raise
        with db() as c:
            current = counts(c)
        STAGING[rid] = {"path": path, "zip": zipped, "filename": body.filename}
        return {"restore_id": rid, "filename": body.filename, "current": current, **summary}


@router.post("/api/v1/restore/commit", response_model=RestoredOut)
def restore(body: RestoreIn):
    """Replace the live database with the previewed backup. Needs confirm = "RESTORE"."""
    if body.confirm != "RESTORE":
        fail("Type RESTORE to confirm that the current data will be replaced", field="confirm")
    with _restore_lock:
        staged = STAGING.get(body.restore_id)
        if staged is None:
            fail("This restore preview is no longer available; preview the backup again", 409, field="restore_id")
        with GATE.exclusive():
            with closing(sqlite3.connect(state.DATA / "workspace.sqlite", timeout=10)) as live:
                try:
                    rollback = backups.write_backup("pre-restore", source=live)
                except (OSError, sqlite3.Error):
                    log.exception("rollback backup before restore failed")
                    raise ApiError(500, "The rollback backup failed, so nothing was restored.") from None
                try:
                    # Files first: they are only added, so a failure here or below leaves the current data whole.
                    if staged["zip"]:
                        files.unpack_blobs(staged["zip"])
                except (OSError, ApiError, zipfile.BadZipFile):
                    log.exception("restoring the attached files failed")
                    raise ApiError(
                        500,
                        f"The attached files could not be restored, so nothing was changed. Rollback backup: {rollback}.",
                    ) from None
                try:
                    with closing(sqlite3.connect(staged["path"])) as src:
                        src.backup(live)  # one write transaction on the live database: all or nothing
                    ok = live.execute("PRAGMA quick_check").fetchone()[0] == "ok"
                    live.execute("PRAGMA journal_mode=WAL")
                except sqlite3.Error:
                    log.exception("restore failed")
                    raise ApiError(
                        500, f"The restore failed and the database was not changed. Rollback backup: {rollback}."
                    ) from None
                if not ok:
                    backups.put_back(live, rollback)
                    live.execute("PRAGMA journal_mode=WAL")
                    raise ApiError(
                        500, f"The restored database failed its check; the previous data was put back from {rollback}."
                    )
        filename = staged["filename"]
        clear_staging()
    log.info("restored from %s, rollback backup %s", filename, rollback)
    return {"restored": filename, "rollback_backup": rollback}
