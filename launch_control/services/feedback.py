"""Feedback from players and others, reviewed by hand (LC-13c, D-057).

The original text is stored exactly as it was entered and is never edited. What the user makes of it is kept apart, in one
manual analysis per report. Suggestions by an AI stand beside it (analyses.py). Feedback text is data: the app never
acts on it."""

import datetime
import hashlib
import json
import sqlite3
import unicodedata
from typing import Any, get_args

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.schemas import FeedbackCategory
from launch_control.services import analyses, links
from launch_control.services.budget import active, owner

Row = dict[str, Any]
# The review of a report: its status is the analysis's disposition, the rest is the analysis's result.
BLANK: Row = {"categories": [], "sentiment": None, "severity": None, "proposed_action": None, "review_note": None}
# The audit log keeps every change of these. The texts can quote a person, so it does not keep them.
JUDGED = ("status", "categories", "sentiment", "severity")
# What leads to the person who wrote it, besides the text.
PERSONAL = ("source_id", "url", "author_label", "content_hash")
SEARCHED = (
    "original_text",
    "source",
    "source_id",
    "url",
    "author_label",
    "build",
    "language",
    "proposed_action",
    "review_note",
)
# The manual analysis is found by namespace and external id, which are unique: there is one for each report.
MANUAL = "manual"
_JOIN = (
    " LEFT JOIN analyses an ON an.project_id=f.project_id"
    f" AND an.source_namespace='{MANUAL}' AND an.external_id=f.id AND an.archived_at IS NULL"
)
_REVIEWED = ",".join(
    f"json_extract(an.result_json,'$.{k}') AS {k}" for k in ("sentiment", "severity", "proposed_action", "review_note")
)
_FEEDBACK = (
    "SELECT f.*,f.rowid AS n,f.received_at AS received_date,coalesce(an.disposition,'new') AS status,"
    f"an.result_json,{_REVIEWED} FROM feedback f{_JOIN} WHERE f.project_id=? AND f.archived_at IS NULL"
)
# Rated critical, and neither decided nor linked to an issue: the release gate checks issues, not feedback.
_LOOSE = (
    "(coalesce(severity,'')='critical' AND status NOT IN ('no_action','verified') AND NOT EXISTS"
    " (SELECT 1 FROM entity_links l"
    " JOIN issues i ON i.project_id=l.project_id AND i.id=l.to_id AND i.archived_at IS NULL"
    " WHERE l.project_id=x.project_id AND l.from_type='feedback' AND l.from_id=x.id AND l.to_type='issue'"
    " AND l.archived_at IS NULL))"
)


def text_hash(text: str) -> str:
    """The same for texts that differ only in capitals, spaces and line breaks."""
    same = " ".join(unicodedata.normalize("NFKC", text).casefold().split())
    return hashlib.sha256(same.encode("utf-8")).hexdigest()


def _marks(values: list[Any]) -> str:
    return ",".join("?" for _ in values)


def _complete(c: sqlite3.Connection, p: str, reports: list[Row]) -> list[Row]:
    """Add the review, the themes, the linked tasks and issues, and how many others have the same text."""
    ids = [x["id"] for x in reports]
    tasks, issues = links.tasks(c, p, "feedback", ids), links.issues(c, p, "feedback", ids)
    suggested = analyses.of_reports(c, p, ids)
    themes: dict[str, list[Row]] = {i: [] for i in ids}
    for t in rows(
        c,
        "SELECT ft.feedback_id,t.id,t.title FROM feedback_themes ft"
        " JOIN themes t ON t.project_id=ft.project_id AND t.id=ft.theme_id"
        f" WHERE ft.project_id=? AND t.archived_at IS NULL AND ft.feedback_id IN ({_marks(ids)}) ORDER BY t.rowid",
        [p, *ids],
    ):
        themes[t.pop("feedback_id")].append(t)
    hashes = sorted({x["content_hash"] for x in reports if x["content_hash"]})
    sql = (
        "SELECT content_hash,count(*) AS n FROM feedback WHERE project_id=? AND archived_at IS NULL"
        f" AND content_hash IN ({_marks(hashes)}) GROUP BY content_hash"
    )
    same = {r["content_hash"]: r["n"] - 1 for r in rows(c, sql, [p, *hashes])}
    return [
        {
            **x,
            **BLANK,
            **(json.loads(x["result_json"]) if x["result_json"] else {}),
            "text_removed": x["original_text"] == "",
            "same_text": same.get(x["content_hash"], 0),
            "themes": themes[x["id"]],
            "analyses": suggested[x["id"]],
            "tasks": tasks[x["id"]],
            "issues": issues[x["id"]],
        }
        for x in reports
    ]


