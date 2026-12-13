"""Phase I import (LC-07): archive checks, source validation and the import itself."""

import collections, json, hashlib, io, zipfile, re
from decimal import Decimal
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, StringConstraints


from launch_control.errors import ApiError, fail
from launch_control.repository import audit, insert, uid
from launch_control.schemas import Id, Month, OptionalId, Title
from launch_control.services.money import NO_MINOR_UNITS, exponent, too_precise
from launch_control.services.tasks import graph


# Phase I import (LC-07, GA-8) ----------------------------------------------------
# Three layers of checks, all before anything is written:
#   1. the archive: entry names, sizes, symlinks; one optional top-level folder is accepted;
#   2. the source document: shape and types (PhaseOneSource), with unknown fields kept and reported;
#   3. references between records (import_data): duplicate ids, gates, dependencies, cycles.
# The duplicate check uses a digest of a canonical form (sorted-key project.json plus the guides),
# so repacking the same content does not create a second project (F10). Imported gates start
# pending and imported done tasks start not started, because Phase I has no evidence (D-019).

PHASE1 = "phase1"


CANONICAL_FORMAT = "launch-control/phase1-canonical/1"


GUIDE_NAME = re.compile(r"0[1-8]_\w+\.md")


GATE_STATES = ("pending", "ready_for_review", "passed", "deferred", "failed")


def strict(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            fail(f"Duplicate JSON key “{k}” in project.json")
        d[k] = v
    return d


def no_constants(name):
    fail(f"project.json contains {name}, which is not valid JSON")


def exact_float(text):
    """JSON number hook: refuse a number that a float cannot hold exactly as written (D-029), so no
    amount is rounded silently while parsing. Values stay floats, so the canonical digest is unchanged."""
    value = float(text)
    if Decimal(text) != Decimal(repr(value)):
        fail(f"project.json contains the number {text}, which has more precision than can be stored")
    return value


def unsafe_name(name):
    return not name or name in (".", "..") or any(ch in name for ch in "/\\:")


def unsafe_entry(name):
    fail(f"Unsafe archive entry: {name[:200]}")


def archive_entries(z):
    """Map entry name -> ZipInfo. Accepts either a flat archive or one wrapped in a single top-level
    folder (what Windows "Send to > Compressed folder" makes). Entries in subfolders below that are
    kept under their relative path ("sub/file.md"): they are never imported, only reported as not
    imported (D-031). Every path part must be safe, and folder entries are skipped."""
    infos = z.infolist()
    names = [x.filename for x in infos]
    if len(names) != len(set(names)) or len(names) > 100 or sum(x.file_size for x in infos) > 25_000_000:
        fail("Archive limits exceeded (at most 100 unique entries and 25 MB in total)")
    tops = {n.split("/", 1)[0] for n in names}
    prefix = tops.pop() + "/" if len(tops) == 1 and all("/" in n for n in names) else ""
    if prefix and unsafe_name(prefix[:-1]):
        unsafe_entry(prefix)
    entries = {}
    for x in infos:
        name = x.filename[len(prefix) :]
        if (x.external_attr >> 16) & 0o170000 == 0o120000 or x.file_size > 5_000_000:
            unsafe_entry(x.filename)
        if x.is_dir():
            if any(unsafe_name(part) for part in name.rstrip("/").split("/")) and name:
                unsafe_entry(x.filename)
            continue  # folders hold nothing to import
        if any(unsafe_name(part) for part in name.split("/")):
            unsafe_entry(x.filename)
        entries[name] = x
    return entries


def load_import(archive):
    """Return (source text, source dict, guides, ignored file names, digest of the raw archive bytes)."""
    import base64

    try:
        raw = base64.b64decode(archive, validate=True)
        z = zipfile.ZipFile(io.BytesIO(raw))
        entries = archive_entries(z)
        if "project.json" not in entries:
            fail("The archive has no project.json")
        text = z.read(entries["project.json"]).decode("utf-8-sig")
        src = json.loads(text, object_pairs_hook=strict, parse_constant=no_constants, parse_float=exact_float)
        guides = {n: z.read(x).decode("utf-8") for n, x in entries.items() if GUIDE_NAME.fullmatch(n)}
        ignored = sorted(n for n in entries if n != "project.json" and n not in guides)
    except (KeyError, ValueError, zipfile.BadZipFile, UnicodeError, TypeError, EOFError, NotImplementedError):
        fail("Invalid Phase I archive")
    if not isinstance(src, dict) or src.get("schema_version") != "1.0":
        fail("Unsupported source version (expected schema_version “1.0”)", field="schema_version")
    return text, src, guides, ignored, hashlib.sha256(raw).hexdigest()


def canonical_digest(src, guides):
    """SHA-256 of the content that is imported: key order, whitespace and ZIP packing do not count."""
    doc = {"format": CANONICAL_FORMAT, "source": src, "guides": guides}
    text = json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Source(BaseModel):
    # Unknown fields are allowed, kept in the stored source text and reported as warnings.
    model_config = ConfigDict(extra="allow", strict=True)


SrcText = Annotated[str, StringConstraints(strict=True, max_length=20_000)]


SrcShort = Annotated[str, StringConstraints(strict=True, max_length=200)]


SrcWorkstream = Optional[Annotated[str, StringConstraints(strict=True, max_length=100)]]


SrcMonth = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]


