"""Calendar events and their times (LC-08a, D-039). The calendar feed is in services/calendar.py.

An event has whole days (start_date, end_date) or times (start_utc, end_utc and the IANA time zone they were
entered in), never both. Times are stored in UTC. A local time that a clock change skips is refused, and one that
happens twice must say which is meant: neither is guessed."""

import datetime
import functools
import zoneinfo
from typing import Any

from launch_control.errors import fail

DAY_FIELDS = ("start_date", "end_date")
TIME_FIELDS = ("start_local", "end_local", "timezone", "start_fold", "end_fold")
WHEN = frozenset(DAY_FIELDS + TIME_FIELDS)
UTC = datetime.timezone.utc


@functools.cache
def zones() -> frozenset[str]:
    return frozenset(zoneinfo.available_timezones())


def to_utc(local: str, zone: zoneinfo.ZoneInfo, fold: int | None, end: str) -> str:
    """A local time (YYYY-MM-DDTHH:MM) as a UTC timestamp; `end` is "start" or "end", to name the field."""
    naive = datetime.datetime.fromisoformat(local)
    first, second = (naive.replace(tzinfo=zone, fold=f).astimezone(UTC) for f in (0, 1))
    if first != second:
        if first.astimezone(zone).replace(tzinfo=None) != naive:
            fail(
                f"{local.replace('T', ' ')} does not exist in {zone.key}: the clocks go forward then",
                field=f"{end}_local",
            )
        if fold is None:
            fail(
                f"{local.replace('T', ' ')} happens twice in {zone.key}: the clocks go back then. Choose which one",
                field=f"{end}_fold",
            )
    return (second if fold == 1 else first).strftime("%Y-%m-%dT%H:%M:%SZ")


def to_local(stamp: str, zone: zoneinfo.ZoneInfo) -> tuple[str, int]:
    t = datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(zone)
    return t.strftime("%Y-%m-%dT%H:%M"), t.fold


def when(b: dict[str, Any]) -> dict[str, Any]:
    """The date columns for a complete set of request fields."""
    days, times = ([k for k in group if b.get(k) is not None] for group in (DAY_FIELDS, TIME_FIELDS))
    if days and times:
        fail("An event has whole days or times, not both", field=days[0])
    out: dict[str, Any] = dict.fromkeys(("start_date", "end_date", "start_utc", "end_utc", "timezone"))
    if not times:
        if not b.get("start_date"):
            fail("Enter when the event starts", field="start_date")
        if b.get("end_date") and b["end_date"] < b["start_date"]:
            fail("The event ends before it starts", field="end_date")
        return {**out, "start_date": b["start_date"], "end_date": b.get("end_date")}
    if not b.get("start_local"):
        fail("Enter when the event starts", field="start_local")
    if b.get("timezone") not in zones():
        fail("Choose a time zone, for example Europe/Berlin", field="timezone")
    zone = zoneinfo.ZoneInfo(b["timezone"])
    out.update(timezone=b["timezone"], start_utc=to_utc(b["start_local"], zone, b.get("start_fold"), "start"))
    if b.get("end_local"):
        out["end_utc"] = to_utc(b["end_local"], zone, b.get("end_fold"), "end")
        if out["end_utc"] <= out["start_utc"]:
            fail("The event must end after it starts", field="end_local")
    return out


def event_view(row: dict[str, Any]) -> dict[str, Any]:
    """An event row with its times also in its own time zone, as they were entered."""
    out = {**row, **dict.fromkeys(("start_local", "end_local", "start_fold", "end_fold"))}
    if row["timezone"] in zones():  # otherwise a zone this version does not know: the UTC times still stand
        zone = zoneinfo.ZoneInfo(row["timezone"])
        for end in ("start", "end"):
            if row[f"{end}_utc"]:
                out[f"{end}_local"], out[f"{end}_fold"] = to_local(row[f"{end}_utc"], zone)
    return out
