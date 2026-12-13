"""Creators and the contacts with them (LC-12c, D-054).

The app never sends anything: a contact is a record of what the user did, with one creator at a time. A creator who
opted out is never suggested, and no new contact with them can be recorded."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services.budget import active, owner

Row = dict[str, Any]
POLICY = ("ai_policy", "policy_source", "policy_checked_date")
SEARCHED = ("name", "platform", "contact", "fit_note")
# Only the latest contact counts: a newer one replaces the follow-up day of the one before. The contacts are grouped once,
# not looked for again for each creator. With one max(), SQLite takes the other columns from the row that has it: the latest
# day, and of two on that day the one entered last. Arguments: the user's day, and the project twice.
_CREATORS = (
    "SELECT cr.*,cr.rowid AS n,o.date AS last_contact,o.followup_date AS follow_up,CASE"
    " WHEN cr.opted_out THEN NULL"
    " WHEN o.id IS NULL THEN 'first_contact'"
    " WHEN o.followup_date<=? THEN 'follow_up' END AS suggestion"
    " FROM creators cr LEFT JOIN (SELECT id,creator_id,date,followup_date,max(date||printf('%019d',rowid))"
    " FROM outreach WHERE project_id=? AND archived_at IS NULL AND date IS NOT NULL GROUP BY creator_id) o"
    " ON o.creator_id=cr.id"
    " WHERE cr.project_id=? AND cr.archived_at IS NULL"
)
_OUTREACH = (
    "SELECT o.*,o.rowid AS n,cr.name AS creator_name"
    " FROM outreach o JOIN creators cr ON cr.project_id=o.project_id AND cr.id=o.creator_id"
    " WHERE o.project_id=? AND o.archived_at IS NULL AND cr.archived_at IS NULL"
)
# Drafts first, then the latest contact.
_NEWEST: list[tuple[str, type]] = [
    ("(date IS NOT NULL)", int),
    ("(-CAST(strftime('%s',coalesce(date,'1970-01-01')) AS INTEGER))", int),
    ("(-n)", int),
]


def _not_yet(day: str | None, today: datetime.date, field: str) -> None:
    if day and day > today.isoformat():
        fail("This day has not come yet", field=field)


# Creators -------------------------------------------------------------------


def _complete(c: sqlite3.Connection, p: str, creators: list[Row]) -> list[Row]:
    """Add to each creator the contacts with them."""
    ids = [x["id"] for x in creators]
    found: dict[str, list[Row]] = {i: [] for i in ids}
    order = ",".join(k for k, _ in _NEWEST)
    sql = f"SELECT * FROM ({_OUTREACH}) WHERE creator_id IN ({','.join('?' for _ in ids)}) ORDER BY {order}"
    for r in rows(c, sql, [p, *ids]):
        found[r["creator_id"]].append(r)
    return [{**x, "outreach": found[x["id"]]} for x in creators]


def list_creators(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    ai_policy: str | None,
    opted_out: bool | None,
    suggested: bool | None,
    follow_up_due: bool | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """Due follow-ups first, the oldest on top; then creators not contacted yet, then the others, and those who opted
    out last."""
    owner(c, p)
    where, args = ["1"], [today.isoformat(), p, p]
    if ai_policy:
        where.append("ai_policy=?")
        args.append(ai_policy)
    if opted_out is not None:
        where.append("opted_out" if opted_out else "NOT opted_out")
    if suggested is not None:
        where.append(f"suggestion IS {'NOT ' if suggested else ''}NULL")
    if follow_up_due is not None:
        where.append(f"suggestion IS {'' if follow_up_due else 'NOT '}'follow_up'")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="creators",
        columns="*",
        source=f"({_CREATORS})",
        where=" AND ".join(where),
        args=args,
        keys=[
            (
                "(CASE WHEN opted_out THEN 3 WHEN suggestion='follow_up' THEN 0"
                " WHEN suggestion='first_contact' THEN 1 ELSE 2 END)",
                int,
            ),
            ("(CASE WHEN suggestion='follow_up' THEN follow_up ELSE '' END)", str),
            ("n", int),
        ],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = _complete(c, p, out["items"])
    return out


def get_creator(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM ({_CREATORS}) WHERE id=?", (today.isoformat(), p, p, i))
    if not found:
        fail("Record not found", 404)
    return _complete(c, p, found)[0]


def _check_policy(row: Row) -> None:
    """A policy somebody relies on says where it was read and when. `unknown` may have neither."""
    if row["ai_policy"] == "unknown":
        return
    if not row["policy_source"]:
        fail("Enter where the AI policy is stated, or choose Unknown", field="policy_source")
    if not row["policy_checked_date"]:
        fail("Enter the day you read the AI policy", field="policy_checked_date")


def add_creator(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    _check_policy(b)
    _not_yet(b["policy_checked_date"], today, "policy_checked_date")
    i: str = uid()
    insert(c, "creators", {"id": i, "project_id": p, **b})
    return i


def edit_creator(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    owner(c, p)
    row = active(c, "creators", i, p, rev)
    d = {k: v for k, v in b.items() if v != row[k]}
    _check_policy({**row, **d})
    _not_yet(d.get("policy_checked_date"), today, "policy_checked_date")
    new: int = update(c, "creators", i, p, rev, d)
    changed = [k for k in POLICY if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "creator.policy", "creator", i, before=before, after=after)
    if "opted_out" in d:
        audit(c, p, "creator.opted_out" if d["opted_out"] else "creator.opt_out_removed", "creator", i)
    return new


def archive_creator(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """The contacts leave the lists with the creator; their rows do not change. Refused after an opt-out: without its
    record, the same person could be added and written to again."""
    owner(c, p)
    row = active(c, "creators", i, p, rev)
    if row["opted_out"]:
        fail("This creator opted out. The entry stays, so that nobody writes to them again by mistake", 409)
    new: int = update(c, "creators", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "creator.archived", "creator", i, name=row["name"])
    return new


# Outreach -------------------------------------------------------------------


def list_outreach(c: sqlite3.Connection, p: str, *, creator: str | None, cursor: str | None, limit: int) -> Row:
    """Drafts first, then the latest contact."""
    owner(c, p)
    return page(
        c,
        name="outreach",
        columns="*",
        source=f"({_OUTREACH})",
        where="creator_id=?" if creator else "1",
        args=[p, creator] if creator else [p],
        keys=_NEWEST,
        cursor=cursor,
        limit=limit,
    )


def get_outreach(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM ({_OUTREACH}) WHERE id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    return found[0]


def _check_contact(row: Row) -> None:
    if not row["date"]:
        for k, what in (("response", "A response"), ("followup_date", "A follow-up")):
            if row[k]:
                fail(f"{what} needs the day of the contact", field="date")
        if not row["message"]:
            fail("Enter the day of the contact, or a message to keep as a draft", field="date")
    elif row["followup_date"] and row["followup_date"] < row["date"]:
        fail("The follow-up is before the contact", field="followup_date")


def _check_opt_out(c: sqlite3.Connection, p: str, creator: str) -> None:
    if rows(c, "SELECT 1 FROM creators WHERE project_id=? AND id=? AND opted_out", (p, creator)):
        fail("This creator opted out: no new contact can be recorded", 409)


def add_outreach(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    creator = b["creator_id"]
    if not rows(c, "SELECT 1 FROM creators WHERE project_id=? AND id=? AND archived_at IS NULL", (p, creator)):
        fail("This creator does not exist in this project", code="invalid_reference", field="creator_id")
    _check_opt_out(c, p, creator)
    _not_yet(b["date"], today, "date")
    _check_contact(b)
    i: str = uid()
    insert(c, "outreach", {"id": i, "project_id": p, **b})
    return i


def edit_outreach(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    """After an opt-out, what happened before it can still be corrected, but a draft cannot become a contact."""
    get_outreach(c, p, i)  # one of an archived creator cannot be changed
    row = active(c, "outreach", i, p, rev)
    d = {k: v for k, v in b.items() if v != row[k]}
    if d.get("date") and not row["date"]:
        _check_opt_out(c, p, row["creator_id"])
    _not_yet(d.get("date"), today, "date")
    _check_contact({**row, **d})
    new: int = update(c, "outreach", i, p, rev, d)
    return new


def archive_outreach(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    get_outreach(c, p, i)
    row = active(c, "outreach", i, p, rev)
    new: int = update(c, "outreach", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "outreach.archived", "outreach", i, **{k: row[k] for k in ("creator_id", "date", "channel")})
    return new
