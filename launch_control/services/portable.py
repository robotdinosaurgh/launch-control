"""The portable project file, format version 2 (LC-17, D-066): one project as a ZIP, to move it to another computer.

It holds manifest.json, data.json and blobs/<sha256>, and nothing else. Reading one trusts nothing in it: entry names are
compared with that exact list and never used as paths, reading stops at the size the manifest gives, and the rows go into
an empty database in memory first. That database has the schema version the file was made with, so an older file goes
through the same migrations as an older workspace, and a newer one is refused. What comes out is checked again
(portable_rules.py) before the first row is written.

An import only ever adds a project. It never changes, merges with or replaces one that is here."""

import datetime
import hashlib
import io
import json
import pathlib
import re
import shutil
import sqlite3
import zipfile
import zlib
from contextlib import closing
from typing import Any, NamedTuple

from launch_control import state
from launch_control.errors import ApiError, fail
from launch_control.logs import log
from launch_control.migrations import load_migrations
from launch_control.repository import audit, db, rows, uid, write_tx
from launch_control.services import attachments, backups, files
from launch_control.services.portable_rules import WITH_IDS, Invalid, Row, Tables, check
from launch_control.services.projects import export_filename, project_tables, read_project
from launch_control.services.tasks import graph
from launch_control.services.uploads import MAX_ARCHIVE

