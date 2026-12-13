"""Verified backups, daily retention and staged restore (GA-9)."""

from typing import Any
import shutil, sqlite3, re, datetime, threading
from contextlib import closing


from launch_control.errors import ApiError, fail
from launch_control.logs import log
from launch_control.migrations import MigrationError, load_migrations, migrate
from launch_control.repository import GATE, db, uid
from launch_control.services import files, uploads
from launch_control import state


def clear_partial():
    """Remove a backup that was not finished, for example because the computer was switched off."""
    for f in (state.DATA / "backups").glob("*.partial"):
        if BACKUP_NAME.fullmatch(f.name.removesuffix(".partial")):
            f.unlink(missing_ok=True)


def init():
    result = migrate()
    clear_partial()
    clear_staging()  # a restore preview never survives a restart
    uploads.clear()
    files.clear_partial()
    return result


# Backups and restore (GA-9, F11) --------------------------------------------------
# A backup is a SQLite backup-API copy written to a .partial file, switched to a single-file journal,
# verified (quick_check) and only then renamed to <kind>-<YYYYmmdd-HHMMSS>-<id>.sqlite, so a
# half-written file never looks like a backup. With attached files, that copy and the files go into one
# .zip with a manifest instead (D-044); without any, the backup stays a plain .sqlite file. Only automatic daily backups are pruned (D-021).
# A restore copies a backup to staging, checks it (integrity, foreign keys, schema version, and
# migrates an older copy), then, with every request connection closed, takes a verified rollback
# backup and writes the staged copy into the live database in one SQLite transaction.

BACKUP_NAME = re.compile(
    r"(?:(manual|daily|pre-import|pre-restore|pre-migration)(?:-v\d+-to-v\d+)?-)?(\d{8})-(\d{6})-[0-9a-f-]{8,36}\.(?:sqlite|zip)"
)


DAILY_KEEP, WEEKLY_KEEP = 7, 4


_daily_lock = threading.Lock()


_daily_checked = None


_daily_thread: threading.Thread | None = None


_restore_lock = threading.Lock()


STAGING: dict[str, Any] = {}  # the one pending restore preview: restore_id -> {"path", "filename"}


def backups_dir():
    folder = state.DATA / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_backup(kind, source=None):
    """Verified backup of the live database, or of the open connection `source`, with the files it refers to.
    Returns the file name."""
    folder = backups_dir()
    name = f"{kind}-{datetime.datetime.now():%Y%m%d-%H%M%S}-{uid()[:8]}.sqlite"
    partial = folder / (name + ".partial")
    try:
        with closing(sqlite3.connect(partial)) as out:
            if source is None:
                with GATE.shared(), closing(sqlite3.connect(state.DATA / "workspace.sqlite", timeout=10)) as live:
                    expected = live.execute("PRAGMA user_version").fetchone()[0]
                    live.backup(out)
            else:
                expected = source.execute("PRAGMA user_version").fetchone()[0]
                source.backup(out)
            out.execute("PRAGMA journal_mode=DELETE")  # one self-contained file
            if out.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("backup verification failed (quick_check)")
            if out.execute("PRAGMA user_version").fetchone()[0] != expected:
                raise sqlite3.DatabaseError("backup verification failed (schema version)")
        return files.finish_backup(partial, folder / name)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def backup(kind="manual"):
    return write_backup(kind)


def list_backups():
    """Backups, newest first. Files from before GA-9 (no kind in the name) count as manual."""
    found = []
    for f in backups_dir().iterdir():
        m = BACKUP_NAME.fullmatch(f.name)
        if not m or f.is_symlink() or not f.is_file():
            continue
        created = datetime.datetime.strptime(m[2] + m[3], "%Y%m%d%H%M%S")
        found.append(
            {
                "filename": f.name,
                "kind": m[1] or "manual",
                "created_local": created.isoformat(timespec="seconds"),
                "size": f.stat().st_size,
            }
        )
    return sorted(found, key=lambda b: (b["created_local"], b["filename"]), reverse=True)


def prune_daily():
    """Keep the newest daily backup of each of the 7 most recent days that have one, and of each of the
    4 most recent ISO weeks. Other kinds are never deleted here. Returns the removed names."""
    daily = [b for b in list_backups() if b["kind"] == "daily"]
    days: list[datetime.date] = []
    weeks: list[tuple[int, int]] = []
    keep: set[str] = set()
    for b in daily:  # newest first, so the first file seen for a day or week is its newest
        day = datetime.date.fromisoformat(b["created_local"][:10])
        if day not in days and len(days) < DAILY_KEEP:
            days.append(day)
            keep.add(b["filename"])
        week = day.isocalendar()[:2]
        if week not in weeks and len(weeks) < WEEKLY_KEEP:
            weeks.append(week)
            keep.add(b["filename"])
    removed = [b["filename"] for b in daily if b["filename"] not in keep]
    for name in removed:
        (backups_dir() / name).unlink(missing_ok=True)
    return removed


