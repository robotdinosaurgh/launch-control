"""Assets and the rights to use them (LC-10a, D-046).

Where an asset came from never decides whether it may be used: rights_status changes only through a recorded
review. It goes back by itself in one direction only, from cleared to needs_review, when what was reviewed changes."""

import json
import sqlite3
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, insert, require, rows, uid, update, utc_now
from launch_control.services import attachments, links
from launch_control.services.budget import active, owner

Row = dict[str, Any]
MAX_EVIDENCE = 20  # files per asset
EVIDENCE = attachments.Holder("assets", "asset", "evidence", "evidence files", text=True)
# A clearance is about these: another version, source or license is another question.
REVIEWED = ("origin", "model_version", "source_url", "license")
SEARCHED = ("name", "kind", "path_hint", "attribution", "review_note", *REVIEWED)


def complete(c: sqlite3.Connection, p: str, assets: list[Row]) -> list[Row]:
    """Add to each asset its evidence files and linked tasks."""
    ids = [a["id"] for a in assets]
    evidence = attachments.listed(c, EVIDENCE, p, ids)
    tasks = links.tasks(c, p, "asset", ids)
    return [{**a, "evidence": evidence[a["id"]], "tasks": tasks[a["id"]]} for a in assets]


def list_assets(
    c: sqlite3.Connection,
    p: str,
    *,
    q: str | None,
    rights: str | None,
    unresolved: bool | None,
    cursor: str | None,
    limit: int,
) -> Row:
    """Assets without cleared rights first, then as created."""
    owner(c, p)
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if rights:
        where.append("rights_status=?")
        args.append(rights)
    if unresolved is not None:
        where.append(f"rights_status{'<>' if unresolved else '='}'cleared'")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="assets",
        columns="*",
        source="assets",
        where=" AND ".join(where),
        args=args,
        keys=[("(rights_status='cleared')", int), ("rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = complete(c, p, out["items"])
    return out


def without_rights(c: sqlite3.Connection, p: str) -> list[Row]:
    """Every asset without cleared rights, as the release gate checks them (D-047)."""
    return rows(
        c,
        "SELECT id,name,rights_status,revision FROM assets"
        " WHERE project_id=? AND archived_at IS NULL AND rights_status<>'cleared' ORDER BY rowid",
        (p,),
    )


def get(c: sqlite3.Connection, p: str, i: str) -> Row:
    owner(c, p)
    found = rows(c, "SELECT * FROM assets WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
    if not found:
        fail("Record not found", 404)
    return complete(c, p, found)[0]


def add(c: sqlite3.Connection, p: str, b: Row) -> str:
    """A new asset has unknown rights, whatever is entered about where it came from."""
    owner(c, p)
    i: str = uid()
    insert(c, "assets", {"id": i, "project_id": p, **{k: v for k, v in b.items() if k != "task_ids"}})
    links.set_tasks(c, p, "asset", i, b["task_ids"])
    return i


def reopen(c: sqlite3.Connection, p: str, row: Row, changed: list[str]) -> Row:
    """The columns that take back a clearance: none when the asset is not cleared or nothing reviewed changed."""
    if row["rights_status"] != "cleared" or not changed:
        return {}
    audit(c, p, "asset.reopened", "asset", row["id"], previous_status="cleared", status="needs_review", changed=changed)
    return {"rights_status": "needs_review"}


def edit(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> Row:
    owner(c, p)
    row = active(c, "assets", i, p, rev)
    linked = "task_ids" in b and links.set_tasks(c, p, "asset", i, b["task_ids"])
    d = {k: v for k, v in b.items() if k != "task_ids" and v != row[k]}
    back = reopen(c, p, row, [k for k in REVIEWED if k in d])
    new = update(c, "assets", i, p, rev, {**d, **back}, touch=linked)
    return {"ok": True, "revision": new, "reopened": bool(back)}


def archive(c: sqlite3.Connection, p: str, i: str, rev: int) -> int:
    """Archived, not deleted. An archived asset is no longer an open question, so the audit log keeps its state."""
    owner(c, p)
    row = active(c, "assets", i, p, rev)
    new = update(c, "assets", i, p, rev, {"archived_at": utc_now()})
    audit(c, p, "asset.archived", "asset", i, name=row["name"], rights_status=row["rights_status"])
    return new


def review(c: sqlite3.Connection, p: str, i: str, rev: int, decision: str, note: str) -> Row:
    """Record the user's decision on the rights, together with what it was based on."""
    owner(c, p)
    row = active(c, "assets", i, p, rev)
    if decision == "cleared" and not row["license"]:
        fail("Enter the license or permission on the asset before clearing it", field="decision")
    evidence = [{k: f[k] for k in ("filename", "sha256")} for f in attachments.listed(c, EVIDENCE, p, [i])[i]]
    new = update(c, "assets", i, p, rev, {"rights_status": decision, "review_note": note}, touch=True)
    detail = {k: row[k] for k in REVIEWED}
    before = row["rights_status"]
    audit(
        c,
        p,
        "asset.reviewed",
        "asset",
        i,
        previous_status=before,
        status=decision,
        review_note=note,
        evidence=evidence,
        **detail,
    )
    return {"ok": True, "revision": new, "rights_status": decision}


def history(c: sqlite3.Connection, p: str, i: str, cursor: str | None, limit: int) -> Row:
    """Every change of the rights, newest first (from the append-only audit log)."""
    owner(c, p)
    require(c, "assets", i, p)
    out = page(
        c,
        name="asset_reviews",
        columns="created_at,detail_json",
        source="audit_events",
        where="project_id=? AND entity_type='asset' AND entity_id=? AND action IN ('asset.reviewed','asset.reopened')",
        args=[p, i],
        keys=[("(-rowid)", int)],
        cursor=cursor,
        limit=limit,
    )
    items = []
    for r in out["items"]:
        d = json.loads(r["detail_json"])
        names = [f["filename"] for f in d.get("evidence", [])]
        items.append({**d, "evidence": names, "at": r["created_at"].replace(" ", "T") + "Z"})
    return {**out, "items": items}


def add_evidence(c: sqlite3.Connection, p: str, i: str, filename: str, data: bytes) -> str:
    """The asset's revision goes up: a review must not be recorded by someone who has not seen this file."""
    new = attachments.add(c, EVIDENCE, p, i, filename, data, MAX_EVIDENCE)
    update(c, "assets", i, p, get(c, p, i)["revision"], {}, touch=True)
    return new


def remove_evidence(c: sqlite3.Connection, p: str, i: str, rev: int) -> Row:
    new, asset = attachments.remove(c, EVIDENCE, p, i, rev)
    row = rows(c, "SELECT * FROM assets WHERE project_id=? AND id=?", (p, asset))[0]
    back = reopen(c, p, row, ["evidence"])
    update(c, "assets", asset, p, row["revision"], back, touch=True)
    return {"ok": True, "revision": new, "reopened": bool(back)}
