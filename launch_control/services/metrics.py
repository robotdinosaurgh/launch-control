"""Observations of metrics, entered by hand or from a CSV file (LC-15a, D-060).

A value that is not known is stored as such and never counts as zero. A rate is worked out when read, and only from a
valid denominator. An import is previewed, and a row that cannot be imported is never left out without being asked."""

import base64
import binascii
import csv
import datetime
import hashlib
import io
import json
import re
import sqlite3
from typing import Any, Callable

from pydantic import ValidationError

from launch_control.errors import ApiError, fail
from launch_control.pagination import page, page_sorted
from launch_control.repository import audit, insert, rows, uid, update, utc_now
from launch_control.schemas import MetricIn
from launch_control.services.budget import active, owner

Row = dict[str, Any]
Key = tuple[str, str, str, str]
FIELDS = tuple(k for k in MetricIn.model_fields if k != "revision")
NUMBERS = ("value", "denominator")
NAMES = ("metric", "unit", "denominator_unit", "source")  # what makes a series
# The audit log keeps every change of these.
TRACKED = ("metric", "observed_date", "value", "unit", "denominator", "source")
# Both units are stored in `unit`: "wishlists out of visits" says what a rate is a rate of, also in an export.
OUT_OF = " out of "
_LIVE = "project_id=? AND archived_at IS NULL"

MAX_POINTS = 1_000
MAX_FILE = 1_000_000
MAX_ROWS = 5_000
SAMPLE = 20


def number(v: float) -> str:
    """As it was entered: 40, not 40.0."""
    return f"{v:.6f}".rstrip("0").rstrip(".")


def _rate(value: float | None, denominator: float | None) -> float | None:
    return value / denominator if value is not None and denominator else None


def _point(row: Row) -> Row:
    return {
        **{k: row[k] for k in ("observed_date", "value", "denominator")},
        "rate": _rate(row["value"], row["denominator"]),
    }


def _units(stored: str) -> Row:
    unit, _, of = stored.partition(OUT_OF)
    return {"unit": unit, "denominator_unit": of or None}


def _stored_unit(unit: str, of: str | None) -> str:
    return f"{unit}{OUT_OF}{of}" if of else unit


def _view(row: Row) -> Row:
    return {**row, **_units(row["unit"]), "rate": _rate(row["value"], row["denominator"])}


def _series_filter(p: str, series: Row) -> tuple[str, list[Any]]:
    """`unit` and `denominator_unit` belong together: a unit alone is the series without a denominator."""
    where, args = [_LIVE], [p]
    for k in ("metric", "source"):
        if series[k] is not None:
            where.append(f"{k}=?")
            args.append(series[k])
    if series["unit"] is not None:
        where.append("unit=?")
        args.append(_stored_unit(series["unit"], series["denominator_unit"]))
    return " AND ".join(where), args


