"""Campaigns, content and its posts (LC-12a, D-052).

One piece of content has a post for each place it is published. A post records what the user plans and does: the app
never posts anything, opens no address and reads no results. Whether a post is overdue is worked out when read."""

import datetime
import json
import sqlite3
import zoneinfo
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.services import links
from launch_control.services.budget import active, owner
from launch_control.services.events import to_local, to_utc, zones

Row = dict[str, Any]
WHEN = ("scheduled_date", "scheduled_local", "timezone", "scheduled_fold")
COUNTS = ("views", "likes", "comments", "shares", "clicks")
RESULTS = ("results_date", *COUNTS, "results_note")
SEARCHED = ("title", "concept", "campaign_title", "platforms")
_OVER = "status IN ('finished','canceled')"


def posts(today: str = "?", now: str = "?", project: str = "?") -> str:
    """The SQL for a project's posts with their state. The arguments are placeholders, for the user's day, the time
    now in UTC and the project. A planned day is over when the next one starts, on the user's clock; a planned time
    when it has passed."""
    return (
        "SELECT po.*,po.rowid AS n,ct.title AS content_title,CASE"
        " WHEN po.published_at IS NOT NULL THEN 'published'"
        " WHEN ct.status='canceled' THEN 'canceled'"
        " WHEN po.scheduled_at IS NULL THEN 'unscheduled'"
        f" WHEN po.scheduled_at<CASE WHEN po.timezone IS NULL THEN {today} ELSE {now} END THEN 'overdue'"
        " ELSE 'scheduled' END AS state"
        " FROM posts po JOIN content_items ct ON ct.project_id=po.project_id AND ct.id=po.content_id"
        f" WHERE po.project_id={project} AND po.archived_at IS NULL AND ct.archived_at IS NULL"
    )


_POSTS = posts()
# Content and posts are grouped once, not looked for again for each campaign (D-068). Arguments: the project three times.
_CAMPAIGNS = (
    "SELECT ca.*,ca.rowid AS n,coalesce(k.content,0) AS content,coalesce(s.posts,0) AS posts,"
    "coalesce(s.published,0) AS published FROM campaigns ca"
    " LEFT JOIN (SELECT campaign_id,count(*) AS content FROM content_items WHERE project_id=?"
    " AND archived_at IS NULL GROUP BY campaign_id) k ON k.campaign_id=ca.id"
    " LEFT JOIN (SELECT ct.campaign_id,count(*) AS posts,count(po.published_at) AS published"
    " FROM posts po JOIN content_items ct ON ct.project_id=po.project_id AND ct.id=po.content_id"
    " WHERE po.project_id=? AND po.archived_at IS NULL AND ct.archived_at IS NULL GROUP BY ct.campaign_id) s"
    " ON s.campaign_id=ca.id"
    " WHERE ca.project_id=? AND ca.archived_at IS NULL"
)
# As for campaigns. Arguments: the project twice.
_CONTENT = (
    "SELECT ct.*,ct.rowid AS n,ca.title AS campaign_title,ca.status AS campaign_status,pl.platforms"
    " FROM content_items ct LEFT JOIN campaigns ca ON ca.project_id=ct.project_id AND ca.id=ct.campaign_id"
    " LEFT JOIN (SELECT content_id,group_concat(platform,' ') AS platforms FROM posts WHERE project_id=?"
    " AND archived_at IS NULL GROUP BY content_id) pl ON pl.content_id=ct.id"
    " WHERE ct.project_id=? AND ct.archived_at IS NULL"
)


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _post_args(p: str, today: datetime.date) -> list[Any]:
    return [today.isoformat(), now(), p]


def _found(c: sqlite3.Connection, q: str, fields: tuple[str, ...]) -> str:
    wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
    c.create_function("lc_found", -1, lambda *values: any(wanted in v.casefold() for v in values if v))
    return f"lc_found({','.join(fields)})"


# Campaigns ------------------------------------------------------------------


def list_campaigns(
    c: sqlite3.Connection, p: str, *, q: str | None, is_open: bool | None, cursor: str | None, limit: int
) -> Row:
    """Planned and active campaigns, which are open, first; then by start, those without a start day last."""
    owner(c, p)
    where = [_found(c, q, ("title", "objective"))] if q else ["1"]
    if is_open is not None:
        where.append(f"NOT ({_OVER})" if is_open else _OVER)
    return page(
        c,
        name="campaigns",
        columns="*",
        source=f"({_CAMPAIGNS})",
        where=" AND ".join(where),
        args=[p, p, p],
        keys=[(f"({_OVER})", int), ("coalesce(start_date,'9999')", str), ("n", int)],
        cursor=cursor,
        limit=limit,
    )


