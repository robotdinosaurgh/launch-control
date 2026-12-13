"""Playtest sessions (LC-13b, D-056).

What was observed and what the tester reported are separate, in every view and in the report. Every figure comes with
the number of sessions it is based on, and something nobody noted is never counted as a no."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import links
from launch_control.services.budget import active, owner
from launch_control.services.redaction import Redactor

Row = dict[str, Any]
# What a session brings. Without a day it is only planned, so it has none of these.
RESULTS = ("observed", "reported", "duration_minutes", "replay", "rating")
SEARCHED = ("build", "tester_code", "consent_note", "hypothesis", "observed", "reported")
_HELD = "project_id=? AND archived_at IS NULL AND session_date IS NOT NULL"


def _complete(c: sqlite3.Connection, p: str, playtests: list[Row]) -> list[Row]:
    issues = links.issues(c, p, "playtest", [x["id"] for x in playtests])
    return [{**x, "issues": issues[x["id"]]} for x in playtests]


def list_playtests(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    build: str | None,
    planned: bool | None,
    consent: bool | None,
    cursor: str | None,
    limit: int,
) -> Row:
    """Planned sessions first, then the latest."""
    owner(c, p)
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if build:
        where.append("build=?")
        args.append(build)
    if planned is not None:
        where.append(f"session_date IS {'' if planned else 'NOT '}NULL")
    if consent is not None:
        where.append(f"consent_note IS {'NOT ' if consent else ''}NULL")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="playtests",
        columns="*",
        source="playtests",
        where=" AND ".join(where),
        args=args,
        keys=[
            ("(session_date IS NOT NULL)", int),
            ("(-CAST(strftime('%s',coalesce(session_date,'1970-01-01')) AS INTEGER))", int),
            ("(-rowid)", int),
        ],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = _complete(c, p, out["items"])
    return out


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, "SELECT * FROM playtests WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return _complete(c, p, found)[0]


def _figures(sessions: list[Row]) -> Row:
    """The numbers of these sessions, each with how many sessions it is based on."""
    times = [x["duration_minutes"] for x in sessions if x["duration_minutes"] is not None]
    replays = [x["replay"] for x in sessions if x["replay"] is not None]
    ratings = [x["rating"] for x in sessions if x["rating"] is not None]
    return {
        "sessions": len(sessions),
        "testers": len({x["tester_code"].lower() for x in sessions}),
        "minutes": sum(times),
        "timed": len(times),
        "replayed": sum(replays),
        "replay_noted": len(replays),
        "ratings": [ratings.count(n) for n in range(1, 6)],
        "rated": len(ratings),
    }


def _held(c: sqlite3.Connection, p: str, build: str | None, columns: str) -> list[Row]:
    """The sessions that took place, the oldest first."""
    sql = f"SELECT {columns} FROM playtests WHERE {_HELD}{' AND build=?' if build else ''} ORDER BY session_date,rowid"
    return rows(c, sql, [p, build] if build else [p])


def summary(c: sqlite3.Connection, p: str, build: str | None) -> Row:
    """The sample size and the figures of the sessions that took place, for one build or for all."""
    owner(c, p)
    held = _held(c, p, build, "tester_code,consent_note,duration_minutes,replay,rating")
    builds = rows(
        c,
        "SELECT build FROM playtests WHERE project_id=? AND archived_at IS NULL AND build IS NOT NULL"
        " GROUP BY build ORDER BY max(coalesce(session_date,'9999')) DESC,max(rowid) DESC",
        (p,),
    )
    return {
        **_figures(held),
        "without_consent": sum(x["consent_note"] is None for x in held),
        "builds": [r["build"] for r in builds],
    }


def _check(row: Row) -> None:
    """The rules for a whole session, as it will be stored."""
    if row["session_date"]:
        if not row["tester_code"]:
            fail(
                "Enter a code for the tester, such as T-07, so that different testers can be counted",
                field="tester_code",
            )
        return
    if any(row[k] is not None for k in RESULTS):
        fail("Results need the day of the session", field="session_date")
    if not row["hypothesis"]:
        fail("Enter the day of the session, or what you want to find out to plan one", field="session_date")


def _not_yet(day: str | None, today: datetime.date) -> None:
    if day and day > today.isoformat():
        fail("This day has not come yet. Leave it blank while the session is planned", field="session_date")


def add(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    d = {k: v for k, v in b.items() if k != "issue_ids"}
    _check(d)
    _not_yet(d["session_date"], today)
    i: str = uid()
    insert(c, "playtests", {"id": i, "project_id": p, **d})
    links.set_issues(c, p, "playtest", i, b["issue_ids"])
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    owner(c, p)
    row = active(c, "playtests", i, p, rev)
    d = {k: v for k, v in b.items() if k != "issue_ids" and v != row[k]}
    _check({**row, **d})
    _not_yet(d.get("session_date"), today)
    linked = "issue_ids" in b and links.set_issues(c, p, "playtest", i, b["issue_ids"])
    new: int = update(c, "playtests", i, p, rev, d, touch=linked)
    if "consent_note" in d:
        # Only whether there is one: the note can name a person, and the audit log is never cleared.
        before, after = row["consent_note"] is not None, d["consent_note"] is not None
        audit(c, p, "playtest.consent_changed", "playtest", i, before=before, after=after)
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    owner(c, p)
    row = active(c, "playtests", i, p, rev)
    new: int = update(c, "playtests", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "playtest.archived", "playtest", i, **{k: row[k] for k in ("session_date", "build", "tester_code")})
    return new


# The redacted report --------------------------------------------------------


def _many(n: int, one: str) -> str:
    return f"{n} {one}{'' if n == 1 else 's'}"


def _block(text: str | None) -> list[str]:
    """Indented, so that no line of a text can pass for a part of the report."""
    return [f"    {line}".rstrip() for line in text.splitlines()] if text else ["    Nothing noted"]


def report(c: sqlite3.Connection, p: str, build: str | None, words: list[str]) -> Row:
    """Plain text to share. Only sessions with a consent note are in it, and it says how many are not. Nothing is
    stored: the words are often names."""
    project = owner(c, p)
    held = _held(c, p, build, "*")
    shown = _complete(c, p, [x for x in held if x["consent_note"]])
    if not shown:
        fail("There is no session with a consent note to report on", 409)
    testers: dict[str, str] = {}
    for x in shown:
        testers.setdefault(x["tester_code"].lower(), f"Tester {len(testers) + 1}")
    # Archived sessions too: their testers can still be mentioned in another one.
    used = rows(c, "SELECT DISTINCT lower(tester_code) AS code FROM playtests WHERE project_id=?", (p,))
    codes = {r["code"]: testers.get(r["code"]) for r in used if r["code"]}
    clean = Redactor(words, codes)
    f = _figures(shown)
    months = sorted({x["session_date"][:7] for x in shown})
    left_out = len(held) - len(shown)
    out = [
        f"Playtest report: {clean(project['name'])}",
        "",
        f"Build: {clean(build) if build else 'all'}",
        f"Months: {months[0] if len(months) == 1 else f'{months[0]} to {months[-1]}'}",
        f"Sample: {_many(f['sessions'], 'session')} with {_many(f['testers'], 'tester')}",
    ]
    if left_out:
        out.append(f"Left out: {_many(left_out, 'session')} without a consent note")
    if f["timed"]:
        out.append(f"Time played: {_many(f['minutes'], 'minute')} (noted in {f['timed']} of {f['sessions']} sessions)")
    if f["replay_noted"]:
        noted = f"(noted in {f['replay_noted']} of {f['sessions']} sessions)"
        out.append(f"Observed, played again unasked: {f['replayed']} of {f['replay_noted']} {noted}")
    if f["rated"]:
        each = ", ".join(f"{value} from {_many(n, 'session')}" for value, n in enumerate(f["ratings"], 1) if n)
        out.append(f"Reported, rating from 1 to 5: {each} (noted in {f['rated']} of {f['sessions']} sessions)")
    out += [
        "",
        "Observed is what the person who ran the session saw. Reported is what the tester said.",
        "The sample is the people who were asked to play. It does not show how common something is among all players.",
    ]
    for n, x in enumerate(shown, 1):
        about = [testers[x["tester_code"].lower()], x["session_date"][:7]]
        if x["build"]:
            about.append(f"build {clean(x['build'])}")
        if x["duration_minutes"] is not None:
            about.append(_many(x["duration_minutes"], "minute"))
        out += ["", f"Session {n}: {', '.join(about)}"]
        if x["hypothesis"]:
            out += ["  To find out", *_block(clean(x["hypothesis"]))]
        out += ["  Observed", *_block(clean(x["observed"]))]
        if x["replay"] is not None:
            out.append(f"    Played again unasked: {'yes' if x['replay'] else 'no'}")
        out += ["  Reported by the tester", *_block(clean(x["reported"]))]
        if x["rating"] is not None:
            out.append(f"    Rating: {x['rating']} of 5")
        if x["issues"]:
            out.append("  Linked issues")
            out += [
                f"    {clean(issue['title'])} ({issue['severity']}, {issue['status'].replace('_', ' ')})"
                for issue in x["issues"]
            ]
    return {
        "filename": f"playtest-report-{datetime.date.today():%Y%m%d}.txt",
        "text": "\n".join(out) + "\n",
        "sessions": f["sessions"],
        "testers": f["testers"],
        "left_out": left_out,
        "removed": clean.removed,
        "not_found": clean.not_found(),
    }