FORMAT, VERSION = "launch-control", 2
ENDING = ".launchcontrol.zip"
MANIFEST, DATA, BLOBS = "manifest.json", "data.json", "blobs/"
# Spec §7: 100 MB packed and 500 MB unpacked. One attached file is at most files.MAX_FILE.
MAX_TOTAL = 500_000_000
MAX_DATA, MAX_MANIFEST = 200_000_000, 10_000_000
MAX_ENTRIES = 50_000
NOT_OURS = "This is not a Launch Control project file"
DAMAGED = "The file is damaged or was changed: "
# A folder on this computer says who uses it, and means nothing on another one (spec 02).
_FOLDER = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\|\bfile:|(?<![^\s\"'(])(?:~[\\/]|/)", re.IGNORECASE)
_HOME = re.compile(r"[\\/](?:users|home)[\\/][^\\/]*[\\/]?\s*$", re.IGNORECASE)
UNRESOLVED = "(folder not exported)"


class Archive(NamedTuple):
    """A file that passed every check, with its rows as this version stores them."""

    project: Row
    tables: Tables
    blobs: dict[str, int]  # the attached files in it, by hash, with their sizes
    missing: list[str]  # the hashes of attached files that are not in it
    exported_at: str
    made_with: int  # the database version
    sha: str  # of the whole file


# Export ---------------------------------------------------------------------


def without_folder(hint: str | None) -> str | None:
    """Where an asset's file is, as another computer may know it: the name, without the folders on this one."""
    found = _FOLDER.search(hint or "")
    if hint is None or not found:
        return hint
    path = hint[found.start() :]
    names = [x for x in re.split(r"[\\/]", path.strip(" \"'()")) if x]
    name = "" if _HOME.search(path) or len(names) < 2 else names[-1]
    return " ".join(x for x in (hint[: found.start()].strip(), UNRESOLVED, name) if x)


def _dumps(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def export(p: str, with_files: bool) -> tuple[str, bytes, int, int]:
    """(file name, the file, attached files in it, attached files missing or left out). Read in one snapshot, and then
    checked exactly as an import checks it, so a file that this version gives out is one that it takes back."""
    with db() as c:
        c.execute("BEGIN")
        project, tables = read_project(c, p)
        database = c.execute("PRAGMA user_version").fetchone()[0]
    tables["assets"] = [{**a, "path_hint": without_folder(a["path_hint"])} for a in tables["assets"]]
    data = _dumps({"schema_version": VERSION, "database_version": database, "projects": [project], "tables": tables})
    if len(data) > MAX_DATA:
        fail("This project is too large for a project file. Use a backup to move it", 413)
    listed = [{"path": DATA, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}]
    missing, total = [], len(data)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(DATA, data)
        for sha in sorted({a["sha256"] for a in tables["attachments"]}):
            blob = files.read_blob(sha) if with_files else None
            if blob is None:
                missing.append(sha)
                continue
            total += len(blob)
            if total > MAX_TOTAL or out.tell() + len(blob) > MAX_ARCHIVE:
                fail("The attached files are too large for a project file. Leave them out, or use a backup", 413)
            z.writestr(BLOBS + sha, blob, zipfile.ZIP_STORED)  # pictures and PDFs are compressed already
            listed.append({"path": BLOBS + sha, "sha256": sha, "size": len(blob)})
        manifest = {
            "format": FORMAT,
            "version": VERSION,
            "exported_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "project_ids": [p],
            "files": listed,
            "includes_attachments": with_files,
            "missing_files": missing,
        }
        z.writestr(MANIFEST, json.dumps(manifest, indent=1))
    try:
        read(out)
    except ApiError as e:
        log.error("project %s: its project file would not be accepted by an import: %s", p, e.message)
        raise ApiError(
            500,
            f"No project file was made, because it could not be imported again. {e.message}. Correct that record, or "
            "use a backup to move your data",
        ) from None
    log.info("project %s exported as a project file, %d attached files, %d not in it", p, len(listed) - 1, len(missing))
    return (export_filename(project["name"], ENDING), out.getvalue(), len(listed) - 1, len(missing))


# Reading a file -------------------------------------------------------------


def _once(pairs: list[tuple[str, Any]]) -> Row:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError("a key appears twice")
    return found


def _constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


def _json(raw: bytes, what: str) -> Row:
    try:
        found = json.loads(raw.decode("utf-8"), object_pairs_hook=_once, parse_constant=_constant)
    except (ValueError, RecursionError):
        fail(f"{DAMAGED}{what} cannot be read")
    if not isinstance(found, dict):
        fail(f"{DAMAGED}{what} cannot be read")
    return found


def _bytes(z: zipfile.ZipFile, name: str, size: int, sha: str | None = None) -> bytes:
    """One entry of exactly `size` bytes. Nothing is read past that, so an entry cannot expand without limit."""
    with z.open(name) as f:
        data = f.read(size + 1)
    if len(data) != size or (sha is not None and hashlib.sha256(data).hexdigest() != sha):
        fail(DAMAGED + "an entry does not match its checksum")
    return data


def _manifest(z: zipfile.ZipFile) -> tuple[Row, dict[str, tuple[int, str]]]:
    """(manifest, {entry: (size, hash)}). The ZIP must hold exactly what the manifest lists."""
    infos = z.infolist()
    names = [x.filename for x in infos]
    if MANIFEST not in names:
        if "project.json" in {n.rsplit("/", 1)[-1] for n in names}:
            fail("This looks like a Phase I archive. Use Import Phase I ZIP for it")
        fail(NOT_OURS)
    if len(names) != len(set(names)) or len(names) > MAX_ENTRIES:
        fail(DAMAGED + "it has too many entries, or one of them twice")
    for x in infos:
        link = (x.external_attr >> 16) & 0o170000 == 0o120000
        if link or x.flag_bits & 1 or x.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            fail(DAMAGED + "it is not packed as Launch Control does it")
    size = z.getinfo(MANIFEST).file_size
    if size > MAX_MANIFEST:
        fail(DAMAGED + "its list of files is too long")
    m = _json(_bytes(z, MANIFEST, size), "its list of files")
    if m.get("format") == files.FORMAT:
        fail("This is a backup of a whole workspace, not a project file. Put it in the backups folder to restore it")
    if m.get("format") != FORMAT:
        fail(NOT_OURS)
    if type(m.get("version")) is int and m["version"] > VERSION:
        fail("This file is from a newer Launch Control. Update this one first")
    if m.get("version") != VERSION:
        fail("This version of the project file is not supported")
    try:
        listed: dict[str, tuple[int, str]] = {}
        for e in m["files"]:
            path, sha, size = e["path"], e["sha256"], e["size"]
            if not files.SHA.fullmatch(sha) or type(size) is not int or path in listed:
                raise ValueError
            if path != DATA and path != BLOBS + sha:
                fail(f"{DAMAGED}it has an entry that does not belong in it: {str(path)[:100]}")
            if not 0 <= size <= (MAX_DATA if path == DATA else files.MAX_FILE):
                fail(DAMAGED + "an entry in it is too large")
            listed[path] = (size, sha)
        datetime.datetime.strptime(m["exported_at"], "%Y-%m-%dT%H:%M:%SZ")
        if type(m["includes_attachments"]) is not bool or not all(files.SHA.fullmatch(s) for s in m["missing_files"]):
            raise ValueError
        if not isinstance(m["project_ids"], list):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        fail(DAMAGED + "its list of files is not valid")
    extra = sorted(set(names) - {*listed, MANIFEST})
    if extra:
        fail(f"{DAMAGED}it has an entry that does not belong in it: {extra[0][:100]}")
    if DATA not in listed or set(listed) - set(names):
        fail(DAMAGED + "a file on its list is not in it")
    if sum(size for size, _ in listed.values()) > MAX_TOTAL:
        fail(DAMAGED + "it is too large when unpacked")
    return m, listed


def _upgraded(data: Row) -> tuple[Row, Tables, int]:
    """The rows as this version stores them, through an empty database of the version the file was made with."""
    steps = load_migrations()
    made_with, projects, given = (data.get("database_version"), data.get("projects"), data.get("tables"))
    if type(made_with) is not int or made_with < 1 or data.get("schema_version") != VERSION:
        fail(DAMAGED + "it does not say which version made it")
    if made_with > len(steps):
        fail(
            f"This file is from a newer Launch Control (database v{made_with}; this version supports up to "
            f"v{len(steps)}). Update this one first"
        )
    if not isinstance(projects, list) or not isinstance(given, dict):
        fail(DAMAGED + "it has no project")
    if len(projects) != 1:
        fail("This file has several projects. This version reads files with one project")
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as c:
        c.row_factory = sqlite3.Row
        for step in steps[:made_with]:
            for sql in step.statements:
                c.execute(sql)
        c.execute("PRAGMA foreign_keys=OFF")  # checked as a whole below, whatever the order of the rows
        c.execute("BEGIN")
        tables = project_tables(c)
        if set(given) != set(tables):
            fail(DAMAGED + "its tables are not those of its version")
        for table, found in (("projects", projects), *given.items()):
            _insert_untrusted(c, table, found)
        p = projects[0]["id"]
        if not isinstance(p, str) or c.execute("PRAGMA foreign_key_check").fetchone() is not None:
            fail(DAMAGED + "a record refers to another one that is not in it")
        for step in steps[made_with:]:
            for sql in step.statements:
                c.execute(sql)
        project, out = read_project(c, p)
        for table, found in (("projects", [project]), *out.items()):
            for column in found[0] if found else ():
                # The pages read these with SQLite, which is stricter than Python.
                if column.endswith("_json") and column != "source_json":
                    if c.execute(f"SELECT 1 FROM {table} WHERE NOT json_valid({column})").fetchone():
                        fail(f"{DAMAGED}{table.replace('_', ' ')}: {column} cannot be read")
        try:
            check(project, out)
            graph(c, project["id"])
        except Invalid as e:
            fail(DAMAGED + str(e))
        except ApiError as e:
            fail(DAMAGED + e.message.lower())
    return project, out, made_with


def _insert_untrusted(c: sqlite3.Connection, table: str, found: Any) -> None:
    """`table` is a name from the schema, and so is every column once it was compared."""
    columns = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
    if not isinstance(found, list):
        fail(f"{DAMAGED}{table.replace('_', ' ')} is not a list")
    for r in found:
        if not isinstance(r, dict) or set(r) != set(columns):
            fail(f"{DAMAGED}{table.replace('_', ' ')} does not have the fields of its version")
        if not all(v is None or type(v) in (str, int, float) for v in r.values()):
            fail(f"{DAMAGED}{table.replace('_', ' ')} has a value of the wrong kind")
    try:
        _insert(c, table, columns, found)
    except (sqlite3.Error, OverflowError, UnicodeEncodeError):
        fail(f"{DAMAGED}{table.replace('_', ' ')} has a value that cannot be stored, or a record twice")


def _insert(c: sqlite3.Connection, table: str, columns: list[str], found: list[Row]) -> None:
    sql = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})"
    c.executemany(sql, ([r[k] for k in columns] for r in found))


