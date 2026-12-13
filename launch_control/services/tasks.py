"""Task rules: dependencies and cycles, completion, waivers, reopening and parents."""

import collections


from launch_control.errors import fail
from launch_control.repository import audit, current, insert, rows, update
from launch_control.services.common import month, title
from launch_control.services.release import CLOSED, resolve_due


def graph(c, p):
    """Reject a dependency cycle anywhere in project p. Kahn's algorithm with in-degree counts: O(V+E) (F9)."""
    indegree = {r[0]: 0 for r in c.execute("SELECT id FROM tasks WHERE project_id=?", (p,))}
    dependents = collections.defaultdict(list)
    for task, pred in c.execute("SELECT task_id,predecessor_id FROM task_dependencies WHERE project_id=?", (p,)):
        indegree[task] += 1
        dependents[pred].append(task)
    queue = collections.deque(k for k, n in indegree.items() if n == 0)
    ordered = 0
    while queue:
        ordered += 1
        for d in dependents[queue.popleft()]:
            indegree[d] -= 1
            if indegree[d] == 0:
                queue.append(d)
    if ordered != len(indegree):
        fail("Dependency cycle", field="dependencies")


def reaches(c, p, starts, target):
    """True if target is reachable from any of starts by following predecessor edges. O(V+E), iterative.

    Making task t depend on q closes a cycle exactly when t is already reachable from q."""
    preds = collections.defaultdict(list)
    for task, pred in c.execute("SELECT task_id,predecessor_id FROM task_dependencies WHERE project_id=?", (p,)):
        preds[task].append(pred)
    seen, stack = set(), list(starts)
    while stack:
        n = stack.pop()
        if n == target:
            return True
        if n not in seen:
            seen.add(n)
            stack.extend(preds[n])
    return False


def task_values(b):
    d = {
        k: b.get(k)
        for k in [
            "workstream",
            "due_date",
            "relative_days",
            "acceptance_criteria",
            "completion_note",
            "blocker",
            "milestone_id",
            "parent_id",
            "description",
        ]
    }
    d.update(
        title=title(b.get("title")),
        planning_month=month(b.get("planning_month")),
        priority=b.get("priority", "P1"),
        status=b.get("status", "not_started"),
        estimate_minutes=b.get("estimate_minutes"),
        pinned_rank=b.get("pinned_rank"),
    )
    if d["priority"] not in ["P0", "P1", "P2", "P3"] or d["status"] not in [
        "not_started",
        "in_progress",
        "blocked",
        "done",
        "canceled",
    ]:
        fail("Invalid status/priority")
    if d["estimate_minutes"] is not None and (type(d["estimate_minutes"]) != int or d["estimate_minutes"] < 0):
        fail("Invalid estimate")
    return d


def check_parent(c, p, i, parent):
    if parent == i:
        fail("A task cannot be its own parent", field="parent_id")
    seen = {i}
    while parent:
        if parent in seen:
            fail("Parent cycle", field="parent_id")
        seen.add(parent)
        r = c.execute("SELECT parent_id FROM tasks WHERE project_id=? AND id=?", (p, parent)).fetchone()
        if not r:
            fail("Invalid parent", field="parent_id")
        parent = r[0]


def check_parent_open(c, p, parent, field):
    """D-028: open work may not be added under a done parent (D-005 from the other side)."""
    r = c.execute("SELECT title,status FROM tasks WHERE project_id=? AND id=?", (p, parent)).fetchone()
    if r and r["status"] == "done":
        fail(f"Parent task '{r['title']}' is done. Reopen it first to add or reopen work under it.", field=field)


def check_predecessors(c, p, i, preds, field="dependencies", cycles=True):
    """422 unless every new predecessor is another task of project p and adding them closes no cycle."""
    for pred in preds:
        if pred == i:
            fail("A task cannot depend on itself", field=field)
        if not c.execute("SELECT 1 FROM tasks WHERE project_id=? AND id=?", (p, pred)).fetchone():
            fail("Predecessor not found in this project", code="invalid_reference", field=field)
    if cycles and preds and reaches(c, p, preds, i):
        fail("Dependency cycle", field=field)


def set_dependencies(c, p, i, wanted, new=False):
    """Make the predecessor set of task i exactly `wanted`. Unchanged edges are kept as they are
    (with any waiver note). Return True if anything changed. A new task has no dependents, so its
    predecessors cannot close a cycle and the walk is skipped."""
    have = {
        r[0] for r in c.execute("SELECT predecessor_id FROM task_dependencies WHERE project_id=? AND task_id=?", (p, i))
    }
    added = [x for x in wanted if x not in have]
    removed = have - set(wanted)
    for pred in removed:
        c.execute("DELETE FROM task_dependencies WHERE project_id=? AND task_id=? AND predecessor_id=?", (p, i, pred))
    check_predecessors(c, p, i, added, cycles=not new)
    for pred in added:
        insert(c, "task_dependencies", dict(project_id=p, task_id=i, predecessor_id=pred))
    return bool(added or removed)


UNWAIVED = "trim(coalesce(d.waiver_note,''))=''"


def titles(found, limit=5):
    names = ", ".join(f"\u201c{r['title']}\u201d" for r in found[:limit])
    return names + (f" and {len(found) - limit} more" if len(found) > limit else "")