Money = Annotated[float, Field(strict=True, ge=0, le=1e13, allow_inf_nan=False)]


Hours = Annotated[float, Field(strict=True, ge=0, le=166_666, allow_inf_nan=False)]


class SrcProject(Source):
    id: Id
    name: Title
    studio: Optional[SrcShort]
    currency: Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Z]{3}$")]
    budget_min: Money
    budget_max: Money
    release_window: Annotated[list[SrcMonth], Field(min_length=2, max_length=2)]
    preferred_release: Month
    engine: Optional[SrcShort]
    platforms: Annotated[list[SrcShort], Field(max_length=50)]
    north_star: Optional[SrcText]


class SrcGate(Source):
    id: Id
    title: Title
    acceptance_criteria: SrcText
    status: Annotated[str, StringConstraints(strict=True, max_length=100)]


class SrcMonthRow(Source):
    month: SrcMonth
    phase: SrcShort
    objective: SrcText


class SrcTask(Source):
    id: Id
    project_id: Id
    month: Month
    workstream: SrcWorkstream
    title: Title
    acceptance_criteria: Optional[SrcText]
    dependencies: Annotated[list[Id], Field(max_length=500)]
    priority: Literal["P0", "P1", "P2", "P3"]
    estimated_hours: Optional[Hours]
    status: Literal["not_started", "in_progress", "blocked", "done", "canceled"]
    gate: OptionalId  # empty string means none


class SrcRecurrence(Source):
    id: Id
    title: Title
    cadence: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=500)]
    workstream: SrcWorkstream
    acceptance_criteria: Optional[SrcText]


class PhaseOneSource(Source):
    schema_version: Literal["1.0"]
    project: SrcProject
    milestones: Annotated[list[SrcGate], Field(max_length=1_000)]
    months: Annotated[list[SrcMonthRow], Field(max_length=1_000)]
    tasks: Annotated[list[SrcTask], Field(max_length=20_000)]
    recurring_tasks: Annotated[list[SrcRecurrence], Field(max_length=1_000)]
    notes: Annotated[list[SrcText], Field(max_length=1_000)]


def parse_source(src):
    """Validate the source document; errors name the field, for example tasks.3.priority."""
    from pydantic import ValidationError

    try:
        return PhaseOneSource.model_validate(src)
    except ValidationError as e:
        errors = [
            {"field": ".".join(str(x) for x in err["loc"]), "message": err["msg"]}
            for err in e.errors(include_url=False)[:50]
        ]
        raise ApiError(422, "The Phase I source has invalid fields", "validation", errors) from None


ROW_GROUPS = ("milestones", "months", "tasks", "recurring_tasks")


