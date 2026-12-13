"""Issues and milestones from a file that the user exported from GitHub (LC-16b, D-065).

Nothing here connects to GitHub or knows a token. The file is the answer of GitHub's own API, saved by the user. An item
that was imported before is compared with three states: what is here, what GitHub has now, and what GitHub had at the
last import. So a change made on GitHub, one made here, and a conflict of both can be told apart, and nothing that was
changed here is replaced unless the user chooses it."""

import base64
import binascii
import datetime
import hashlib
import json
import re
from collections import Counter
from typing import Any
import sqlite3

from launch_control.errors import ApiError, fail
from launch_control.repository import audit, current, insert, rows, uid, update
from launch_control.services import gates, issues, tasks
from launch_control.services.budget import owner

Row = dict[str, Any]
MAX_FILE = 8_000_000
MAX_ITEMS = 5_000
MAX_TEXT = 20_000
VERSION = "github-rest-1"
CUT = "\n\n[The rest of this text is on GitHub.]"
REMOVED = "[removed: GitHub token]"
_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(issues|pull|milestone)/([0-9]+)")
_STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
# Tokens that people paste into issues by mistake. They must not reach the database, its backups or an export.
_TOKEN = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")
_TABLES = {"issue": "issues", "task": "tasks", "milestone": "milestones"}
# GitHub knows only whether something is open, and why it was closed. Several states here mean the same there.
_STATE = {
    "issue": {
        "open": "open",
        "in_progress": "open",
        "needs_verification": "completed",
        "verified": "completed",
        "will_not_fix": "not_planned",
        "not_a_defect": "not_planned",
    },
    "task": {
        "not_started": "open",
        "in_progress": "open",
        "blocked": "open",
        "done": "completed",
        "canceled": "not_planned",
    },
}
# "Completed" on GitHub does not say that anybody checked the fix.
_STATUS = {
    "issue": {"open": "open", "completed": "needs_verification", "not_planned": "will_not_fix"},
    "task": {"open": "not_started", "completed": "done", "not_planned": "canceled"},
}
# The column here that each field of an item is kept in.
_FIELDS = {
    "issue": {"title": "title", "text": "reproduction"},
    "task": {"title": "title", "text": "description"},
    "milestone": {"title": "title", "text": "acceptance_criteria", "target_date": "target_date"},
}


# The file -------------------------------------------------------------------


def _documents(content: str) -> list[Any]:
    """Every entry of the file. Saved page by page, it is several lists after or inside one another."""
    try:
        raw = base64.b64decode(content, validate=True)
    except (ValueError, binascii.Error):
        fail("The file content is not valid base64", field="content")
    if len(raw) > MAX_FILE:
        fail(f"The file is too large (at most {MAX_FILE // 1_000_000} MB)", 413, field="content")
    try:
        text = raw.decode("utf-8-sig").strip()
    except UnicodeDecodeError:
        fail("This is not a text file in UTF-8. Save it with the command shown here, including cmd /c", field="content")
    found: list[Any] = []
    decoder, at = json.JSONDecoder(), 0
    try:
        while at < len(text):
            value, at = decoder.raw_decode(text, at)
            found.append(value)
            while at < len(text) and text[at].isspace():
                at += 1
    except (ValueError, RecursionError):
        fail("The file is not complete JSON, as GitHub gives it", field="content")
    while any(isinstance(x, list) for x in found):
        found = [y for x in found for y in (x if isinstance(x, list) else [x])]
    if not found:
        fail("There are no issues or milestones in the file", field="content")
    if len(found) > MAX_ITEMS:
        fail(f"The file has {len(found)} entries. At most {MAX_ITEMS} can be imported at once", field="content")
    return found