def check_completion(c, i, t):
    """Rules for a done task t (F3, D-005): evidence, no open subtasks, and every predecessor
    either done or waived with a note. A canceled predecessor does not count unless waived."""
    if not (t["completion_note"] or "").strip():
        fail("Completion evidence or waiver note required", field="completion_note")
    open_subtasks = rows(
        c,
        "SELECT id,title FROM tasks WHERE project_id=? AND parent_id=? AND archived_at IS NULL"
        " AND status NOT IN ('done','canceled') ORDER BY title,id",
        (t["project_id"], i),
    )
    if open_subtasks:
        fail(f"Finish or cancel the open subtasks first: {titles(open_subtasks)}", field="status")
    unmet = rows(
        c,
        "SELECT t.id,t.title FROM task_dependencies d JOIN tasks t ON t.project_id=d.project_id AND t.id=d.predecessor_id"
        f" WHERE d.project_id=? AND d.task_id=? AND t.status!='done' AND {UNWAIVED} ORDER BY t.title,t.id",
        (t["project_id"], i),
    )
    if unmet:
        fail(f"Unfinished dependencies: {titles(unmet)}. Finish them or waive each with a note.", field="dependencies")


def waived_predecessors(c, p, i):
    """Edges of task i that are satisfied only by their waiver (the predecessor is not done)."""
    return rows(
        c,
        "SELECT d.predecessor_id,d.waiver_note FROM task_dependencies d JOIN tasks t"
        " ON t.project_id=d.project_id AND t.id=d.predecessor_id"
        f" WHERE d.project_id=? AND d.task_id=? AND t.status!='done' AND NOT {UNWAIVED} ORDER BY d.predecessor_id",
        (p, i),
    )


def apply_waivers(c, p, i, waivers):
    """Set (note) or clear (None) the waiver on existing predecessor edges of task i; audit each change.
    Return True if anything changed."""
    changed = False
    for pred, note in waivers.items():
        r = c.execute(
            "SELECT waiver_note FROM task_dependencies WHERE project_id=? AND task_id=? AND predecessor_id=?",
            (p, i, pred),
        ).fetchone()
        if not r:
            fail("Not a predecessor of this task", code="invalid_reference", field=f"waivers.{pred}")
        if r[0] == note:
            continue
        c.execute(
            "UPDATE task_dependencies SET waiver_note=? WHERE project_id=? AND task_id=? AND predecessor_id=?",
            (note, p, i, pred),
        )
        action = "dependency.waived" if note is not None else "dependency.waiver_cleared"
        audit(c, p, action, "task", i, predecessor_id=pred, waiver_note=note, previous=r[0])
        changed = True
    return changed


def affected_dependents(c, p, i):
    """Done tasks that rely on task i being done (unwaived edges): reopening i makes them inconsistent."""
    return rows(
        c,
        "SELECT t.id,t.title FROM task_dependencies d JOIN tasks t ON t.project_id=d.project_id AND t.id=d.task_id"
        f" WHERE d.project_id=? AND d.predecessor_id=? AND t.status='done' AND t.archived_at IS NULL AND {UNWAIVED}"
        " ORDER BY t.title,t.id",
        (p, i),
    )


def change_task(c, p, i, rev, d, deps=None, waivers=None, rationale=None, via="edit"):
    """Apply a partial task edit inside the caller's write transaction and return the response body.

    - Only keys in d are written; deps (if given) sets the predecessor set; waivers set or clear edge notes.
    - Completion rules run when the task becomes done, or when its evidence or edges change while done;
      an unrelated edit (title, rank) to a done task is not blocked by them.
    - Leaving done (D-004) needs a rationale when done dependents rely on this task. The dependents are
      not changed; they are listed in the error and in the response, and the reopen is audited.
    - Moving an open task under a done parent, or reopening or uncanceling a subtask of one, is refused (D-028)."""
    old = current(c, "tasks", i, p, rev)
    resolve_due(c, p, d, old)
    moved = "parent_id" in d and d["parent_id"] != old["parent_id"]
    if moved:
        check_parent(c, p, i, d["parent_id"])
    new_parent, new_status = d.get("parent_id", old["parent_id"]), d.get("status", old["status"])
    if new_parent and new_status not in CLOSED and (moved or old["status"] in CLOSED):
        check_parent_open(c, p, new_parent, field="parent_id" if moved else "status")
    edges_changed = deps is not None and set_dependencies(c, p, i, deps)
    edges_changed = apply_waivers(c, p, i, waivers or {}) or edges_changed
    new = {**old, **d}
    out = {}
    if old["relative_days"] == new["relative_days"] is not None and new["due_date"] != old["due_date"]:
        out["new_due_date"] = new["due_date"]
    reopening = old["status"] == "done" and new["status"] != "done"
    if rationale is not None and not reopening:
        fail("A rationale is only used when reopening a done task", field="rationale")
    if reopening:
        affected = affected_dependents(c, p, i)
        if affected and rationale is None:
            fail(
                f"{len(affected)} completed task(s) depend on this one: {titles(affected)}. "
                "Give a rationale to reopen it; those tasks will not be changed.",
                field="rationale",
            )
        audit(
            c, p, "task.reopened", "task", i,
            status=new["status"], rationale=rationale, affected_dependents=[r["id"] for r in affected],
        )  # fmt: skip
        out["affected_dependents"] = affected
    if new["status"] == "done" and (
        old["status"] != "done" or new["completion_note"] != old["completion_note"] or edges_changed
    ):
        check_completion(c, i, new)
        if old["status"] != "done":
            audit(
                c, p, "task.completed", "task", i,
                via=via, completion_note=new["completion_note"], waived=waived_predecessors(c, p, i),
            )  # fmt: skip
    return {"ok": True, "revision": update(c, "tasks", i, p, rev, d, touch=edges_changed), **out}