def _is(data: bytes, mime: str) -> bool:
    """The content decides what a file is, as when it is attached."""
    return (attachments.kind(data) or ("text/plain" if attachments.is_text(data) else None)) == mime


def read(source: pathlib.Path | io.BytesIO) -> Archive:
    """Every check there is. Raises ApiError with the reason, and writes nothing."""
    try:
        if isinstance(source, pathlib.Path):
            sha = files.digest(source)
        else:
            sha = hashlib.sha256(source.getbuffer()).hexdigest()
        with zipfile.ZipFile(source) as z:
            m, listed = _manifest(z)
            size, checksum = listed.pop(DATA)
            project, tables, made_with = _upgraded(_json(_bytes(z, DATA, size, checksum), "its data"))
            if m["project_ids"] != [project["id"]]:
                fail(DAMAGED + "its list names another project")
            blobs = {s: n for n, s in listed.values()}
            used: dict[str, set[str]] = {}
            for a in tables["attachments"]:
                used.setdefault(a["sha256"], set()).add(a["mime"])
                if a["size_bytes"] != blobs.get(a["sha256"], a["size_bytes"]):
                    fail(DAMAGED + "an attached file does not have the size that its record says")
            if set(blobs) - set(used):
                fail(DAMAGED + "it has an attached file that no record refers to")
            for s, n in blobs.items():
                data = _bytes(z, BLOBS + s, n, s)
                if not all(_is(data, mime) for mime in used[s]):
                    fail(DAMAGED + "an attached file is not what its record says")
            missing = sorted(set(used) - set(blobs))
            if missing != sorted(m["missing_files"]):
                fail(DAMAGED + "it does not say which attached files are missing")
            return Archive(project, tables, blobs, missing, m["exported_at"], made_with, sha)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, ValueError, OSError, zlib.error) as e:
        if isinstance(e, OSError) and e.errno:
            raise  # a problem of this computer, not of the file
        fail("This file is not a readable ZIP")


