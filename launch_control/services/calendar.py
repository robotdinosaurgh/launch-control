"""The calendar feed: everything in a project with a date (LC-08a, D-039; campaigns and posts LC-12b, D-053;
launch-day checklist and support reviews LC-15c, D-063)."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.services import marketing
from launch_control.services.release import CHECK_DAY

MAX_DAYS = 400
_COMMON = "external_id,title,revision,rowid AS n"
_POST = "id,external_id,content_title,revision,n"
_POSTS = marketing.posts(":today", ":now", ":p")
_DATED = (
    f"SELECT 'task' AS type,id,{_COMMON},status,NULL AS label,due_date AS starts,NULL AS ends,NULL AS timezone,relative_days"
    " FROM tasks WHERE project_id=:p AND archived_at IS NULL AND due_date>=:start AND due_date<:end"
    f" UNION ALL SELECT 'milestone',id,{_COMMON},status,NULL,target_date,NULL,NULL,relative_days"
    " FROM milestones WHERE project_id=:p AND archived_at IS NULL AND target_date>=:start AND target_date<:end"
    f" UNION ALL SELECT 'milestone_passed',id,{_COMMON},status,NULL,actual_date,NULL,NULL,NULL"
    " FROM milestones WHERE project_id=:p AND archived_at IS NULL AND actual_date>=:start AND actual_date<:end"
    f" UNION ALL SELECT 'event',id,{_COMMON},NULL,kind,start_date,end_date,NULL,NULL"
    " FROM events WHERE project_id=:p AND archived_at IS NULL"
    " AND start_date<:end AND coalesce(end_date,start_date)>=:start"
    f" UNION ALL SELECT 'event',id,{_COMMON},NULL,kind,start_utc,end_utc,timezone,NULL"
    " FROM events WHERE project_id=:p AND archived_at IS NULL"
    " AND start_utc<:utc_end AND coalesce(end_utc,start_utc)>=:utc_start"
    # A campaign with one known day is only on that day, and its label says which one it is.
    " UNION ALL SELECT 'campaign',id,external_id,title,revision,rowid,status,"
    "CASE WHEN end_date IS NULL THEN 'first_day' WHEN start_date IS NULL THEN 'last_day' END,"
    "coalesce(start_date,end_date),CASE WHEN start_date IS NOT NULL THEN end_date END,NULL,NULL"
    " FROM campaigns WHERE project_id=:p AND archived_at IS NULL"
    " AND coalesce(start_date,end_date)<:end AND coalesce(end_date,start_date)>=:start"
    # Once published, a post is on the day it was published and no longer on the day it was planned for.
    f" UNION ALL SELECT 'post',{_POST},state,platform,scheduled_at,NULL,timezone,NULL"
    f" FROM ({_POSTS}) WHERE published_at IS NULL"
    " AND (timezone IS NULL AND scheduled_at>=:start AND scheduled_at<:end"
    " OR timezone IS NOT NULL AND scheduled_at>=:utc_start AND scheduled_at<:utc_end)"
    f" UNION ALL SELECT 'post_published',{_POST},state,platform,published_at,NULL,NULL,NULL"
    f" FROM ({_POSTS}) WHERE published_at>=:start AND published_at<:end"
    # Only the open ones have a day, so they need no status here.
    f" UNION ALL SELECT kind,id,{_COMMON},NULL,NULL,{CHECK_DAY},NULL,NULL,relative_days"
    " FROM release_checks WHERE project_id=:p AND archived_at IS NULL AND kind IN ('launch','support')"
    f" AND {CHECK_DAY}>=:start AND {CHECK_DAY}<:end"
)
_MONTHS = (
    f"SELECT 'task' AS type,id,{_COMMON},status,NULL AS label,planning_month AS starts,NULL AS ends,NULL AS timezone,relative_days"
    " FROM tasks WHERE project_id=:p AND archived_at IS NULL AND due_date IS NULL"
    " AND planning_month>=:first AND planning_month<=:last"
    f" UNION ALL SELECT 'milestone',id,{_COMMON},status,NULL,target_month,NULL,NULL,NULL"
    " FROM milestones WHERE project_id=:p AND archived_at IS NULL AND target_date IS NULL"
    " AND target_month>=:first AND target_month<=:last"
)


def calendar(
    c: sqlite3.Connection,
    p: str,
    *,
    start: datetime.date,
    end: datetime.date,
    precision: str,
    today: datetime.date,
    cursor: str | None,
    limit: int,
) -> dict[str, Any]:
    """What falls from start up to, not including, end. Items known only by month are a separate list, because a
    month is not a day (spec §5). Timed events and posts a day either side are included: the client's time zone
    decides on which day they fall."""
    if not start < end or (end - start).days > MAX_DAYS:
        fail(f"The end must be 1 to {MAX_DAYS} days after the start", field="end")
    if not 1900 <= start.year < 2200:
        fail("The year must be from 1900 to 2199", field="start")
    day = datetime.timedelta(days=1)
    values = {
        "p": p,
        "today": today.isoformat(),
        "now": marketing.now(),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "utc_start": f"{start - day}T00:00:00Z",
        "utc_end": f"{end + day}T00:00:00Z",
        "first": start.isoformat()[:7],
        "last": (end - day).isoformat()[:7],
    }
    source, args = _positional(_DATED if precision == "day" else _MONTHS, values)
    return page(
        c,
        name=f"calendar:{precision}:{start}:{end}",
        columns="type,id,external_id,title,revision,status,label,starts,ends,timezone,relative_days",
        source=f"({source})",
        where="1",
        args=args,
        keys=[("starts", str), ("type", str), ("n", int)],
        cursor=cursor,
        limit=limit,
    )


def _positional(sql: str, values: dict[str, str]) -> tuple[str, list[str]]:
    """Named parameters as the positional ones page() uses, in order of appearance."""
    parts = sql.split(":")
    out, args = [parts[0]], []
    for part in parts[1:]:
        name = next(k for k in sorted(values, key=len, reverse=True) if part.startswith(k))
        args.append(values[name])
        out.append(part[len(name) :])
    return "?".join(out), args
