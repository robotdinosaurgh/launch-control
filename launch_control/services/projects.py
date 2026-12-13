"""Project settings (GB-4), ordering, archive state and the per-project export (GA-10)."""

import json, re, datetime
import unicodedata
from typing import get_args


from launch_control.errors import fail
from launch_control.logs import log
from launch_control.repository import audit, current, db, insert, project, rows, uid, update, utc_now, write_tx
from launch_control.schemas import Module
from launch_control.services.money import NO_MINOR_UNITS


def project_order(p):
    """List order (GA-10): active before archived, then name ignoring case (Unicode-aware), then creation."""
    return (int(p["archived_at"] is not None), p["name"].casefold(), p["name"], p["created_at"] or "", p["id"])


def stored(text, kind):
    """The value of a JSON column when it has the expected kind (list or dict), otherwise an empty one."""
    try:
        v = json.loads(text) if text else None
    except ValueError:
        v = None
    return v if isinstance(v, kind) else kind()


def release_gate(row):
    """The id of the milestone that checks assets (D-047), critical issues (D-055) and the release checklist (D-062),
    or None."""
    i = stored(row["settings_json"], dict).get("release_gate_id")
    return i if isinstance(i, str) else None


def project_view(row):
    """A project row with its JSON columns as the lists the API shows."""
    hidden = stored(row["settings_json"], dict).get("hidden_modules")
    return {
        **row,
        "platforms": [x for x in stored(row["platforms_json"], list) if isinstance(x, str)],
        "hidden_modules": [m for m in get_args(Module) if isinstance(hidden, list) and m in hidden],
        "release_gate_id": release_gate(row),
    }


def has_amounts(c, p, row):
    """Whether anything stored for the project is an amount in its currency. Zero is zero in every currency."""
    if any(row[k] for k in ("budget_min_minor", "budget_max_minor", "budget_minor")):
        return True
    return any(
        c.execute(f"SELECT 1 FROM {t} WHERE project_id=? AND amount_minor<>0 LIMIT 1", (p,)).fetchone()
        for t in ("allocations", "expenses")
    )


def columns(b, row=None):
    """Request fields as columns, checked together with what is stored (row) for a partial edit."""
    d = dict(b)
    if d.get("currency") in NO_MINOR_UNITS:
        fail(f"{d['currency']} is not a currency that budgets can use", field="currency")
    start, end = (d[k] if k in d else (row[k] if row else None) for k in ("release_start_month", "release_end_month"))
    if start and end and start > end and ("release_start_month" in d or "release_end_month" in d):
        fail("The release window ends before it starts", field="release_end_month")
    if "platforms" in d:
        d["platforms_json"] = json.dumps(d.pop("platforms"), ensure_ascii=False)
    settings = {k: d.pop(k) for k in ("hidden_modules", "release_gate_id") if k in d}
    if "hidden_modules" in settings:
        settings["hidden_modules"].sort()
    if settings:
        other = stored(row["settings_json"], dict) if row else {}  # other settings are kept
        d["settings_json"] = json.dumps({**other, **settings})
    return d


def create(b):
    p = uid()
    with db() as c:
        insert(c, "projects", {"id": p, **columns(b)})
    return p


def gate_title(c, p, i):
    """The title of milestone i of project p, or None."""
    sql = "SELECT title FROM milestones WHERE project_id=? AND id=? AND archived_at IS NULL"
    found = c.execute(sql, (p, i)).fetchone()
    return found["title"] if found else None


def edit(p, rev, b):
    """Write the given fields. No other record is changed: tasks, gates and dates stay as they are."""
    with db() as c:
        write_tx(c)
        project(c, p)
        row = current(c, "projects", p, None, rev)
        d = columns(b, row)
        changed = "currency" in d and d["currency"] != row["currency"]
        if changed and has_amounts(c, p, row):
            fail(
                f"This project has amounts in {row['currency']}, and changing the currency would change what they "
                "mean. Amounts are never converted.",
                409,
                field="currency",
            )
        gate = b.get("release_gate_id")
        if gate is not None and gate_title(c, p, gate) is None:
            fail("This milestone does not exist in this project", code="invalid_reference", field="release_gate_id")
        revision = update(c, "projects", p, None, rev, d)
        if "release_gate_id" in b and gate != release_gate(row):
            before, after = ({"id": i, "title": gate_title(c, p, i)} if i else None for i in (release_gate(row), gate))
            audit(c, p, "project.release_gate_changed", "project", p, before=before, after=after)
        if changed:
            audit(c, p, "project.currency_changed", "project", p, before=row["currency"], after=d["currency"])
        return revision


def set_archived(p, rev, archive):
    """Archive or unarchive project p (GA-10). Nothing is deleted: the rows stay, and archived projects
    are hidden from the list and refuse edits (404) until unarchived. Export works in either state."""
    with db() as c:
        write_tx(c)
        r = current(c, "projects", p, None, rev)
        if (r["archived_at"] is not None) == archive:
            fail("Project is already archived" if archive else "Project is not archived", 409)
        stamp = utc_now() if archive else None
        revision = update(c, "projects", p, None, rev, {"archived_at": stamp})
        audit(c, p, "project.archived" if archive else "project.unarchived", "project", p)
        log.info("project %s %s", p, "archived" if archive else "unarchived")
        return {"ok": True, "revision": revision, "archived_at": stamp}


EXPORT_FORMAT = "launch-control-project-export"


EXPORT_VERSION = 1


def project_tables(c):
    """Every table with a project_id column, so tables added by later migrations are exported too."""
    names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    return [t for t in names if any(col[1] == "project_id" for col in c.execute(f"PRAGMA table_info({t})"))]


def read_project(c, p):
    """(project row, {table: its rows}), archived rows included, in creation order. 404 if it does not exist.
    The caller opens a transaction, so that all of it is from one moment."""
    found = rows(c, "SELECT * FROM projects WHERE id=?", (p,))
    if not found:
        fail("Project not found", 404)
    tables = {}
    for t in project_tables(c):
        sql = c.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone()[0]
        order = "" if "WITHOUT ROWID" in sql else " ORDER BY rowid"
        tables[t] = rows(c, f"SELECT * FROM {t} WHERE project_id=?{order}", (p,))
    return found[0], tables


def export_filename(name, ending=".json"):
    """An ASCII file name: accents are dropped (Ü becomes U), other characters become hyphens."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:60].strip("-") or "project"
    return f"launch-control-{slug}-{datetime.date.today():%Y%m%d}{ending}"