def start_daily_backup():
    """On the first API request of each local day, start the daily backup beside the requests. True while it runs.

    Reading goes on meanwhile. A request that can change something waits for it (wait_for_daily_backup), so this backup
    always has the data as it was before the first change of the day (D-068)."""
    global _daily_thread
    running = _daily_thread is not None and _daily_thread.is_alive()
    if not running and state.DAILY_BACKUPS and _daily_checked != datetime.date.today():
        # Not a daemon: the program never ends in the middle of writing a backup.
        _daily_thread = threading.Thread(target=daily_backup, name="daily-backup")
        _daily_thread.start()
        return True
    return running


def wait_for_daily_backup():
    if _daily_thread is not None:
        _daily_thread.join()


def daily_backup():
    """Back up a database that has projects, once each local day. Never raises."""
    global _daily_checked
    today = datetime.date.today()
    if not state.DAILY_BACKUPS or _daily_checked == today:
        return None
    with _daily_lock:
        if _daily_checked == today:
            return None
        _daily_checked = today
        try:
            if any(b["kind"] == "daily" and b["created_local"][:10] == today.isoformat() for b in list_backups()):
                return None
            with db() as c:
                if not c.execute("SELECT 1 FROM projects LIMIT 1").fetchone():
                    return None
            name = backup("daily")
            removed = prune_daily()
            log.info("daily backup %s written, %d old daily backups pruned", name, len(removed))
            return name
        except (OSError, sqlite3.Error, ApiError):
            log.exception("daily backup failed")
            return None


def staging_dir():
    folder = state.DATA / "restore-staging"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def clear_staging():
    STAGING.clear()
    folder = state.DATA / "restore-staging"
    if folder.exists():
        for f in folder.iterdir():
            if f.is_file():
                f.unlink(missing_ok=True)


def backup_file(name):
    path = backups_dir() / name
    if not BACKUP_NAME.fullmatch(name) or path.is_symlink() or not path.is_file():
        fail("Backup not found", 404, field="filename")
    return path


def counts(c):
    found = {t: c.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("projects", "tasks", "milestones")}
    archived = c.execute("SELECT count(*) FROM projects WHERE archived_at IS NOT NULL").fetchone()[0]
    return {**found, "archived_projects": archived}


def stage(source, path):
    """Copy a backup to `path`, as a database. Returns (staged ZIP or None, the hashes of the files in it)."""
    if source.suffix != ".zip":
        shutil.copyfile(source, path)  # a closed backup file, not the live WAL database
        return None, set()
    packed = path.with_suffix(".zip")
    shutil.copyfile(source, packed)
    return packed, files.unpack(packed, path)


def put_back(live, rollback):
    """Copy the database of a rollback backup into the open live database."""
    path = staging_dir() / f"rollback-{uid()}.sqlite"
    try:
        stage(backups_dir() / rollback, path)
        with closing(sqlite3.connect(path)) as back:
            back.backup(live)
    finally:
        path.unlink(missing_ok=True)
        path.with_suffix(".zip").unlink(missing_ok=True)


def inspect_staged(path, packed=frozenset()):
    """Check a staged copy and bring an older one to the current schema. Raises ApiError when unusable."""
    latest = load_migrations()[-1].version
    try:
        with closing(sqlite3.connect(path)) as c:
            c.execute("PRAGMA journal_mode=DELETE")
            if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                fail("The backup is damaged: the integrity check failed")
            version = c.execute("PRAGMA user_version").fetchone()[0]
            if version > latest:
                fail(
                    f"The backup is from a newer Launch Control (database v{version}; this version supports v{latest})"
                )
            if version == 0:
                fail("The file is not a Launch Control database")
            if c.execute("PRAGMA foreign_key_check").fetchone() is not None:
                fail("The backup has broken references: the foreign key check failed")
    except sqlite3.DatabaseError:
        fail("The file is not a readable SQLite database")
    if version < latest:
        try:
            migrate(path=path, backup_first=False)
        except MigrationError as e:
            fail(f"The backup could not be upgraded to the current version: {e}")
    shas = files.wanted(path)
    with closing(sqlite3.connect(path)) as c:
        found = c.execute(
            "SELECT name, archived_at IS NOT NULL FROM projects ORDER BY archived_at IS NOT NULL, name LIMIT 20"
        )
        projects = [{"name": name, "archived": bool(archived)} for name, archived in found]
        return {
            "version": version,
            "upgraded_to": latest if version < latest else None,
            "counts": counts(c),
            "projects": projects,
            "files": len(shas),
            "missing_files": sum(s not in packed and files.read_blob(s) is None for s in shas),
        }