def _clean(value: str | None, notes: list[str]) -> str | None:
    """A text as it is kept: the same line ends as in a form, no token, and not longer than a form takes."""
    text = (value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    text, n = _TOKEN.subn(REMOVED, text)
    if n:
        notes.append("A GitHub token in it was left out. Revoke that token on GitHub")
    if len(text) > MAX_TEXT:
        text = text[: MAX_TEXT - len(CUT)].rstrip() + CUT
        notes.append(f"Its text is longer than {MAX_TEXT} characters, so the end is left out")
    text.encode("utf-8")  # a lone surrogate cannot be stored
    return text or None


def _day(stamp: Any) -> str | None:
    if stamp is None:
        return None
    if not isinstance(stamp, str) or not _STAMP.fullmatch(stamp):
        raise ValueError
    return datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").date().isoformat()


def _entry(x: Any) -> tuple[str, Row]:
    """The repository and what is kept of one entry. Accounts, reactions and the rest of it are never read."""
    url = _URL.fullmatch(x["html_url"])
    number, title, state = x["number"], x["title"], x["state"]
    if not url or type(number) is not int or int(url[3]) != number or state not in ("open", "closed"):
        raise ValueError
    if _day(x["updated_at"]) is None or len(title) > 500:
        raise ValueError
    notes: list[str] = []
    kind = {"issues": "issue", "pull": "pull", "milestone": "milestone"}[url[2]]
    out: Row = {
        "kind": "pull" if x.get("pull_request") else kind,
        "item": f"M{number}" if kind == "milestone" else f"#{number}",
        "number": number,
        "updated_at": x["updated_at"],
        "closed_on": _day(x.get("closed_at")) if state == "closed" else None,
        "fields": {
            "title": _clean(title, notes),
            "text": _clean(x.get("description" if kind == "milestone" else "body"), notes),
        },
        "closed": state == "closed",
        "notes": notes,
    }
    if not out["fields"]["title"]:
        raise ValueError
    if kind == "milestone":
        day = _day(x.get("due_on"))
        if day and not "1900" <= day[:4] < "2200":
            raise ValueError
        out["fields"]["target_date"] = day
        return url[1], out
    reason = x.get("state_reason")
    out["duplicate"] = reason == "duplicate"
    planned = reason not in ("not_planned", "duplicate")
    out["fields"]["status"] = "open" if state == "open" else "completed" if planned else "not_planned"
    out["labels"] = sorted({_TOKEN.sub(REMOVED, y if isinstance(y, str) else y["name"]) for y in x.get("labels") or []})
    "".join(out["labels"]).encode("utf-8")
    out["milestone"] = None
    return url[1], out


def _read(content: str) -> tuple[str, list[Row], int]:
    """The repository, its milestones and then its issues by number, and how many pull requests were in the file."""
    found: dict[str, Row] = {}
    repository = ""

    def keep(x: Any, n: int) -> Row:
        nonlocal repository
        try:
            name, out = _entry(x)
        except (KeyError, TypeError, ValueError, AttributeError):
            fail(f"Entry {n} of the file is not an issue or a milestone, as GitHub's API gives them", field="content")
        if repository and name.lower() != repository.lower():
            fail(f"The file is from two repositories, {repository} and {name}. Import each one alone", field="content")
        repository = name
        there = found.get(out["item"])
        # Something that changed while the pages were saved can be on two of them: the latest counts.
        if there is None or out["updated_at"] > there["updated_at"]:
            found[out["item"]] = out
        return out

    for n, x in enumerate(_documents(content), 1):
        out = keep(x, n)
        if out["kind"] == "issue" and x.get("milestone"):
            milestone = keep(x["milestone"], n)
            if milestone["kind"] != "milestone":
                fail(f"Entry {n} of the file has a milestone that is none", field="content")
            out["milestone"] = milestone["item"]
    pulls = sum(x["kind"] == "pull" for x in found.values())
    kept = [x for x in found.values() if x["kind"] != "pull"]
    return repository, sorted(kept, key=lambda x: (x["kind"] != "milestone", x["number"])), pulls


# The comparison -------------------------------------------------------------


def _mark(value: Any) -> str:
    """Enough of a value to see later whether GitHub changed it, without another copy of the text."""
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()[:16]


def _last(c: sqlite3.Connection, p: str, namespace: str) -> tuple[Row, Row | None]:
    """What GitHub had for each item when it was last imported, and the rules used then."""
    seen: Row = {}
    rules = None
    sql = "SELECT source_json FROM imports WHERE project_id=? AND source_namespace=? ORDER BY rowid"
    for r in rows(c, sql, (p, namespace)):
        kept = json.loads(r["source_json"])
        seen.update(kept["seen"])
        rules = kept["rules"]
    return seen, rules


def _existing(c: sqlite3.Connection, p: str, namespace: str) -> dict[str, tuple[str, Row]]:
    """Every record of this repository by its number there, archived ones too."""
    return {
        r["external_id"]: (kind, r)
        for kind, table in _TABLES.items()
        for r in rows(c, f"SELECT * FROM {table} WHERE project_id=? AND source_namespace=?", (p, namespace))
    }


def _place(x: Row, rules: Row) -> tuple[str | None, str]:
    """Where a new item goes, or why it goes nowhere."""
    if x["closed"] and rules["closed"] == "leave_out":
        return None, "It is closed on GitHub"
    if x["kind"] == "milestone":
        return ("milestone", "") if rules["milestones"] == "import" else (None, "Milestones are left out")
    chosen = {name: rules["labels"][name] for name in x["labels"] if name in rules["labels"]}
    places = set(chosen.values()) or {rules["others"]}
    if len(places) > 1:
        return None, f"Its labels say different things: {', '.join(chosen)}"
    place = places.pop()
    if place == "leave_out":
        return None, f"The label {', '.join(chosen)} is left out" if chosen else "None of its labels was chosen"
    return place, ""


def _compare(kind: str, row: Row, x: Row, before: Row | None) -> list[Row]:
    """The fields in which GitHub has something else than this record, if GitHub changed since the last import."""
    out = []
    ours: str | None
    shown: str | None
    for name, theirs in x["fields"].items():
        if name == "status":
            if row.get("duplicate_id"):
                continue  # only its original counts
            ours, shown = _STATE[kind][row["status"]], row["status"]
        else:
            if name == "target_date" and row["relative_days"] is not None:
                continue  # it is counted from the release here
            shown = (row[_FIELDS[kind][name]] or "").replace("\r\n", "\n").strip() or None
            ours = shown
        last = before["fields"].get(name) if before else None
        if ours == theirs or last == _mark(theirs):
            continue
        changed_here = last != _mark(ours)
        to = _STATUS[kind][theirs] if name == "status" else theirs
        # A deadline is never moved by default, whoever changed it.
        chosen = not changed_here and name != "target_date"
        out.append({"name": name, "here": shown, "github": to, "changed_here": changed_here, "suggested": chosen})
    return out


def _examine(c: sqlite3.Connection, p: str, content: str, rules: Row | None) -> tuple[Row, Row]:
    """The preview, and what the import needs to carry it out."""
    owner(c, p)
    repository, found, pulls = _read(content)
    namespace = f"github:{repository.lower()}"
    seen, last_rules = _last(c, p, namespace)
    rules = rules or last_rules
    counted = Counter(name for x in found if x["kind"] == "issue" for name in x["labels"])
    out: Row = {
        "repository": repository,
        "labels": [{"name": k, "issues": n} for k, n in sorted(counted.items(), key=lambda kv: (-kv[1], kv[0]))],
        "issues": sum(x["kind"] == "issue" for x in found),
        "milestones": sum(x["kind"] == "milestone" for x in found),
        "pull_requests": pulls,
        "rules": rules,
        "new": [],
        "changes": [],
        "left_out": [],
        "unchanged": 0,
        "kept": 0,
        "older": 0,
        "digest": None,
    }
    work: Row = {"namespace": namespace, "new": [], "changes": {}, "seen": {}}
    if rules is None:
        return out, work
    there = _existing(c, p, namespace)
    here = {i for i, (kind, row) in there.items() if kind == "milestone" and not row["archived_at"]}
    revisions = []
    for x in found:
        item, about = x["item"], {"item": x["item"], "title": x["fields"]["title"]}
        now = {"updated_at": x["updated_at"], "fields": {k: _mark(v) for k, v in x["fields"].items()}}
        if item not in there:
            kind, why = _place(x, rules)
            if kind is None:
                out["left_out"].append({**about, "reason": why})
                continue
            status = "pending" if kind == "milestone" else _STATUS[kind][x["fields"]["status"]]
            notes = list(x["notes"])
            if kind == "milestone":
                here.add(item)
                if x["closed"]:
                    notes.append("It is closed on GitHub, but here only a review can pass it")
            linked = x.get("milestone") if kind == "task" and x.get("milestone") in here else None
            day = x["fields"].get("target_date")
            out["new"].append(
                {**about, "type": kind, "status": status, "milestone": linked, "target_date": day, "notes": notes}
            )
            work["new"].append((kind, status, linked, x))
            work["seen"][item] = now
            continue
        kind, row = there[item]
        before = seen.get(item)
        if row["archived_at"]:
            out["left_out"].append({**about, "reason": "It was archived here"})
        elif before and x["updated_at"] < before["updated_at"]:
            out["older"] += 1
        else:
            work["seen"][item] = now
            fields = _compare(kind, row, x, before)
            if fields:
                notes = list(x["notes"])
                if kind == "issue" and row["verification"] and any(f["name"] == "status" for f in fields):
                    notes.append(f"The status from GitHub replaces the verification here: “{row['verification']}”")
                out["changes"].append({**about, "title": row["title"], "type": kind, "fields": fields, "notes": notes})
                work["changes"][item] = (kind, row, x)
                revisions.append((item, row["revision"]))
            elif _differs(kind, row, x):
                out["kept"] += 1
            else:
                out["unchanged"] += 1
    work["seen"] = {k: v for k, v in work["seen"].items() if seen.get(k) != v}
    asked = [p, namespace, rules, found, out["new"], out["changes"], out["left_out"], revisions, out["older"]]
    out["digest"] = hashlib.sha256(json.dumps(asked).encode()).hexdigest()
    return out, work


def _differs(kind: str, row: Row, x: Row) -> bool:
    return bool(_compare(kind, row, x, None))


def preview(c: sqlite3.Connection, p: str, content: str, rules: Row | None) -> Row:
    """What an import would do with each item. Changes nothing. Without rules, those of the last import are used; if
    there was none, the answer only says what is in the file."""
    return _examine(c, p, content, rules)[0]


# The import -----------------------------------------------------------------


def _closed(x: Row) -> str:
    """What GitHub says about the end of the work. Nobody is said to have checked it."""
    why = " as a duplicate" if x["duplicate"] else " as not planned" if x["fields"]["status"] == "not_planned" else ""
    when = f" on {x['closed_on']}" if x["closed_on"] else ""
    return f"Closed on GitHub{why}{when}."


def _create(c: sqlite3.Connection, p: str, namespace: str, kind: str, status: str, linked: str | None, x: Row) -> None:
    columns = {_FIELDS[kind][k]: v for k, v in x["fields"].items() if k != "status"}
    d: Row = {
        "id": uid(),
        "project_id": p,
        "external_id": x["item"],
        "source_namespace": namespace,
        "status": status,
        **columns,
    }
    if kind == "milestone":
        d["acceptance_criteria"] = d["acceptance_criteria"] or ""
        d.update(gates.target({"target_date": d["target_date"]}))
    elif kind == "issue":
        d.update(severity="unrated", verification=_closed(x) if status in issues.CLOSED else None)
    else:
        # No audit event "task.completed": the work was not done in the week of the import.
        d["completion_note"] = _closed(x) if status == "done" else None
        if linked:
            sql = "SELECT id FROM milestones WHERE project_id=? AND source_namespace=? AND external_id=?"
            d["milestone_id"] = c.execute(sql, (p, namespace, linked)).fetchone()[0]
    insert(c, _TABLES[kind], d)


def _change(c: sqlite3.Connection, p: str, kind: str, row: Row, x: Row, names: list[str]) -> None:
    """Through the same rules as an edit by hand."""
    d = {_FIELDS[kind][k]: x["fields"][k] for k in names if k != "status"}
    if "status" in names:
        d["status"] = _STATUS[kind][x["fields"]["status"]]
        if kind == "issue":
            d["verification"] = _closed(x) if d["status"] in issues.CLOSED else None
        elif d["status"] == "done" and not (row["completion_note"] or "").strip():
            d["completion_note"] = _closed(x)
    i, rev = row["id"], row["revision"]
    if kind == "issue":
        issues.edit(c, p, i, rev, d)
    elif kind == "task":
        tasks.change_task(c, p, i, rev, d, via="github")
    else:
        old = current(c, "milestones", i, p, rev)
        if "acceptance_criteria" in d:
            d["acceptance_criteria"] = d["acceptance_criteria"] or ""
        if "target_date" in d:
            month = {} if d["target_date"] else {"target_month": old["target_month"]}
            d.update(gates.resolve_target(c, p, {"target_date": d["target_date"], **month}, old))
        update(c, "milestones", i, p, rev, d)


def commit(c: sqlite3.Connection, p: str, content: str, rules: Row, digest: str, take: list[str]) -> Row:
    """Import exactly what the preview showed, all of it or nothing. `take` names the fields to take from GitHub, such
    as "#12:title"; every other difference stays as it is here."""
    found, work = _examine(c, p, content, rules)
    if found["digest"] != digest:
        fail("The file or the project changed since the check. Check the file again", 409)
    if not found["new"] and not found["changes"]:
        fail("There is nothing new to import")
    offered = {f"{x['item']}:{f['name']}" for x in found["changes"] for f in x["fields"]}
    if not offered.issuperset(take):
        fail("A chosen change is not in the preview", field="take")
    made: Counter[str] = Counter()
    for kind, status, linked, x in work["new"]:
        _create(c, p, work["namespace"], kind, status, linked, x)
        made[kind] += 1
    updated = []
    for item, (kind, row, x) in work["changes"].items():
        names = [k for k in x["fields"] if f"{item}:{k}" in take]
        if not names:
            continue
        try:
            _change(c, p, kind, row, x, names)
        except ApiError as e:
            fail(
                f"{item} “{row['title']}” cannot be changed: {e.message}. Keep what is here, or change it by hand",
                field="take",
            )
        updated.append({"item": item, "type": kind, "id": row["id"], "fields": names})
    kept = {"repository": found["repository"], "rules": rules, "seen": work["seen"]}
    insert(
        c,
        "imports",
        {
            "id": uid(),
            "project_id": p,
            "source_namespace": work["namespace"],
            "digest": digest,
            "source_json": json.dumps(kept, ensure_ascii=False),
            "source_version": VERSION,
        },
    )
    done = {"issues": made["issue"], "tasks": made["task"], "milestones": made["milestone"]}
    audit(c, p, "github.imported", "project", p, repository=found["repository"], digest=digest, updated=updated, **done)
    return {**done, "updated": len(updated)}