def list_metrics(c: sqlite3.Connection, p: str, *, series: Row, cursor: str | None, limit: int) -> Row:
    """The latest day first."""
    owner(c, p)
    where, args = _series_filter(p, series)
    out = page(
        c,
        name="metrics",
        columns="*",
        source="metrics",
        where=where,
        args=args,
        keys=[("(-CAST(strftime('%s',observed_date) AS INTEGER))", int), ("(-rowid)", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = [_view(x) for x in out["items"]]
    return out


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, f"SELECT * FROM metrics WHERE {_LIVE} AND id=?", (p, i))
    if not found:
        fail("Record not found", 404)
    return _view(found[0])


def list_series(c: sqlite3.Connection, p: str, *, cursor: str | None, limit: int) -> Row:
    owner(c, p)
    # With a single max(), SQLite takes the other columns from the row that has it: the latest observation.
    found = rows(
        c,
        "SELECT metric,unit,source,count(*) AS observations,sum(value IS NULL) AS unknown,"
        f"max(observed_date) AS observed_date,value,denominator FROM metrics WHERE {_LIVE} GROUP BY metric,unit,source",
        (p,),
    )
    items = [
        {**{k: x[k] for k in ("metric", "source", "observations", "unknown")}, **_units(x["unit"]), "latest": _point(x)}
        for x in found
    ]
    return page_sorted(
        items,
        name="metric-series",
        key=lambda x: (
            x["metric"].casefold(),
            x["source"].casefold(),
            *(x[k] or "" for k in ("metric", "source", "unit", "denominator_unit")),
        ),
        kinds=(str,) * 6,
        cursor=cursor,
        limit=limit,
    )


def chart(c: sqlite3.Connection, p: str, series: Row) -> Row:
    """One series by day. Only the latest observations when there are more than a chart can show."""
    owner(c, p)
    where, args = _series_filter(p, series)
    found = rows(
        c,
        f"SELECT observed_date,value,denominator FROM metrics WHERE {where} ORDER BY observed_date DESC LIMIT ?",
        [*args, MAX_POINTS],
    )
    total = c.execute(f"SELECT count(*) FROM metrics WHERE {where}", args).fetchone()[0]
    return {"points": [_point(x) for x in reversed(found)], "total": total}


# Rules -----------------------------------------------------------------------


def _spelling(c: sqlite3.Connection, p: str, i: str = "") -> Callable[[Row], Row]:
    """Names as they are already spelled, so that steam and Steam are one source. A new name is known to the next
    call. The record being edited (i) does not count, so its own spelling can be corrected."""
    known: dict[str, dict[str, str]] = {k: {} for k in ("metric", "unit", "source")}
    for x in rows(c, f"SELECT metric,unit,source FROM metrics WHERE {_LIVE} AND id<>? ORDER BY rowid", (p, i)):
        for k, names in known.items():
            names.setdefault(x[k].casefold(), x[k])
    return lambda d: {**d, **{k: names.setdefault(d[k].casefold(), d[k]) for k, names in known.items() if k in d}}


def _columns(b: Row) -> Row:
    """Complete request fields as columns, after the rules for a whole observation."""
    for k in ("unit", "denominator_unit"):
        if b[k] and OUT_OF in f" {b[k].casefold()} ":
            fail("Enter what it is counted from in its own field, not after “out of”", field=k)
    d = {k: v for k, v in b.items() if k != "denominator_unit"}
    d["unit"] = _stored_unit(b["unit"], b["denominator_unit"])
    for k in NUMBERS:
        d[k] = None if b[k] is None else float(b[k]) + 0.0  # no -0.0
    value, denominator = d["value"], d["denominator"]
    if denominator is not None:
        if not b["denominator_unit"]:
            fail("Say what the value is counted from, such as visits", field="denominator_unit")
        if denominator < 0:
            fail("A value cannot be counted from less than nothing", field="denominator")
    if value is not None and b["denominator_unit"]:
        if value < 0 or (denominator is not None and value > denominator):
            highest = "" if denominator is None else f" to {number(denominator)}"
            fail(
                f"A value counted from something is a part of it, so it must be from 0{highest}. Enter an average, such "
                "as minutes per player, as a value of its own without “counted from”",
                field="value",
            )
    return d


def _not_yet(day: str, today: datetime.date) -> None:
    if day > today.isoformat():
        fail("This day has not come yet", field="observed_date")


def _key(d: Row) -> Key:
    """One source shows one value for a metric on one day."""
    return d["metric"], d["source"], d["unit"], d["observed_date"]


def _said(d: Row) -> str:
    """The numbers of an observation, for a message."""
    units = _units(d["unit"])
    text = "not known" if d["value"] is None else f"{number(d['value'])} {units['unit']}"
    if d["denominator"] is not None:
        text += f"{OUT_OF}{number(d['denominator'])} {units['denominator_unit']}"
    return text


def _check_free(c: sqlite3.Connection, p: str, i: str, d: Row) -> None:
    sql = f"SELECT * FROM metrics WHERE {_LIVE} AND metric=? AND source=? AND unit=? AND observed_date=? AND id<>?"
    there = rows(c, sql, (p, *_key(d), i))
    if there:
        fail(
            f"This day is already recorded ({_said(there[0])}). Change that observation instead", field="observed_date"
        )


def add(c: sqlite3.Connection, p: str, b: Row, today: datetime.date) -> str:
    owner(c, p)
    d = _spelling(c, p)(_columns(b))
    _not_yet(d["observed_date"], today)
    _check_free(c, p, "", d)
    i: str = uid()
    insert(c, "metrics", {"id": i, "project_id": p, **d})
    return i


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row, today: datetime.date) -> int:
    owner(c, p)
    row = active(c, "metrics", i, p, rev)
    old = {k: _view(row)[k] for k in FIELDS}
    new = _spelling(c, p, i)(_columns({**old, **b}))
    d = {k: v for k, v in new.items() if v != row[k]}
    if "observed_date" in d:
        _not_yet(d["observed_date"], today)
    if _key(new) != _key(row):
        _check_free(c, p, i, new)
    revision: int = update(c, "metrics", i, p, rev, d)
    changed = [k for k in TRACKED if k in d]
    if changed:
        before, after = ({k: r[k] for k in changed} for r in (row, d))
        audit(c, p, "metric.changed", "metric", i, before=before, after=after)
    return revision


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    owner(c, p)
    row = active(c, "metrics", i, p, rev)
    new: int = update(c, "metrics", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "metric.archived", "metric", i, **{k: row[k] for k in TRACKED})
    return new


# CSV import ------------------------------------------------------------------


def _text(content: str) -> str:
    try:
        raw = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        fail("The file content is not valid base64", field="content")
    if len(raw) > MAX_FILE:
        fail(f"The file is too large (at most {MAX_FILE // 1_000_000} MB)", 413, field="content")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = "\0"
    if "\0" in text:
        fail("This is not a text file in UTF-8. In a spreadsheet program, save it as “CSV UTF-8”", field="content")
    return text


def _parse(text: str) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """The headings, and each row that has something in it with the line it starts on."""
    skipped = 0
    hint = re.match(r"sep=([,;\t])\r?\n", text)  # some programs write this line for Excel
    if hint:
        text, skipped = text[hint.end() :], 1

    def read(delimiter: str) -> Any:
        return csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)

    def width(delimiter: str) -> int:
        try:
            return next((len(cells) for cells in read(delimiter) if any(x.strip() for x in cells)), 0)
        except csv.Error:
            return 0

    found: list[tuple[int, list[str]]] = []
    reader = read(hint[1] if hint else max(",;\t", key=width))
    start = 1
    try:
        for cells in reader:
            if found or any(x.strip() for x in cells):  # empty lines above the headings
                found.append((start + skipped, [x.strip() for x in cells]))
            start = reader.line_num + 1
    except csv.Error as e:
        fail(f"The file cannot be read as CSV from line {start + skipped} on: {e}", field="content")
    if not found:
        fail("The file is empty", field="content")
    headings = found[0][1]
    named = [h for h in headings if h]
    if len(set(named)) != len(named):
        twice = next(h for h in named if named.count(h) > 1)
        fail(f"Two columns have the heading “{twice}”. Give each its own", field="content")
    data = [(n, cells) for n, cells in found[1:] if any(cells)]
    if len(data) > MAX_ROWS:
        fail(f"The file has {len(data)} rows. At most {MAX_ROWS} can be imported at once", field="content")
    return headings, data


