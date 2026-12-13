"""Forward-only numbered SQL migrations keyed on PRAGMA user_version."""

import sqlite3, re, datetime, pathlib
from contextlib import closing


from launch_control.repository import uid
from launch_control.services import files
from launch_control import state


# Migrations -----------------------------------------------------------------
# Forward-only numbered SQL files in migrations/ (NNNN_name.sql), keyed on PRAGMA user_version.
# Released files are immutable (hashes pinned in tests/test_migrations.py). All pending steps run
# in one transaction after a verified backup of an existing database; a newer database is refused.

MIGRATIONS = state.ROOT / "migrations"


_MIGRATION_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


_LEADING_COMMENTS = re.compile(r"^(?:\s+|--[^\n]*(?:\n|$)|/\*.*?\*/)*", re.S)


_TRANSACTION_WORDS = {"BEGIN", "COMMIT", "END", "ROLLBACK", "SAVEPOINT", "RELEASE", "VACUUM"}


class MigrationError(RuntimeError):
    pass


class Migration:
    def __init__(self, version, path, statements):
        self.version, self.path, self.statements = version, path, statements


def split_sql(sql, name):
    """Split a script into complete statements (quotes, comments and trigger bodies respected)."""
    statements, start = [], 0
    for i, ch in enumerate(sql):
        if ch == ";" and sqlite3.complete_statement(sql[start : i + 1]):
            statements.append(sql[start : i + 1])
            start = i + 1
    if _LEADING_COMMENTS.sub("", sql[start:]):
        raise MigrationError(f"{name}: incomplete SQL statement at the end of the file")
    result = []
    for stmt in statements:
        body = _LEADING_COMMENTS.sub("", stmt)
        if body.strip() in ("", ";"):
            continue
        word = re.sub(r"[^A-Za-z].*", "", body, flags=re.DOTALL).upper()
        if word in _TRANSACTION_WORDS:
            raise MigrationError(f"{name}: {word} is not allowed; the runner manages transactions")
        result.append(stmt)
    if not result:
        raise MigrationError(f"{name}: contains no SQL statements")
    return result


def load_migrations(folder=None):
    folder = pathlib.Path(folder or MIGRATIONS)
    if not folder.is_dir():
        raise MigrationError(f"Migrations folder not found: {folder.name}")
    found = {}
    for path in sorted(folder.glob("*.sql")):
        m = _MIGRATION_NAME.match(path.name)
        if not m:
            raise MigrationError(f"{path.name}: migration files must be named NNNN_name.sql")
        version = int(m.group(1))
        if version in found:
            raise MigrationError(f"{path.name}: duplicate migration number {version:04d}")
        found[version] = Migration(version, path, split_sql(path.read_text(encoding="utf-8"), path.name))
    if not found or sorted(found) != list(range(1, len(found) + 1)):
        raise MigrationError("Migration numbers must start at 0001 and have no gaps")
    return [found[v] for v in sorted(found)]


def pre_migration_backup(c, current, target):
    """SQLite backup-API copy of the live database, verified before any migration runs."""
    dest = None
    try:
        folder = state.DATA / "backups"
        folder.mkdir(exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = folder / f"pre-migration-v{current}-to-v{target}-{stamp}-{uid()[:8]}.sqlite"
        with closing(sqlite3.connect(dest)) as out:
            c.backup(out)
        with closing(sqlite3.connect(dest)) as check:
            ok = check.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            ok = ok and check.execute("PRAGMA user_version").fetchone()[0] == current
        if not ok:
            raise MigrationError("verification failed")
        return files.finish_backup(dest, dest)  # with the attached files the database refers to
    except (OSError, sqlite3.Error, MigrationError) as e:
        if dest is not None:
            dest.unlink(missing_ok=True)
        raise MigrationError(f"Pre-migration backup failed ({e}); the database was not changed.") from None


def migrate(migrations_dir=None, path=None, backup_first=True):
    """Bring a database (default DATA/workspace.sqlite) to the latest version. Returns {"from", "to", "backup"}.

    backup_first=False is only for a disposable copy, such as a restore staging file (GA-9)."""
    steps = load_migrations(migrations_dir)
    latest = steps[-1].version
    state.DATA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path or state.DATA / "workspace.sqlite", timeout=10, isolation_level=None)) as c:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        current = c.execute("PRAGMA user_version").fetchone()[0]
        if current > latest:
            raise RuntimeError(
                f"Unsupported database version: the database is v{current}, this Launch Control supports up to "
                f"v{latest}. Use a newer Launch Control; the database was not changed."
            )
        if current == latest:
            return {"from": current, "to": latest, "backup": None}
        if current == 0 and c.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
            raise MigrationError("workspace.sqlite is not a Launch Control database (it has tables but no version).")
        saved = pre_migration_backup(c, current, latest) if current > 0 and backup_first else None
        step = None
        try:
            c.execute("BEGIN IMMEDIATE")
            for step in steps[current:]:
                for stmt in step.statements:
                    c.execute(stmt)
            step = None
            if c.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise MigrationError("foreign key check failed after migrating")
            c.execute(f"PRAGMA user_version={latest:d}")
            c.execute("COMMIT")
        except (sqlite3.Error, MigrationError) as e:
            if c.in_transaction:
                c.execute("ROLLBACK")
            where = f" in {step.path.name}" if step else ""
            kept = f" Backup: {saved}." if saved else ""
            raise MigrationError(
                f"Migration from v{current} to v{latest} failed{where}: {e}. The database was not changed.{kept}"
            ) from None
    return {"from": current, "to": latest, "backup": saved}