# Import ---------------------------------------------------------------------


def _swap(value: Any, ids: dict[str, str]) -> Any:
    if isinstance(value, str):
        return ids.get(value, value)
    if isinstance(value, list):
        return [_swap(x, ids) for x in value]
    if isinstance(value, dict):
        return {ids.get(k, k): _swap(x, ids) for k, x in value.items()}
    return value


def with_new_ids(project: Row, tables: Tables) -> tuple[Row, Tables]:
    """The same project as a separate one: every ID is new, wherever it is named. Texts of the user are not touched."""
    ids = {r["id"]: uid() for found in ([project], *tables.values()) for r in found if "id" in r}

    def new(r: Row) -> Row:
        out = {}
        for k, v in r.items():
            if v is not None and (k == "id" or k.endswith("_id")):
                v = ids.get(v, v)
            elif v is not None and k in WITH_IDS:
                v = json.dumps(_swap(json.loads(v), ids), ensure_ascii=False)
            out[k] = v
        return out

    return new(project), {t: [new(r) for r in found] for t, found in tables.items()}


def _taken(c: sqlite3.Connection, a: Archive) -> bool:
    """Whether another project here already uses one of its IDs."""
    for table, found in a.tables.items():
        ids = [(r["id"],) for r in found if "id" in r]
        if ids:
            c.execute("CREATE TEMP TABLE IF NOT EXISTS incoming (id TEXT PRIMARY KEY)")
            c.execute("DELETE FROM incoming")
            c.executemany("INSERT INTO incoming VALUES (?)", ids)
            if c.execute(f"SELECT 1 FROM {table} t JOIN incoming i ON i.id=t.id LIMIT 1").fetchone():
                return True
    return False


