"""Task and dependency routes."""

import datetime
from typing import Annotated, Literal
from fastapi import APIRouter, Query


from launch_control.errors import fail
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import audit, current, db, insert, project, uid, update, write_tx
from launch_control.responses import CreatedOut, DependencySavedOut, Page, TaskOut, TaskSavedOut
from launch_control.schemas import CompleteIn, DependencyIn, TaskIn, TaskPatch, TaskStatus
from launch_control.services.common import month, title
from launch_control.services import task_list
from launch_control.services.release import CLOSED, resolve_due
from launch_control.services.tasks import (
    change_task,
    check_completion,
    check_parent,
    check_parent_open,
    check_predecessors,
    set_dependencies,
    task_values,
)


router = APIRouter()


# The user's local date decides what is overdue. The server runs on the user's own machine, so its date is the
# default; a client may send its own.
Today = Annotated[datetime.date | None, Query()]


@router.get("/api/v1/projects/{p}/tasks", response_model=Page[TaskOut])
def list_tasks(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status: TaskStatus | None = None,
    is_open: Annotated[bool | None, Query(alias="open")] = None,
    blocked: bool | None = None,
    relative: bool | None = None,
    sort: Literal["next", "created", "release"] = "next",
    today: Today = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Tasks in the order to work on them (sort=next: pinned, overdue, priority, due date), as created, or by
    days from the release (sort=release). relative=true lists only tasks counted from the release.

    q searches what the user wrote: titles, notes, criteria and external ids. open=true leaves out done and
    canceled tasks."""
    with db() as c:
        c.execute("BEGIN")  # one read snapshot for the count, the page and its dependencies
        project(c, p)
        return task_list.list_tasks(
            c,
            p,
            q=q,
            status=status,
            is_open=is_open,
            blocked=blocked,
            relative=relative,
            sort=sort,
            today=today or datetime.date.today(),
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/tasks/{i}", response_model=TaskOut)
def get_task(p: str, i: str, today: Today = None):
    with db() as c:
        c.execute("BEGIN")
        project(c, p)
        return task_list.get_task(c, p, i, today or datetime.date.today())


@router.post("/api/v1/projects/{p}/tasks", status_code=201, response_model=CreatedOut)
def add_task(p: str, body: TaskIn):
    b = body.model_dump()
    i = uid()
    d = task_values(b)
    with db() as c:
        write_tx(c)
        project(c, p)
        resolve_due(c, p, d)
        if d["parent_id"]:
            check_parent(c, p, i, d["parent_id"])
            if d["status"] not in CLOSED:
                check_parent_open(c, p, d["parent_id"], field="parent_id")
        insert(c, "tasks", dict(id=i, project_id=p, **d))
        set_dependencies(c, p, i, b["dependencies"], new=True)
        if d["status"] == "done":
            check_completion(c, i, dict(d, project_id=p))
            audit(c, p, "task.completed", "task", i, via="create", completion_note=d["completion_note"], waived=[])
    return {"id": i}


@router.patch("/api/v1/projects/{p}/tasks/{i}", response_model=TaskSavedOut, response_model_exclude_unset=True)
def edit_task(p: str, i: str, body: TaskPatch):
    """Partial update (F1): only keys present are written; omitted fields and edges are untouched."""
    d = body.model_dump(exclude_unset=True)
    rev = d.pop("revision")
    deps, waivers, rationale = d.pop("dependencies", None), d.pop("waivers", None), d.pop("rationale", None)
    if "title" in d:
        d["title"] = title(d["title"])
    if "planning_month" in d:
        d["planning_month"] = month(d["planning_month"])
    with db() as c:
        write_tx(c)
        project(c, p)
        return change_task(c, p, i, rev, d, deps, waivers, rationale)


@router.post("/api/v1/projects/{p}/tasks/{i}/complete", response_model=TaskSavedOut, response_model_exclude_unset=True)
def complete_task(p: str, i: str, body: CompleteIn):
    """Mark a task done (spec §8): evidence, open subtasks and each predecessor (done or waived) are
    validated in one transaction; waivers in the body are recorded first."""
    d = {"status": "done"}
    if body.completion_note is not None:
        d["completion_note"] = body.completion_note
    with db() as c:
        write_tx(c)
        project(c, p)
        if current(c, "tasks", i, p, body.revision)["status"] == "done":
            fail("This task is already done", field="status")
        return change_task(c, p, i, body.revision, d, waivers=body.waivers, via="complete")


@router.post("/api/v1/projects/{p}/tasks/{i}/dependencies", status_code=201, response_model=DependencySavedOut)
def add_dependency(p: str, i: str, body: DependencyIn):
    """Make task i depend on predecessor_id. Bumps the task's revision."""
    pred = body.predecessor_id
    with db() as c:
        write_tx(c)
        project(c, p)
        t = current(c, "tasks", i, p, body.revision)
        if c.execute(
            "SELECT 1 FROM task_dependencies WHERE project_id=? AND task_id=? AND predecessor_id=?", (p, i, pred)
        ).fetchone():
            fail("This task already depends on that predecessor", code="invalid_reference", field="predecessor_id")
        check_predecessors(c, p, i, [pred], field="predecessor_id")
        insert(c, "task_dependencies", dict(project_id=p, task_id=i, predecessor_id=pred))
        if t["status"] == "done":
            check_completion(c, i, t)
        rev = update(c, "tasks", i, p, body.revision, {}, touch=True)
    return {"task_id": i, "predecessor_id": pred, "revision": rev}


@router.delete("/api/v1/projects/{p}/tasks/{i}/dependencies/{pred}", response_model=DependencySavedOut)
def remove_dependency(p: str, i: str, pred: str, revision: Annotated[int, Query(ge=1)]):
    """Remove one predecessor edge of task i (revision as a query parameter). Bumps the task's revision."""
    with db() as c:
        write_tx(c)
        project(c, p)
        current(c, "tasks", i, p, revision)
        if not c.execute(
            "DELETE FROM task_dependencies WHERE project_id=? AND task_id=? AND predecessor_id=?", (p, i, pred)
        ).rowcount:
            fail("Dependency not found", 404)
        rev = update(c, "tasks", i, p, revision, {}, touch=True)
    return {"task_id": i, "predecessor_id": pred, "revision": rev}
