"""Cursor pagination (spec §8): lists return {items, next_cursor, total}, at most MAX_LIMIT items each.

A cursor holds the sort key of the last item, so a page continues after that item even when rows before it
were added or removed. It is opaque to clients, and every value in it is checked before it is used."""

import base64
import json
import sqlite3
from bisect import bisect_right
from typing import Annotated, Any, Callable, Sequence

from fastapi import Query

from launch_control.errors import fail
from launch_control.repository import rows

MAX_LIMIT = 100

Cursor = Annotated[str | None, Query(max_length=4_000)]
Limit = Annotated[int, Query(ge=1, le=MAX_LIMIT)]


def encode_cursor(name: str, key: Sequence[Any]) -> str:
    raw = json.dumps([name, *key], separators=(",", ":"), ensure_ascii=False)
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(name: str, cursor: str, kinds: Sequence[type]) -> list[Any]:
    """The key in a cursor made for the list `name`; 422 for anything else."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        found = json.loads(base64.b64decode(padded.encode("ascii"), altchars=b"-_", validate=True).decode("utf-8"))
        ok = (
            isinstance(found, list)
            and len(found) == len(kinds) + 1
            and found[0] == name
            and all(type(v) is kind for v, kind in zip(found[1:], kinds))
            and all(-(2**63) <= v < 2**63 for v in found[1:] if type(v) is int)
        )
        if ok:
            for v in found[1:]:
                if type(v) is str:
                    v.encode("utf-8")  # a lone surrogate cannot be stored or compared
    except (ValueError, RecursionError):
        ok = False
    if not ok:
        fail("This page link is not valid for this list. Load the list again.", field="cursor")
    return found[1:]


def page(
    c: sqlite3.Connection,
    *,
    name: str,
    columns: str,
    source: str,
    where: str,
    args: Sequence[Any],
    keys: Sequence[tuple[str, type]],
    cursor: str | None,
    limit: int,
    row: str | None = None,
) -> dict[str, Any]:
    """One page of `SELECT columns FROM source WHERE where`, ordered by keys.

    keys are (SQL expression, Python type) pairs: ascending, never NULL, and unique as a whole. The SQL parts
    come from code, never from the request; request values are passed in args.

    For a list where `where` or the keys cost much, `row` names a column that is unique and quick to look up. The list is
    then gone through once for the total and the page together, and not once for each."""
    if row:
        return _page_at_once(c, name, columns, source, where, args, keys, cursor, limit, row)
    total = c.execute(f"SELECT count(*) FROM {source} WHERE {where}", args).fetchone()[0]
    exprs = [k for k, _ in keys]
    sql = f"SELECT {columns},{','.join(f'{k} AS _k{n}' for n, k in enumerate(exprs))} FROM {source} WHERE {where}"
    after = []
    if cursor is not None:
        after = decode_cursor(name, cursor, [kind for _, kind in keys])
        sql += f" AND ({','.join(exprs)})>({','.join('?' for _ in exprs)})"
    sql += f" ORDER BY {','.join(exprs)} LIMIT ?"
    found = rows(c, sql, [*args, *after, limit + 1])
    last_keys = [[r.pop(f"_k{n}") for n in range(len(keys))] for r in found]
    more = len(found) > limit
    return {
        "items": found[:limit],
        "next_cursor": encode_cursor(name, last_keys[limit - 1]) if more else None,
        "total": total,
    }


def _page_at_once(
    c: sqlite3.Connection,
    name: str,
    columns: str,
    source: str,
    where: str,
    args: Sequence[Any],
    keys: Sequence[tuple[str, type]],
    cursor: str | None,
    limit: int,
    row: str,
) -> dict[str, Any]:
    exprs = ",".join(k for k, _ in keys)
    order = ",".join(str(n + 1) for n in range(len(keys)))
    every = c.execute(f"SELECT {exprs},{row} FROM {source} WHERE {where} ORDER BY {order}", args).fetchall()
    start = 0
    if cursor is not None:
        # SQLite and Python compare whole numbers and texts in the same order.
        after = decode_cursor(name, cursor, [kind for _, kind in keys])
        start = bisect_right(every, after, key=lambda r: list(r)[:-1])
    shown = every[start : start + limit]
    wanted = [r[-1] for r in shown]
    marks = ",".join("?" for _ in wanted)
    sql = f"SELECT {columns},{row} AS _row FROM {source} WHERE {where} AND {row} IN ({marks})"
    found = {r.pop("_row"): r for r in rows(c, sql, [*args, *wanted])}
    return {
        "items": [found[i] for i in wanted],
        "next_cursor": encode_cursor(name, list(shown[-1])[:-1]) if len(every) > start + limit else None,
        "total": len(every),
    }


def page_sorted(
    items: Sequence[Any],
    *,
    name: str,
    key: Callable[[Any], tuple[Any, ...]],
    kinds: Sequence[type],
    cursor: str | None,
    limit: int,
    descending: bool = False,
) -> dict[str, Any]:
    """The same contract as page(), for short lists that SQLite cannot order (Unicode names, files)."""
    ordered = sorted(items, key=key, reverse=descending)
    total = len(ordered)
    if cursor is not None:
        after = tuple(decode_cursor(name, cursor, kinds))
        ordered = [x for x in ordered if (key(x) < after if descending else key(x) > after)]
    return {
        "items": ordered[:limit],
        "next_cursor": encode_cursor(name, key(ordered[limit - 1])) if len(ordered) > limit else None,
        "total": total,
    }