def source_warnings(s, ignored):
    """Preview warnings: unknown fields, statuses imported differently, and files that are not imported."""
    found = collections.Counter(f"{k}" for k in s.model_extra or {})
    found.update(f"project.{k}" for k in s.project.model_extra or {})
    for group in ROW_GROUPS:
        for row in getattr(s, group):
            found.update(f"{group}[].{k}" for k in row.model_extra or {})
    out = [
        {
            "code": "unknown_field",
            "field": f,
            "count": n,
            "message": f"Unknown field {f} ({n}×) is kept in the import record but not used.",
        }
        for f, n in sorted(found.items())
    ]
    for i, g in enumerate(s.milestones):
        if g.status != "pending":
            known = "" if g.status in GATE_STATES else "unrecognised "
            out.append(
                {
                    "code": "gate_status_reset",
                    "field": f"milestones.{i}.status",
                    "message": f"Gate {g.id} has {known}status “{g.status}” in the source; it is imported "
                    "as pending. Use Review to record evidence and a decision.",
                }
            )
    for i, t in enumerate(s.tasks):
        if t.status == "done":
            out.append(
                {
                    "code": "task_status_reset",
                    "field": f"tasks.{i}.status",
                    "message": f"Task {t.id} is done in the source but has no completion note; it is imported "
                    "as not started.",
                }
            )
    if ignored:
        out.append(
            {
                "code": "ignored_files",
                "files": ignored,
                "message": "Not imported: " + ", ".join(ignored[:10]) + (" …" if len(ignored) > 10 else ""),
            }
        )
    return out


def minor_units(amount, currency, field):
    """Major units to integer minor units with the currency exponent, exactly; extra decimals are refused."""
    scaled = Decimal(repr(amount)).scaleb(exponent(currency))
    if scaled != scaled.to_integral_value():
        fail(too_precise(currency), field=field)
    return int(scaled)


def project_budget(a):
    """(min, max) in minor units for a source project, or a 422 naming the field (D-029)."""
    if a.currency in NO_MINOR_UNITS:
        fail(f"{a.currency} is not a currency that budgets can use", field="project.currency")
    if a.budget_min > a.budget_max:
        fail("budget_min is greater than budget_max", field="project.budget_min")
    return (
        minor_units(a.budget_min, a.currency, "project.budget_min"),
        minor_units(a.budget_max, a.currency, "project.budget_max"),
    )


def next_month(m):
    """The YYYY-MM after m."""
    year, month = int(m[:4]), int(m[5:])
    return f"{year + month // 12:04d}-{month % 12 + 1:02d}"