def list_feedback(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    source: str | None,
    category: str | None,
    sentiment: str | None,
    status: str | None,
    theme: str | None,
    critical_unlinked: bool | None,
    cursor: str | None,
    limit: int,
) -> Row:
    """Reports that nobody reviewed first, then the latest; those without a day last."""
    owner(c, p)
    where, args = ["1"], [p]
    for column, value in (("source", source), ("sentiment", sentiment), ("status", status)):
        if value:
            where.append(f"{column}=?")
            args.append(value)
    if category:
        where.append("EXISTS (SELECT 1 FROM json_each(x.result_json,'$.categories') k WHERE k.value=?)")
        args.append(category)
    if theme:
        where.append(
            "EXISTS (SELECT 1 FROM feedback_themes ft JOIN themes t ON t.project_id=ft.project_id AND t.id=ft.theme_id"
            " WHERE ft.project_id=x.project_id AND ft.feedback_id=x.id AND ft.theme_id=? AND t.archived_at IS NULL)"
        )
        args.append(theme)
    if critical_unlinked is not None:
        where.append(_LOOSE if critical_unlinked else f"NOT {_LOOSE}")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="feedback",
        columns="*",
        source=f"({_FEEDBACK}) x",
        where=" AND ".join(where),
        args=args,
        keys=[
            ("(status<>'new')", int),
            ("(-CAST(strftime('%s',coalesce(received_date,'1800-01-01')) AS INTEGER))", int),
            ("(-n)", int),
        ],
        cursor=cursor,
        limit=limit,
        row="n",
    )
    out["items"] = _complete(c, p, out["items"])
    return out


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"{_FEEDBACK} AND f.id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    return _complete(c, p, found)[0]


def summary(c: sqlite3.Connection, p: str) -> Row:
    owner(c, p)
    total = rows(
        c,
        "SELECT count(*) AS reports,coalesce(sum(status='new'),0) AS unreviewed,"
        f"coalesce(sum({_LOOSE}),0) AS critical_unlinked FROM ({_FEEDBACK}) x",
        (p,),
    )[0]
    sources = rows(
        c,
        "SELECT source,count(*) AS count FROM feedback WHERE project_id=? AND archived_at IS NULL"
        " GROUP BY source ORDER BY count(*) DESC,min(rowid)",
        (p,),
    )
    return {**total, "sources": sources}


def _source(c: sqlite3.Connection, p: str, i: str, source: str) -> str:
    """The spelling that other reports already use, so that steam and Steam are one source."""
    sql = "SELECT DISTINCT source FROM feedback WHERE project_id=? AND id<>? AND archived_at IS NULL"
    known = [r["source"] for r in rows(c, sql, (p, i))]
    return next((k for k in known if k.casefold() == source.casefold()), source)


def _check_source_id(c: sqlite3.Connection, p: str, i: str, d: Row) -> None:
    if not d["source_id"]:
        return
    sql = "SELECT 1 FROM feedback WHERE project_id=? AND source=? AND source_id=? AND id<>?"
    if rows(c, sql, (p, d["source"], d["source_id"], i)):
        fail(f"This report is already recorded: {d['source']}, ID {d['source_id']}", field="source_id")


def _not_yet(day: str | None, today: datetime.date) -> None:
    if day and day > today.isoformat():
        fail("This day has not come yet", field="received_date")


def _check_same_text(c: sqlite3.Connection, p: str, d: Row) -> None:
    """Two different IDs in one source are two reports, whatever they say. Otherwise only the user can tell."""
    same = rows(
        c,
        "SELECT source,received_at FROM feedback WHERE project_id=? AND content_hash=? AND archived_at IS NULL"
        " AND NOT (source=? AND source_id IS NOT NULL AND ? IS NOT NULL) ORDER BY rowid",
        (p, d["content_hash"], d["source"], d["source_id"]),
    )
    if same:
        first = ", ".join(x for x in (same[0]["source"], same[0]["received_at"]) if x)
        more = f", and {len(same) - 1} more" if len(same) > 1 else ""
        fail(f"A report with the same text is already recorded ({first}{more})", 409, "same_text", "original_text")


