"""Templates (LC-19a, D-072): a generic project to start from, shipped with the app in templates/.

A template is a short JSON file: the records of a project, with readable keys in place of IDs and only the columns it
fills. It becomes a project file (format v2) in memory, through an empty database of the version it names, so that the
schema fills in every other column, and the file goes through every check of an import (portable.read). The project's
own details come from the form of a new project, never from the template.

Every use is a new project with new IDs and today's times. Nothing in a template has a day: dates are counted from the
release, which the user plans."""

import hashlib
import io
import json
import pathlib
import re
import sqlite3
import uuid
import zipfile
from contextlib import closing
from typing import Any

from launch_control import state
from launch_control.errors import fail
from launch_control.logs import log
from launch_control.migrations import load_migrations
from launch_control.repository import audit, db, insert, write_tx
from launch_control.services import portable
from launch_control.services.portable_rules import Row, Tables
from launch_control.services.projects import columns, read_project

FORMAT, VERSION = "launch-control-template", 1
_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# A fixed namespace, so that the same key always gives the same ID inside the file. An import replaces them all.
_KEYS = uuid.UUID("6f1f3c1e-2b0a-4c55-9d43-1f6b2f0c7a10")
_PLACEHOLDER = {"name": "Template", "currency": "USD"}  # replaced by what the user enters


class TemplateError(Exception):
    """A template that this version cannot use: a fault of the program, not of the user."""


def folder() -> pathlib.Path:
    return state.ROOT / "templates"


def _load(path: pathlib.Path) -> Row:
    found = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(found, dict) or found.get("format") != FORMAT or found.get("version") != VERSION:
        raise TemplateError(f"{path.name}: not a template of version {VERSION}")
    for key in ("name", "description"):
        if not isinstance(found.get(key), str) or not found[key]:
            raise TemplateError(f"{path.name}: it has no {key}")
    if not isinstance(found.get("tables"), dict):
        raise TemplateError(f"{path.name}: it has no tables")
    return found


def available() -> dict[str, Row]:
    """The templates of this version, by the name of their file without .json, in that order."""
    out = {}
    for path in sorted(folder().glob("*.json")):
        if _NAME.fullmatch(path.stem):
            out[path.stem] = _load(path)
    return out


def _id(key: str) -> str:
    return str(uuid.uuid5(_KEYS, key))


def _rows(template: Row) -> tuple[Row, Tables]:
    """The project and every table, as an export of that database version has them."""
    made_with = template.get("database_version")
    steps = load_migrations()
    if type(made_with) is not int or not 1 <= made_with <= len(steps):
        raise TemplateError("it names no database version that this program knows")
    keys = {r["id"] for found in template["tables"].values() for r in found if "id" in r}
    gate = template.get("release_gate")
    if gate is not None and gate not in keys:
        raise TemplateError(f"its release gate {gate} is not one of its records")
    p = _id("project")
    project = {"id": p, **_PLACEHOLDER}
    if gate is not None:
        project["settings_json"] = json.dumps({"release_gate_id": _id(gate)})

    def row(r: Row) -> Row:
        out: Row = {"project_id": p}
        for k, v in r.items():
            if k == "project_id":
                raise TemplateError("a record names its project")
            if (k == "id" or k.endswith("_id")) and v is not None:
                if v not in keys:
                    raise TemplateError(f"{v} is not one of its records")
                v = _id(v)
            out[k] = v
        return out

    with closing(sqlite3.connect(":memory:", isolation_level=None)) as c:
        c.row_factory = sqlite3.Row
        for step in steps[:made_with]:
            for sql in step.statements:
                c.execute(sql)
        c.execute("BEGIN")
        insert(c, "projects", project)
        for table, found in template["tables"].items():
            for r in found:  # only the columns it names: the schema fills in the others, and today's times
                try:
                    insert(c, table, row(r))
                except sqlite3.Error as e:
                    raise TemplateError(f"{table}: {e}") from None
        if c.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise TemplateError("a record refers to another one that is not in it")
        stored, tables = read_project(c, p)
    return {"made_with": made_with, "project": stored}, tables


def project_file(name: str) -> io.BytesIO:
    """The template as a project file (format v2), made now."""
    template = available().get(name)
    if template is None:
        fail("This template does not exist", 404)
    head, tables = _rows(template)
    data = portable._dumps(
        {
            "schema_version": portable.VERSION,
            "database_version": head["made_with"],
            "projects": [head["project"]],
            "tables": tables,
        }
    )
    manifest = {
        "format": portable.FORMAT,
        "version": portable.VERSION,
        "exported_at": head["project"]["created_at"].replace(" ", "T") + "Z",
        "project_ids": [head["project"]["id"]],
        "files": [{"path": portable.DATA, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}],
        "includes_attachments": True,
        "missing_files": [],
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(portable.DATA, data)
        z.writestr(portable.MANIFEST, json.dumps(manifest, indent=1))
    return out


def summary(name: str, template: Row) -> Row:
    """What the list of templates shows: the counts are of the records a new project gets."""
    counts = {t: len(found) for t, found in template["tables"].items() if found}
    return {"id": name, "name": template["name"], "description": template["description"], "counts": counts}


def create(name: str, b: dict[str, Any]) -> str:
    """A new project from the template, with the details of the form b (those of POST /projects). All of it or
    nothing. Nothing that is here changes, so no backup is taken, as for a new blank project."""
    a = portable.read(project_file(name))  # every check of an import
    project, tables = portable.with_new_ids(a.project, a.tables)
    project = {**project, **columns(b, project)}  # the template's other settings, such as its release gate, stay
    p = project["id"]
    with db() as c:
        write_tx(c)
        portable.add(c, project, tables)
        audit(c, p, "project.created_from_template", "project", p, template=name, digest=a.sha)
    log.info("project %s created from template %s", p, name)
    return p
