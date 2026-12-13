"""Milestone (gate) routes."""

import json, datetime
from fastapi import APIRouter


from launch_control.errors import fail
from launch_control.pagination import MAX_LIMIT, Cursor, Limit, page
from launch_control.repository import audit, current, db, insert, project, require, uid, update, write_tx
from launch_control.responses import CreatedOut, MilestoneOut, Page, ReviewedOut, ReviewOut, SavedOut
from launch_control.schemas import GateStatus, MilestoneIn, MilestonePatch, ReviewIn
from launch_control.services.common import title
from launch_control.services.gates import REVIEW_FIELDS, REVIEW_ONLY, counted_target, release_override, resolve_target
from launch_control.services.release import add_tentative


router = APIRouter()


@router.get("/api/v1/projects/{p}/milestones", response_model=Page[MilestoneOut])
def list_gates(p: str, status: GateStatus | None = None, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Milestones in plan order: by target day or month (a month counts as its last day, unscheduled last),
    then as created or imported."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        out = page(
            c,
            name="milestones",
            columns="*",
            source="milestones",
            where="project_id=? AND archived_at IS NULL" + (" AND status=?" if status else ""),
            args=[p] + ([status] if status else []),
            keys=[
                ("(target_month IS NULL)", int),
                ("coalesce(target_date,target_month||'-99','')", str),
                ("rowid", int),
            ],
            cursor=cursor,
            limit=limit,
        )
        add_tentative(c, p, out["items"], "target_date")
        return out


@router.post("/api/v1/projects/{p}/milestones", status_code=201, response_model=CreatedOut)
def add_gate(p: str, body: MilestoneIn):
    b = body.model_dump()
    if b["status"] != "pending" or b["evidence"] is not None or b["review_note"] is not None:
        fail(REVIEW_ONLY, field=next(k for k in REVIEW_FIELDS if b[k] not in (None, "pending")))
    i = uid()
    with db() as c:
        write_tx(c)
        project(c, p)
        insert(
            c,
            "milestones",
            dict(
                id=i,
                project_id=p,
                title=title(b.get("title")),
                acceptance_criteria=b.get("acceptance_criteria", ""),
                **resolve_target(c, p, b),
            ),
        )
    return {"id": i}


@router.patch("/api/v1/projects/{p}/milestones/{i}", response_model=SavedOut)
def edit_gate(p: str, i: str, body: MilestonePatch):
    """Partial update of the planning fields (title, acceptance criteria, target). The review
    fields may be resent unchanged, but changing them is refused: a gate changes state only through
    a recorded review (F4)."""
    d = body.model_dump(exclude_unset=True)
    rev = d.pop("revision")
    if "title" in d:
        d["title"] = title(d["title"])
    with db() as c:
        write_tx(c)
        project(c, p)
        old = current(c, "milestones", i, p, rev)
        for k in REVIEW_FIELDS:
            if k in d:
                if d.pop(k) != old[k]:
                    fail(REVIEW_ONLY, field=k)
        when = resolve_target(c, p, d, old)
        d = {k: v for k, v in d.items() if k not in ("target_month", "target_date", "relative_days")}
        d.update((k, v) for k, v in when.items() if v != old[k])
        return {"ok": True, "revision": update(c, "milestones", i, p, rev, d)}


@router.post(
    "/api/v1/projects/{p}/milestones/{i}/review", response_model=ReviewedOut, response_model_exclude_unset=True
)
def review_gate(p: str, i: str, body: ReviewIn):
    """Record a gate decision (spec §8). Every decision needs a note; passing also needs evidence, and passing the
    project's release gate while assets are without cleared rights or critical issues are unresolved needs a reason that
    covers them (D-047, D-055). It is refused while a required release check is open (D-062).
    A passed gate keeps its target; when a review takes the pass back, a target counted from the release takes up
    the current release day, and the answer says so. Each review appends a `milestone.reviewed` audit event, so the history is never overwritten."""
    with db() as c:
        write_tx(c)
        project(c, p)
        old = current(c, "milestones", i, p, body.revision)
        evidence = body.evidence if body.evidence is not None else old["evidence"]
        if body.decision == "passed" and not (evidence or "").strip():
            fail("Evidence is required to pass a gate", field="evidence")
        override = release_override(c, p, i, body)
        if body.decision != "passed":
            actual = None
        elif old["status"] == "passed" and old["actual_date"]:
            actual = old["actual_date"]  # a re-review keeps the date it was first passed
        else:
            actual = datetime.date.today().isoformat()
        d = dict(status=body.decision, evidence=evidence, review_note=body.review_note, actual_date=actual)
        moved: dict[str, str | None] = {}
        if old["status"] == "passed" != body.decision and old["relative_days"] is not None:
            when = counted_target(c, p, old["relative_days"])
            moved = when if when["target_date"] != old["target_date"] else {}
        rev = update(c, "milestones", i, p, body.revision, {**d, **moved}, touch=True)
        audit(c, p, "milestone.reviewed", "milestone", i, previous_status=old["status"], **d, **moved, **override)
    out = {"ok": True, "revision": rev, "status": body.decision, "actual_date": actual}
    return {**out, "new_target_date": moved["target_date"]} if moved else out


@router.get("/api/v1/projects/{p}/milestones/{i}/reviews", response_model=Page[ReviewOut])
def gate_reviews(p: str, i: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """The review history of a gate, newest first (from the append-only audit log)."""
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        require(c, "milestones", i, p)
        out = page(
            c,
            name="reviews",
            columns="created_at,detail_json",
            source="audit_events",
            where="project_id=? AND entity_type='milestone' AND entity_id=? AND action='milestone.reviewed'",
            args=[p, i],
            keys=[("(-rowid)", int)],
            cursor=cursor,
            limit=limit,
        )
    out["items"] = [
        dict(json.loads(r["detail_json"]), at=r["created_at"].replace(" ", "T") + "Z") for r in out["items"]
    ]
    return out