def _guess(headings: list[str], texts: Row) -> Row:
    """Columns with the names of the fields, such as denominator_unit or Denominator unit."""
    names = {re.sub(r"[\s_-]+", "_", h.casefold()): h for h in headings if h}
    names.setdefault("observed_date", names.get("date") or names.get("day") or "")
    return {k: (names.get(k) or None) if not texts.get(k) else None for k in FIELDS}


def _problem(e: ValidationError) -> str:
    first = e.errors()[0]
    field = str(first["loc"][0]).replace("_", " ") if first["loc"] else "row"
    return f"{field}: {first['msg'].removeprefix('Value error, ')}"


def _observation(cells: list[str], headings: list[str], columns: Row, texts: Row, today: datetime.date) -> Row:
    """One row as columns of the table; ApiError with the reason when it cannot be one. Its rules are those of the form."""
    if len(cells) != len(headings):
        fail(f"It has {len(cells)} cells, but there are {len(headings)} headings")
    by_heading = dict(zip(headings, cells))
    given = {k: by_heading[columns[k]] if columns[k] else texts.get(k) for k in FIELDS}
    for k in ("observed_date", "metric", "unit", "source"):
        if not given[k]:
            fail(f"{k.replace('_', ' ')}: it is blank")
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(given["observed_date"])):
        fail("observed date: write the day as year-month-day, such as 2031-04-30")
    try:
        b = MetricIn.model_validate(given).model_dump(exclude={"revision"})
    except ValidationError as e:
        fail(_problem(e))
    d = _columns(b)
    _not_yet(d["observed_date"], today)
    return d


def _numbers(d: Row) -> tuple[float | None, float | None]:
    return d["value"], d["denominator"]


def preview(c: sqlite3.Connection, p: str, content: str, columns: Row | None, texts: Row, today: datetime.date) -> Row:
    """What an import would do with each row. Changes nothing."""
    return _examine(c, p, content, columns, texts, today)[0]