def add(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    """The same ID in the same source is the same report, and is refused. The same text may be another person's, so
    the user decides."""
    owner(c, p)
    _not_yet(b["received_date"], today)
    i: str = uid()
    d = {k: v for k, v in b.items() if k not in ("same_text_ok", "received_date")}
    d["source"] = _source(c, p, i, d["source"])
    d["content_hash"] = text_hash(d["original_text"])
    _check_source_id(c, p, i, d)
    if not b["same_text_ok"]:
        _check_same_text(c, p, d)
    insert(c, "feedback", {"id": i, "project_id": p, "received_at": b["received_date"], **d})
    return i


def _set_review(c: sqlite3.Connection, p: str, i: str, old: Row, d: Row) -> None:
    """Store the changed parts d of a review, after checking the review as a whole."""
    new = {**old, **d}
    if new["status"] in ("proposed", "approved", "verified") and not new["proposed_action"]:
        fail("Enter the action that this status is about", field="proposed_action")
    if new["status"] == "verified" and not new["review_note"]:
        fail("Say how you checked that the action solved it, and in which build", field="review_note")
    result = json.dumps({k: new[k] for k in BLANK}, ensure_ascii=False, sort_keys=True)
    c.execute(
        "INSERT INTO analyses (id,project_id,source_namespace,external_id,feedback_id,provider,result_json,disposition)"
        " VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(project_id,source_namespace,external_id) DO UPDATE"
        " SET result_json=excluded.result_json,disposition=excluded.disposition,"
        "updated_at=CURRENT_TIMESTAMP,revision=revision+1",
        (uid(), p, MANUAL, i, i, MANUAL, result, new["status"]),
    )
    changed = [k for k in JUDGED if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (old, d))
        audit(c, p, "feedback.reviewed", "feedback", i, before=before, after=after)


def _set_themes(c: sqlite3.Connection, p: str, i: str, wanted: list[str]) -> bool:
    """Make the themes exactly these; return whether anything changed. Archived themes are left alone."""
    live = {r["id"] for r in rows(c, "SELECT id FROM themes WHERE project_id=? AND archived_at IS NULL", (p,))}
    if not live.issuperset(wanted):
        fail("A theme does not exist in this project", code="invalid_reference", field="theme_ids")
    sql = "SELECT theme_id FROM feedback_themes WHERE project_id=? AND feedback_id=?"
    there = {r["theme_id"] for r in rows(c, sql, (p, i))} & live
    for t in there.difference(wanted):
        c.execute("DELETE FROM feedback_themes WHERE project_id=? AND feedback_id=? AND theme_id=?", (p, i, t))
    for t in wanted:
        if t not in there:
            insert(c, "feedback_themes", {"project_id": p, "feedback_id": i, "theme_id": t})
    return there != set(wanted)


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    """Where a report came from, and what the user makes of it. The original text is not among the fields."""
    owner(c, p)
    active(c, "feedback", i, p, rev)
    old = get(c, p, i)
    if "source" in b:
        b["source"] = _source(c, p, i, b["source"])
    if "categories" in b:
        b["categories"] = [k for k in get_args(FeedbackCategory) if k in b["categories"]]
    d = {k: v for k, v in b.items() if k in old and v != old[k]}
    review = {k: d.pop(k) for k in ("status", *BLANK) if k in d}
    if d.keys() & {"source", "source_id"}:
        _check_source_id(c, p, i, {**old, **d})
    if "received_date" in d:
        _not_yet(d["received_date"], today)
        d["received_at"] = d.pop("received_date")
    if review:
        _set_review(c, p, i, old, review)
    linked = [
        "theme_ids" in b and _set_themes(c, p, i, b["theme_ids"]),
        "task_ids" in b and links.set_tasks(c, p, "feedback", i, b["task_ids"]),
        "issue_ids" in b and links.set_issues(c, p, "feedback", i, b["issue_ids"]),
    ]
    if b.get("analysis_id"):
        if not b.get("analysis_revision"):
            fail("Enter the revision of the suggestion", field="analysis_revision")
        analyses.decide(c, p, i, b["analysis_id"], b["analysis_revision"], "used")
    new: int = update(c, "feedback", i, p, rev, d, touch=bool(review) or any(linked))
    return new


def add_task(c: sqlite3.Connection, p: str, i: str, rev: int, title: str) -> str:
    """A task for the approved action, linked to the report it comes from. Only the user starts this."""
    owner(c, p)
    active(c, "feedback", i, p, rev)
    x = get(c, p, i)
    if x["status"] != "approved":
        fail("Approve the action before you make a task of it", 409)
    t: str = uid()
    insert(c, "tasks", {"id": t, "project_id": p, "title": title, "description": x["proposed_action"]})
    links.set_tasks(c, p, "feedback", i, [*(old["id"] for old in x["tasks"]), t])
    update(c, "feedback", i, p, rev, {}, touch=True)
    return t


def remove_text(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """For privacy (spec §6): the text and what leads to its author go for good. The report stays counted, with its
    review, themes and links. Suggestions by an AI quote the text, so they go with it."""
    owner(c, p)
    row = active(c, "feedback", i, p, rev)
    if not row["original_text"]:
        fail("The text of this report was already removed", 409)
    new: int = update(c, "feedback", i, p, rev, {"original_text": "", **dict.fromkeys(PERSONAL)})
    audit(c, p, "feedback.text_removed", "feedback", i, ai_answers_deleted=analyses.delete(c, p, i))
    return new


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """For an entry made by mistake. Its source ID is given back, so that the report can be entered again."""
    owner(c, p)
    row = active(c, "feedback", i, p, rev)
    new: int = update(c, "feedback", i, p, rev, {"archived_at": utc_now(), "source_id": None})
    audit(c, p, "feedback.archived", "feedback", i, source=row["source"], source_id=row["source_id"])
    return new


# Themes ---------------------------------------------------------------------

# Counted once for all themes: the junction is not indexed by theme.
_THEMES = (
    "SELECT t.*,t.rowid AS n,coalesce(k.reports,0) AS reports FROM themes t LEFT JOIN"
    " (SELECT ft.theme_id,count(*) AS reports FROM feedback_themes ft JOIN feedback f"
    " ON f.project_id=ft.project_id AND f.id=ft.feedback_id AND f.archived_at IS NULL"
    " WHERE ft.project_id=? GROUP BY ft.theme_id) k ON k.theme_id=t.id"
    " WHERE t.project_id=? AND t.archived_at IS NULL"
)


def _mix(reports: list[Row]) -> Row:
    """What a theme is based on: the days, the sources and the sentiments of its reports."""
    days = [r["received_at"] for r in reports if r["received_at"]]
    sources: dict[str, int] = {}
    sentiments = dict.fromkeys(("positive", "mixed", "negative", "unknown"), 0)
    for r in reports:
        sources[r["source"]] = sources.get(r["source"], 0) + 1
        sentiments[r["sentiment"] or "unknown"] += 1
    return {
        "first_day": min(days, default=None),
        "last_day": max(days, default=None),
        "undated": len(reports) - len(days),
        "sources": [{"source": s, "count": n} for s, n in sorted(sources.items(), key=lambda s: (-s[1], s[0]))],
        "sentiments": sentiments,
    }


def list_themes(c: sqlite3.Connection, p: str, *, cursor: str | None, limit: int) -> Row:
    """Themes with the most reports first, each with what it is based on and the number of all reports."""
    owner(c, p)
    out = page(
        c,
        name="themes",
        columns="*",
        source=f"({_THEMES})",
        where="1",
        args=[p, p],
        keys=[("(-reports)", int), ("n", int)],
        cursor=cursor,
        limit=limit,
        row="n",
    )
    sample = c.execute("SELECT count(*) FROM feedback WHERE project_id=? AND archived_at IS NULL", (p,)).fetchone()[0]
    found: dict[str, list[Row]] = {t["id"]: [] for t in out["items"]}
    for r in rows(
        c,
        "SELECT ft.theme_id,f.source,f.received_at,json_extract(an.result_json,'$.sentiment') AS sentiment"
        " FROM feedback_themes ft JOIN feedback f ON f.project_id=ft.project_id AND f.id=ft.feedback_id"
        f" AND f.archived_at IS NULL{_JOIN} WHERE ft.project_id=? AND ft.theme_id IN ({_marks(list(found))})",
        [p, *found],
    ):
        found[r["theme_id"]].append(r)
    out["items"] = [{**t, "sample": sample, **_mix(found[t["id"]])} for t in out["items"]]
    return out


def _check_title(c: sqlite3.Connection, p: str, i: str, title: str) -> None:
    others = rows(c, "SELECT title FROM themes WHERE project_id=? AND id<>? AND archived_at IS NULL", (p, i))
    if title.casefold() in (t["title"].casefold() for t in others):
        fail("There is already a theme with this name", field="title")


def add_theme(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    i: str = uid()
    _check_title(c, p, i, b["title"])
    insert(c, "themes", {"id": i, "project_id": p, **b})
    return i


def edit_theme(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "themes", i, p, rev)
    d = {k: v for k, v in b.items() if v != row[k]}
    if "title" in d:
        _check_title(c, p, i, d["title"])
    new: int = update(c, "themes", i, p, rev, d)
    return new


def archive_theme(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Its reports stay; they only lose this theme."""
    owner(c, p)
    row = active(c, "themes", i, p, rev)
    new: int = update(c, "themes", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "theme.archived", "theme", i, title=row["title"])
    return new