def _plan(c: sqlite3.Connection, a: Archive) -> Row:
    """What an import would do now."""
    here = rows(c, "SELECT name,archived_at IS NOT NULL AS archived FROM projects WHERE id=?", (a.project["id"],))
    exists = {"name": here[0]["name"], "archived": bool(here[0]["archived"])} if here else None
    new_ids = bool(here) or _taken(c, a)
    lost = [s for s in a.missing if files.read_blob(s) is None]
    asked = json.dumps([a.sha, bool(here), new_ids])
    return {
        "name": a.project["name"],
        "archived": a.project["archived_at"] is not None,
        "exported_at": a.exported_at,
        "upgraded_from": a.made_with if a.made_with < len(load_migrations()) else None,
        "counts": {t: len(found) for t, found in a.tables.items() if found},
        "files": len(a.blobs),
        "missing_files": len(lost),
        "timer_running": any(
            s["duration_minutes"] is None and s["archived_at"] is None for s in a.tables["time_sessions"]
        ),
        "exists": exists,
        "new_ids": new_ids,
        "digest": hashlib.sha256(asked.encode()).hexdigest(),
    }


def add(c: sqlite3.Connection, project: Row, tables: Tables) -> None:
    """Write a project and its rows, as read() gives them, inside the caller's write transaction."""
    c.execute("PRAGMA defer_foreign_keys=ON")  # a record can come before the one it refers to
    for table, found in (("projects", [project]), *tables.items()):
        if found:
            _insert(c, table, list(found[0]), found)


def preview(source: pathlib.Path) -> Row:
    """Changes nothing."""
    a = read(source)
    with db() as c:
        return _plan(c, a)


def commit(source: pathlib.Path, digest: str, copy: bool, name: str | None) -> Row:
    """Add the project of a previewed file, all of it or nothing, after a backup. One that is here already is only
    imported as a separate copy, when the user asked for that."""
    a = read(source)
    if shutil.disk_usage(state.DATA).free < 3 * (sum(a.blobs.values()) + source.stat().st_size):
        fail("There is not enough free disk space for this import", 409)
    with db() as c:
        write_tx(c)
        plan = _plan(c, a)
        if plan["digest"] != digest:
            fail("The file or your projects changed since the check. Check the file again", 409)
        if plan["exists"] and not copy:
            fail("This project is here already. Import it as a separate copy, or keep the one you have", 409)
        project, tables = with_new_ids(a.project, a.tables) if plan["new_ids"] else (a.project, a.tables)
        if name is not None:
            project = {**project, "name": name}
        add(c, project, tables)
        p: str = project["id"]
        detail = {
            "digest": a.sha,
            "exported_at": a.exported_at,
            "copy_of": a.project["id"] if plan["new_ids"] else None,
        }
        audit(c, p, "project.file_imported", "project", p, **detail)
        # While this transaction holds the write lock, so the copy is exactly the state before the import.
        try:
            saved = backups.backup("pre-import")
        except (OSError, sqlite3.Error):
            log.exception("backup before import failed")
            raise ApiError(500, "The backup before import failed, so nothing was imported.") from None
        # Last, and before the rows count: a row never refers to a file that was not stored. If the rows then fail,
        # unused files stay behind, which does no harm.
        with zipfile.ZipFile(source) as z:
            for s, n in a.blobs.items():
                files.store(_bytes(z, BLOBS + s, n, s))
    log.info("project %s imported from a project file, backup %s", p, saved)
    return {"id": p, "archived": plan["archived"], "new_ids": plan["new_ids"], "backup": saved}
