"""Tasks, milestones, assets and issues linked to another record, such as a risk, a decision or marketing content."""

import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.repository import rows, uid, utc_now

Links = dict[str, list[dict[str, Any]]]
# What a record can link to: the table, the request field with the ids, and what is shown of it. The relation has
# the same name.
_TABLES = {
    "task": ("tasks", "task_ids", "t.external_id,t.title,t.status"),
    "milestone": ("milestones", "milestone_ids", "t.external_id,t.title,t.status"),
    "asset": ("assets", "asset_ids", "t.name,t.rights_status"),
    "issue": ("issues", "issue_ids", "t.title,t.severity,t.status"),
}
_LINK = "from_type=? AND to_type=? AND relation=?"


def _linked(c: sqlite3.Connection, p: str, kind: str, ids: list[str], to: str) -> Links:
    out: Links = {i: [] for i in ids}
    table, _, columns = _TABLES[to]
    for t in rows(
        c,
        f"SELECT l.from_id,t.id,{columns} FROM entity_links l"
        f" JOIN {table} t ON t.project_id=l.project_id AND t.id=l.to_id"
        f" WHERE l.project_id=? AND {_LINK} AND l.archived_at IS NULL AND t.archived_at IS NULL"
        f" AND l.from_id IN ({','.join('?' for _ in ids)}) ORDER BY t.rowid",
        [p, kind, to, to, *ids],
    ):
        out[t.pop("from_id")].append(t)
    return out


def _set(c: sqlite3.Connection, p: str, kind: str, i: str, wanted: list[str], to: str) -> bool:
    table, field, _ = _TABLES[to]
    there = {t["id"] for t in _linked(c, p, kind, [i], to)[i]}
    for t in wanted:
        if not rows(c, f"SELECT 1 FROM {table} WHERE project_id=? AND id=? AND archived_at IS NULL", (p, t)):
            fail(f"A linked {to} does not exist in this project", code="invalid_reference", field=field)
    for t in there.difference(wanted):
        c.execute(
            "UPDATE entity_links SET archived_at=?,updated_at=CURRENT_TIMESTAMP,revision=revision+1"
            f" WHERE project_id=? AND from_id=? AND to_id=? AND {_LINK}",
            (utc_now(), p, i, t, kind, to, to),
        )
    for t in wanted:
        if t not in there:
            c.execute(
                "INSERT INTO entity_links (id,project_id,from_type,from_id,to_type,to_id,relation)"
                " VALUES (?,?,?,?,?,?,?)"
                " ON CONFLICT(project_id,from_type,from_id,to_type,to_id,relation) DO UPDATE"
                " SET archived_at=NULL,updated_at=CURRENT_TIMESTAMP,revision=revision+1",
                (uid(), p, kind, i, to, t, to),
            )
    return there != set(wanted)


def tasks(c: sqlite3.Connection, p: str, kind: str, ids: list[str]) -> Links:
    """The tasks linked to each of these records of one kind, in creation order. Archived tasks are not shown."""
    return _linked(c, p, kind, ids, "task")


def set_tasks(c: sqlite3.Connection, p: str, kind: str, i: str, wanted: list[str]) -> bool:
    """Make the linked tasks exactly these; return whether anything changed. A link to an archived task is not
    shown, so it is left alone."""
    return _set(c, p, kind, i, wanted, "task")


def milestones(c: sqlite3.Connection, p: str, kind: str, ids: list[str]) -> Links:
    """As tasks(), for milestones."""
    return _linked(c, p, kind, ids, "milestone")


def set_milestones(c: sqlite3.Connection, p: str, kind: str, i: str, wanted: list[str]) -> bool:
    """As set_tasks(), for milestones."""
    return _set(c, p, kind, i, wanted, "milestone")


def assets(c: sqlite3.Connection, p: str, kind: str, ids: list[str]) -> Links:
    """As tasks(), for assets."""
    return _linked(c, p, kind, ids, "asset")


def set_assets(c: sqlite3.Connection, p: str, kind: str, i: str, wanted: list[str]) -> bool:
    """As set_tasks(), for assets."""
    return _set(c, p, kind, i, wanted, "asset")


def issues(c: sqlite3.Connection, p: str, kind: str, ids: list[str]) -> Links:
    """As tasks(), for issues."""
    return _linked(c, p, kind, ids, "issue")


def set_issues(c: sqlite3.Connection, p: str, kind: str, i: str, wanted: list[str]) -> bool:
    """As set_tasks(), for issues."""
    return _set(c, p, kind, i, wanted, "issue")