def get_campaign(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM ({_CAMPAIGNS}) WHERE id=?", (p, p, p, i))
    if not found:
        fail("Record not found", 404)
    return found[0]


def _check_dates(b: Row) -> None:
    if b["start_date"] and b["end_date"] and b["end_date"] < b["start_date"]:
        fail("The campaign ends before it starts", field="end_date")


def add_campaign(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    _check_dates(b)
    i: str = uid()
    insert(c, "campaigns", {"id": i, "project_id": p, **b})
    return i


def edit_campaign(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "campaigns", i, p, rev)
    _check_dates({**row, **b})
    new: int = update(c, "campaigns", i, p, rev, {k: v for k, v in b.items() if v != row[k]})
    return new


def archive_campaign(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Refused while content belongs to it, so that no content silently loses its campaign."""
    owner(c, p)
    row = active(c, "campaigns", i, p, rev)
    n = get_campaign(c, p, i)["content"]
    if n:
        what = "one piece" if n == 1 else f"{n} pieces"
        fail(f"This campaign still has {what} of content. Move it to another campaign or archive it first", 409)
    new: int = update(c, "campaigns", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "campaign.archived", "campaign", i, title=row["title"], status=row["status"])
    return new


# Content --------------------------------------------------------------------


def _complete(c: sqlite3.Connection, p: str, content: list[Row], today: datetime.date) -> list[Row]:
    """Add to each piece of content its campaign, linked assets and posts."""
    ids = [x["id"] for x in content]
    assets = links.assets(c, p, "content", ids)
    posts: dict[str, list[Row]] = {i: [] for i in ids}
    for r in rows(
        c,
        f"SELECT * FROM ({_POSTS}) WHERE content_id IN ({','.join('?' for _ in ids)}) ORDER BY n",
        [*_post_args(p, today), *ids],
    ):
        posts[r["content_id"]].append(post_view(r))
    return [
        {
            **x,
            "campaign": x["campaign_id"]
            and {"id": x["campaign_id"], "title": x["campaign_title"], "status": x["campaign_status"]},
            "assets": assets[x["id"]],
            "posts": posts[x["id"]],
        }
        for x in content
    ]


def list_content(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    campaign: str | None,
    status: str | None,
    overdue: bool | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """The newest content first, and canceled content last."""
    owner(c, p)
    where, args = ["1"], [p, p]
    if campaign:
        where.append("campaign_id=?")
        args.append(campaign)
    if status:
        where.append("status=?")
        args.append(status)
    if overdue is not None:
        where.append(
            f"id {'' if overdue else 'NOT '}IN (SELECT content_id FROM ({_POSTS}) WHERE state='overdue')",
        )
        args += _post_args(p, today)
    if q:
        where.append(_found(c, q, SEARCHED))
    out = page(
        c,
        name="content",
        columns="*",
        source=f"({_CONTENT})",
        where=" AND ".join(where),
        args=args,
        keys=[("(status='canceled')", int), ("(-n)", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = _complete(c, p, out["items"], today)
    return out


def get_content(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM ({_CONTENT}) WHERE id=?", (p, p, i))
    if not found:
        fail("Record not found", 404)
    return _complete(c, p, found, today)[0]


def _check_campaign(c: sqlite3.Connection, p: str, i: str | None) -> None:
    if i and not rows(c, "SELECT 1 FROM campaigns WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i)):
        fail("This campaign does not exist in this project", code="invalid_reference", field="campaign_id")


def add_content(c: sqlite3.Connection, p: str, b: Row) -> str:
    owner(c, p)
    _check_campaign(c, p, b["campaign_id"])
    i: str = uid()
    insert(c, "content_items", {"id": i, "project_id": p, **{k: v for k, v in b.items() if k != "asset_ids"}})
    links.set_assets(c, p, "content", i, b["asset_ids"])
    return i


def edit_content(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    owner(c, p)
    row = active(c, "content_items", i, p, rev)
    _check_campaign(c, p, b.get("campaign_id"))
    linked = "asset_ids" in b and links.set_assets(c, p, "content", i, b["asset_ids"])
    d = {k: v for k, v in b.items() if k != "asset_ids" and v != row[k]}
    new: int = update(c, "content_items", i, p, rev, d, touch=linked)
    return new


def archive_content(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Its posts leave the lists with it. Their rows do not change, so they stay in backups and exports."""
    owner(c, p)
    row = active(c, "content_items", i, p, rev)
    posts = rows(
        c,
        "SELECT platform,published_at FROM posts WHERE project_id=? AND content_id=? AND archived_at IS NULL"
        " ORDER BY rowid",
        (p, i),
    )
    new: int = update(c, "content_items", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "content.archived", "content", i, title=row["title"], status=row["status"], posts=posts)
    return new


# Posts ----------------------------------------------------------------------


def post_view(r: Row) -> Row:
    """A post row as the API shows it, with its planned time on the clock of its own time zone."""
    out = {**r, **dict.fromkeys(("scheduled_date", "scheduled_utc", "scheduled_local", "scheduled_fold"))}
    out[f"scheduled_{'utc' if r['timezone'] else 'date'}"] = r["scheduled_at"]
    if r["timezone"] in zones():  # otherwise a zone this version does not know: the UTC time still stands
        out["scheduled_local"], out["scheduled_fold"] = to_local(r["scheduled_at"], zoneinfo.ZoneInfo(r["timezone"]))
    return {
        **out,
        "published_date": r["published_at"],
        **dict.fromkeys(RESULTS),
        **json.loads(r["results_json"] or "{}"),
    }


def _when(b: Row) -> Row:
    """The columns for when a post is planned, from a complete set of those request fields."""
    day, local = b.get("scheduled_date"), b.get("scheduled_local")
    if not local:
        for k in ("timezone", "scheduled_fold"):
            if b.get(k) is not None:
                fail("A time zone needs a planned time", field="scheduled_local")
        return {"scheduled_at": day, "timezone": None}
    if day:
        fail("A post is planned for a whole day or a time, not both", field="scheduled_date")
    if b.get("timezone") not in zones():
        fail("Choose a time zone, for example Europe/Berlin", field="timezone")
    zone = zoneinfo.ZoneInfo(b["timezone"])
    return {"scheduled_at": to_utc(local, zone, b.get("scheduled_fold"), "scheduled"), "timezone": b["timezone"]}


def _columns(b: Row, before: Row, today: datetime.date) -> Row:
    """The post columns that a request changes. `before` is the stored row; empty for a new post."""
    d: Row = {k: b[k] for k in ("platform", "url") if k in b}
    if any(k in b for k in WHEN):
        d.update(_when(b))
    if "published_date" in b:
        d["published_at"] = b["published_date"]
        if d["published_at"] and d["published_at"] != before.get("published_at"):
            if d["published_at"] > today.isoformat():
                fail("This day has not come yet. Enter it as the planned day", field="published_date")
    stored = json.loads(before.get("results_json") or "{}")
    results = {k: v for k in RESULTS if (v := b.get(k, stored.get(k))) is not None}
    if results != stored:
        d["results_json"] = json.dumps(results, ensure_ascii=False, sort_keys=True) if results else None
    if results and not d.get("published_at", before.get("published_at")):
        fail("Results need the day it was published", field="published_date")
    return {k: v for k, v in d.items() if v != before.get(k)}


def list_posts(
    c: sqlite3.Connection,
    p: str,
    *,
    content: str | None,
    state: str | None,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> Row:
    """What is still to be published first, the earliest plan on top and unplanned posts after it; then what was
    published, the latest first."""
    owner(c, p)
    where, args = ["1"], _post_args(p, today)
    if content:
        where.append("content_id=?")
        args.append(content)
    if state:
        where.append("state=?")
        args.append(state)
    out = page(
        c,
        name="posts",
        columns="*",
        source=f"({_POSTS})",
        where=" AND ".join(where),
        args=args,
        keys=[
            ("(published_at IS NOT NULL)", int),
            (
                "(CASE WHEN published_at IS NOT NULL THEN -CAST(strftime('%s',published_at) AS INTEGER)"
                " WHEN scheduled_at IS NULL THEN 99999999999 ELSE CAST(strftime('%s',scheduled_at) AS INTEGER) END)",
                int,
            ),
            ("n", int),
        ],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = [post_view(r) for r in out["items"]]
    return out


def get_post(c: sqlite3.Connection, p: str, i: str, today: datetime.date) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM ({_POSTS}) WHERE id=?", [*_post_args(p, today), i])
    if not found:
        fail("Record not found", 404)
    return post_view(found[0])


def add_post(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    content = b["content_id"]
    if not rows(c, "SELECT 1 FROM content_items WHERE project_id=? AND id=? AND archived_at IS NULL", (p, content)):
        fail("This content does not exist in this project", code="invalid_reference", field="content_id")
    i: str = uid()
    insert(c, "posts", {"id": i, "project_id": p, "content_id": content, **_columns(b, {}, today)})
    return i


def _stored_post(c: sqlite3.Connection, p: str, i: str, rev: int, today: datetime.date) -> Row:
    """The row of a post that can be changed: one of archived content cannot."""
    get_post(c, p, i, today)
    return active(c, "posts", i, p, rev)


def edit_post(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    row = _stored_post(c, p, i, rev, today)
    new: int = update(c, "posts", i, p, rev, _columns(b, row, today))
    return new


def archive_post(c: sqlite3.Connection, p: str, i: str, rev: int, today: datetime.date) -> int:
    row = _stored_post(c, p, i, rev, today)
    new: int = update(c, "posts", i, p, rev, {"archived_at": utc_now()})
    kept = {k: row[k] for k in ("content_id", "platform", "scheduled_at", "published_at", "url")}
    audit(c, p, "post.archived", "post", i, **kept)
    return new
