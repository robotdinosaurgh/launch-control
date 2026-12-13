"""Recurring tasks (LC-08b, D-040).

A rule repeats every `interval_days` days from its anchor date. Both are explicit: a cadence in words ("every 2-4
weeks") is kept as written and never turned into a schedule (spec §5). Tasks are created only when the user asks,
for a range of days. Each carries the rule and its occurrence day (`occurrence_key`), which is unique in the
database, so asking again never makes a second task for the same occurrence, whatever happened to the first."""

import datetime
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.repository import audit, insert, uid

SCHEDULE = ("interval_days", "anchor_date")
MAX_OCCURRENCES = 100


def check_schedule(rule: dict[str, Any]) -> None:
    """An interval without a start, or a start without an interval, says nothing definite."""
    if rule["interval_days"] and not rule["anchor_date"]:
        fail("Enter the first day too, or clear the interval", field="anchor_date")
    if rule["anchor_date"] and not rule["interval_days"]:
        fail("Enter how often it repeats too, or clear the first day", field="interval_days")


def occurrence_days(rule: dict[str, Any], start: datetime.date, end: datetime.date) -> list[str]:
    """The rule's days from start to end, both included. Calendar days only, so clock changes play no part."""
    if not rule["interval_days"]:
        fail("Set how often this repeats and its first day before creating tasks", field="interval_days")
    for field, day in (("start", start), ("end", end)):
        if not 1900 <= day.year < 2200:
            fail("The year must be from 1900 to 2199", field=field)
    if end < start:
        fail("The last day is before the first", field="end")
    anchor, step = datetime.date.fromisoformat(rule["anchor_date"]), rule["interval_days"]
    skipped = max(0, -(-(start - anchor).days // step))  # whole intervals before start, rounded up
    first = (anchor - start).days + skipped * step
    count = max(0, ((end - start).days - first) // step + 1)
    if count > MAX_OCCURRENCES:
        fail(f"That is {count} tasks. Choose a shorter period, with at most {MAX_OCCURRENCES}", field="end")
    return [(start + datetime.timedelta(days=first + n * step)).isoformat() for n in range(count)]


def occurrences(
    c: sqlite3.Connection, rule: dict[str, Any], start: datetime.date, end: datetime.date
) -> dict[str, Any]:
    """What creating tasks for this range would do: each day, with the task it already has, if any."""
    days = occurrence_days(rule, start, end)
    have = {
        r["occurrence_key"]: r["id"]
        for r in c.execute(
            "SELECT id,occurrence_key FROM tasks WHERE project_id=? AND recurrence_id=?"
            " AND occurrence_key>=? AND occurrence_key<=?",
            (rule["project_id"], rule["id"], start.isoformat(), end.isoformat()),
        )
    }
    return {
        "items": [{"date": d, "task_id": have.get(d)} for d in days],
        # Tasks made before the schedule changed: they stay, so new ones may fall next to them.
        "off_schedule": len(have.keys() - set(days)),
    }


def create_tasks(c: sqlite3.Connection, rule: dict[str, Any], start: datetime.date, end: datetime.date) -> list[str]:
    """Create the tasks the range still lacks, inside the caller's write transaction. Returns their days."""
    made = [x["date"] for x in occurrences(c, rule, start, end)["items"] if x["task_id"] is None]
    for day in made:
        insert(
            c,
            "tasks",
            {
                "id": uid(),
                "project_id": rule["project_id"],
                "title": rule["title"],
                "workstream": rule["workstream"],
                "acceptance_criteria": rule["acceptance_criteria"],
                "due_date": day,
                "recurrence_id": rule["id"],
                "occurrence_key": day,
            },
        )
    if made:
        audit(c, rule["project_id"], "recurrence.tasks_created", "recurrence", rule["id"], days=made)
    return made
