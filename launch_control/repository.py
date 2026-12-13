"""Database access: connections, the restore gate, and generic row helpers (repository layer)."""

import sqlite3, json, uuid, datetime, threading
from contextlib import contextmanager


from launch_control.errors import fail
from launch_control import state


def uid():
    return str(uuid.uuid4())


class DatabaseGate:
    """Request connections share the database; a restore needs it alone (GA-9).

    shared() is re-entrant per thread, so a request that opens a second connection (for example the
    pre-import backup) cannot deadlock against a waiting restore. exclusive() stops new requests,
    waits for open ones to finish, and gives up after `timeout` seconds."""

    def __init__(self):
        self.cv = threading.Condition()
        self.active = 0
        self.closed = False
        self.local = threading.local()

    @contextmanager
    def shared(self):
        depth = getattr(self.local, "depth", 0)
        if depth == 0:
            with self.cv:
                while self.closed:
                    self.cv.wait()
                self.active += 1
        self.local.depth = depth + 1
        try:
            yield
        finally:
            self.local.depth = depth
            if depth == 0:
                with self.cv:
                    self.active -= 1
                    self.cv.notify_all()

    @contextmanager
    def exclusive(self, timeout=30):
        with self.cv:
            if not self.cv.wait_for(lambda: not self.closed, timeout):
                fail("Another restore is in progress", 409)
            self.closed = True
            if not self.cv.wait_for(lambda: self.active == 0, timeout):
                self.closed = False
                self.cv.notify_all()
                fail("The database is busy; try the restore again", 409)
        try:
            yield
        finally:
            with self.cv:
                self.closed = False
                self.cv.notify_all()


GATE = DatabaseGate()


@contextmanager
def db():
    state.DATA.mkdir(parents=True, exist_ok=True)
    with GATE.shared():
        c = sqlite3.connect(state.DATA / "workspace.sqlite", timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA journal_mode=WAL")
        # Every change overwrites the old content in the file, so a text removed for privacy has no copy left (D-057).
        c.execute("PRAGMA secure_delete=ON")
        # 64 MB instead of SQLite's 2 MB, used only as far as a request needs it. Each request has a connection of its
        # own, and with less, a list of 50,000 reports reads the same pages from the file again and again (D-068).
        c.execute("PRAGMA cache_size=-65536")
        try:
            yield c
            c.commit()
        except:
            c.rollback()
            raise
        finally:
            c.close()


def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args)]


def insert(c, t, d):
    c.execute(f"INSERT INTO {t} ({','.join(d)}) VALUES ({','.join('?' for _ in d)})", tuple(d.values()))


def project(c, p):
    if not c.execute("SELECT 1 FROM projects WHERE id=? AND archived_at IS NULL", (p,)).fetchone():
        fail("Project not found", 404)


def write_tx(c):
    """Take the write lock before the first read, so rules are checked against the state that is written."""
    c.execute("BEGIN IMMEDIATE")


def utc_now():
    """UTC in the same form as SQLite CURRENT_TIMESTAMP, used for created_at and updated_at."""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def require(c, t, i, p):
    """404 unless record i exists in table t (and in project p, when given)."""
    sql = f"SELECT 1 FROM {t} WHERE id=?" + (" AND project_id=?" if p else "")
    if not c.execute(sql, [i] + ([p] if p else [])).fetchone():
        fail("Record not found", 404)


STALE = "This record was changed elsewhere. Reload and try again."


def current(c, t, i, p, rev):
    """The stored record: 404 if it is missing (or in another project), 409 if rev is stale."""
    sql = f"SELECT * FROM {t} WHERE id=?" + (" AND project_id=?" if p else "")
    r = c.execute(sql, [i] + ([p] if p else [])).fetchone()
    if not r:
        fail("Record not found", 404)
    if r["revision"] != rev:
        fail(STALE, 409)
    return dict(r)


def update(c, t, i, p, rev, d, touch=False):
    """Write only the columns in d, guarded by rev; return the new revision.

    With nothing to write the record is left as is, unless touch is set (a related row changed)."""
    if not d and not touch:
        return rev
    where = "id=? AND revision=?" + (" AND project_id=?" if p else "")
    args = [i, rev] + ([p] if p else [])
    sets = "".join(k + "=?," for k in d)
    sql = f"UPDATE {t} SET {sets}revision=revision+1,updated_at=CURRENT_TIMESTAMP WHERE {where}"
    if c.execute(sql, [*d.values(), *args]).rowcount != 1:
        fail(STALE, 409)
    return rev + 1


def audit(c, p, action, entity_type, entity_id, **detail):
    """Append an audit event (spec: audit events for sensitive changes; append-only)."""
    insert(
        c,
        "audit_events",
        dict(
            id=uid(),
            project_id=p,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail_json=json.dumps(detail, ensure_ascii=False, sort_keys=True),
        ),
    )