def import_data(c, s, guides, digest, text):
    """Insert the validated source as a new project. Any failure raises, and the caller rolls back."""
    p = uid()
    a = s.project
    budget_min_minor, budget_max_minor = project_budget(a)
    if a.release_window[0] > a.release_window[1]:
        fail("release_window ends before it starts", field="project.release_window")
    insert(
        c,
        "projects",
        dict(
            id=p,
            external_id=a.id,
            name=a.name,
            studio=a.studio,
            engine=a.engine,
            platforms_json=json.dumps(a.platforms),
            currency=a.currency,
            budget_min_minor=budget_min_minor,
            budget_max_minor=budget_max_minor,
            release_start_month=a.release_window[0],
            release_end_month=a.release_window[1],
            preferred_release_month=a.preferred_release,
            north_star=a.north_star,
            notes_json=json.dumps(s.notes),
        ),
    )
    gates, months, recurrences, tasks = {}, set(), set(), {}
    for i, x in enumerate(s.milestones):
        if x.id in gates:
            fail(f"Duplicate gate id {x.id}", field=f"milestones.{i}.id")
        gates[x.id] = uid()
        # Phase I has no evidence or review notes, so every gate starts pending (D-019).
        insert(
            c,
            "milestones",
            dict(
                id=gates[x.id],
                project_id=p,
                external_id=x.id,
                source_namespace=PHASE1,
                title=x.title,
                acceptance_criteria=x.acceptance_criteria,
                status="pending",
            ),
        )
        if x.status != "pending":
            audit(c, p, "milestone.imported", "milestone", gates[x.id], source_status=x.status, status="pending")
    for i, x in enumerate(s.months):
        if x.month in months:
            fail(f"Duplicate month {x.month}", field=f"months.{i}.month")
        if i and x.month != next_month(s.months[i - 1].month):
            # Spec 02: months are consecutive YYYY-MM values covering the planning horizon (D-031).
            fail(f"Months must be consecutive: {x.month} follows {s.months[i - 1].month}", field=f"months.{i}.month")
        months.add(x.month)
        insert(
            c,
            "months",
            dict(
                id=uid(),
                project_id=p,
                external_id=x.month,
                source_namespace=PHASE1,
                month=x.month,
                phase=x.phase,
                objective=x.objective,
            ),
        )
    for i, x in enumerate(s.recurring_tasks):
        if x.id in recurrences:
            fail(f"Duplicate recurring task id {x.id}", field=f"recurring_tasks.{i}.id")
        recurrences.add(x.id)
        insert(
            c,
            "recurrences",
            dict(
                id=uid(),
                project_id=p,
                external_id=x.id,
                source_namespace=PHASE1,
                title=x.title,
                cadence=x.cadence,
                workstream=x.workstream,
                acceptance_criteria=x.acceptance_criteria,
            ),
        )
    for i, x in enumerate(s.tasks):
        if x.id in tasks:
            fail(f"Duplicate task id {x.id}", field=f"tasks.{i}.id")
        if x.project_id != a.id:
            fail(f"Task {x.id} belongs to another project", field=f"tasks.{i}.project_id")
        if x.month and x.month not in months:
            fail(f"Task {x.id} is planned for {x.month}, which is not in the months list", field=f"tasks.{i}.month")
        if x.gate and x.gate not in gates:
            fail(f"Task {x.id} refers to a missing gate {x.gate}", field=f"tasks.{i}.gate")
        tasks[x.id] = uid()
        # Phase I has no completion notes, so a done task starts not started (D-019).
        status = "not_started" if x.status == "done" else x.status
        insert(
            c,
            "tasks",
            dict(
                id=tasks[x.id],
                project_id=p,
                external_id=x.id,
                source_namespace=PHASE1,
                title=x.title,
                workstream=x.workstream,
                acceptance_criteria=x.acceptance_criteria,
                priority=x.priority,
                status=status,
                planning_month=x.month,
                estimate_minutes=None if x.estimated_hours is None else round(x.estimated_hours * 60),
                milestone_id=gates[x.gate] if x.gate else None,
            ),
        )
        if status != x.status:
            audit(c, p, "task.imported", "task", tasks[x.id], source_status=x.status, status=status)
    for i, x in enumerate(s.tasks):
        if len(set(x.dependencies)) != len(x.dependencies):
            fail(f"Task {x.id} lists a dependency twice", field=f"tasks.{i}.dependencies")
        for pred in x.dependencies:
            if pred not in tasks:
                fail(f"Task {x.id} depends on a missing task {pred}", field=f"tasks.{i}.dependencies")
            if pred == x.id:
                fail(f"Task {x.id} depends on itself", field=f"tasks.{i}.dependencies")
            insert(c, "task_dependencies", dict(project_id=p, task_id=tasks[x.id], predecessor_id=tasks[pred]))
    graph(c, p)
    for n, body in guides.items():
        insert(
            c,
            "resources",
            dict(
                id=uid(),
                project_id=p,
                external_id=n,
                source_namespace=PHASE1,
                title=n[3:-3].replace("_", " "),
                filename=n,
                body_markdown=body,
            ),
        )
    # The original project.json text is kept, unknown fields included (spec: preserve original source JSON).
    insert(
        c,
        "imports",
        dict(id=uid(), project_id=p, source_namespace=PHASE1, digest=digest, source_json=text, source_version="1.0"),
    )
    return p