def _examine(
    c: sqlite3.Connection, p: str, content: str, columns: Row | None, texts: Row, today: datetime.date
) -> tuple[Row, list[Row]]:
    """The preview, and the new observations as columns of the table."""
    owner(c, p)
    text = _text(content)
    headings, data = _parse(text)
    if columns is None:
        columns = _guess(headings, texts)
    for k, heading in columns.items():
        if heading and heading not in headings:
            fail(f"The file has no column “{heading}”", field=k)
        if heading and texts.get(k):
            fail("Choose a column or enter a text for every row, not both", field=k)
    out: Row = {
        "headings": [h for h in headings if h],
        "columns": columns,
        "missing": [
            k for k in ("observed_date", "metric", "value", "unit", "source") if not columns[k] and not texts.get(k)
        ],
        "rows": len(data),
        "new": 0,
        "unknown": 0,
        "sample": [],
        "duplicates": [],
        "rejected": [],
        "digest": None,
    }
    if columns["denominator"] and not columns["denominator_unit"] and not texts.get("denominator_unit"):
        out["missing"].append("denominator_unit")
    if out["missing"]:
        return out, []
    spelled = _spelling(c, p)
    kept: dict[Key, list[tuple[int, Row]]] = {}
    refused: dict[int, str] = {}
    for n, cells in data:
        try:
            d = spelled(_observation(cells, headings, columns, texts, today))
        except ApiError as e:
            refused[n] = e.message
        else:
            kept.setdefault(_key(d), []).append((n, d))
    stored = {_key(x): x for x in rows(c, f"SELECT * FROM metrics WHERE {_LIVE}", (p,))}
    again: dict[int, str] = {}
    new: list[tuple[int, Row]] = []
    for key, same in kept.items():
        (first, d), *others = same
        lines = [n for n, _ in same]
        if any(_numbers(x) != _numbers(d) for _, x in others):
            listed = ", ".join(str(n) for n in lines[:5]) + (" and more" if len(lines) > 5 else "")
            refused.update(dict.fromkeys(lines, f"Lines {listed} have different numbers for the same day"))
        elif key not in stored:
            new.append((first, d))
            again.update({n: f"The same as line {first}" for n, _ in others})
        elif _numbers(stored[key]) == _numbers(d):
            again.update(dict.fromkeys(lines, "Already recorded"))
        else:
            there = _said(stored[key])
            why = f"This day is already recorded as {there}. An import never replaces it: change it in the list"
            refused.update(dict.fromkeys(lines, why))
    raw = {n: " | ".join(cells) for n, cells in data}

    def listing(found: dict[int, str]) -> list[Row]:
        return [
            {"line": n, "reason": found[n], "text": raw[n] if len(raw[n]) <= 300 else raw[n][:300] + "…"}
            for n in sorted(found)
        ]

    seen = [p, text, columns, texts, new, sorted(again.items()), sorted(refused.items())]
    out.update(
        new=len(new),
        unknown=sum(d["value"] is None for _, d in new),
        sample=[{"line": n, **_view(d)} for n, d in new[:SAMPLE]],
        duplicates=listing(again),
        rejected=listing(refused),
        digest=hashlib.sha256(json.dumps(seen).encode()).hexdigest(),
    )
    return out, [d for _, d in new]


def commit(
    c: sqlite3.Connection,
    p: str,
    content: str,
    columns: Row,
    texts: Row,
    digest: str,
    leave_out: bool,
    today: datetime.date,
) -> Row:
    """Import exactly what the preview showed, all of it or nothing."""
    found, new = _examine(c, p, content, columns, texts, today)
    if found["digest"] != digest:
        fail("The file or the recorded observations changed since the check. Check the file again", 409)
    if found["rejected"] and not leave_out:
        fail(
            "Some rows cannot be imported. Correct the file, or confirm that they are left out",
            field="leave_out_rejected",
        )
    if not new:
        fail("There is nothing new to import")
    for d in new:
        insert(c, "metrics", {"id": uid(), "project_id": p, **d})
    done = {"imported": len(new), "duplicates": len(found["duplicates"]), "left_out": len(found["rejected"])}
    series = sorted({(d["metric"], d["source"], d["unit"]) for d in new})
    audit(
        c, p, "metric.imported", "project", p, digest=digest, series=series[:SAMPLE], series_count=len(series), **done
    )
    return done
