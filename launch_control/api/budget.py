"""Budget routes: the budget and its totals, allocations and expenses (LC-09a)."""

from typing import Annotated
from fastapi import APIRouter, Query, Response


from launch_control.errors import fail
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, rows, write_tx
from launch_control.responses import BudgetOut, CreatedOut, ExpenseOut, Page, SavedOut, ScenarioOut
from launch_control.schemas import (
    AllocationIn,
    AllocationPatch,
    BudgetPatch,
    ExpenseIn,
    ExpensePatch,
    FileIn,
    ScenarioIn,
)
from launch_control.services import attachments, budget, receipts


router = APIRouter()


@router.get("/api/v1/projects/{p}/budget", response_model=BudgetOut)
def get_budget(p: str):
    """The budget with every total, worked out from the stored records in one snapshot."""
    with db() as c:
        c.execute("BEGIN")
        return budget.summary(c, p)


@router.patch("/api/v1/projects/{p}/budget", response_model=SavedOut)
def edit_budget(p: str, body: BudgetPatch):
    """Set or clear the project's budget amounts. `revision` is the project's."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": budget.set_budget(c, p, body.revision, b)}


@router.post("/api/v1/projects/{p}/budget/scenario", response_model=ScenarioOut)
def try_scenario(p: str, body: ScenarioIn):
    """What would remain with another budget or with more costs. A calculation only: nothing is saved."""
    with db() as c:
        c.execute("BEGIN")
        return budget.scenario(c, p, body.model_dump())


@router.post("/api/v1/projects/{p}/allocations", status_code=201, response_model=CreatedOut)
def add_allocation(p: str, body: AllocationIn):
    """Plan an amount for a category. A category has at most one allocation."""
    with db() as c:
        write_tx(c)
        return {"id": budget.add_allocation(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/allocations/{i}", response_model=SavedOut)
def edit_allocation(p: str, i: str, body: AllocationPatch):
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": budget.edit_allocation(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/allocations/{i}", response_model=SavedOut)
def archive_allocation(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted. Expenses in the category stay and still count."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": budget.archive(c, p, "allocations", i, revision)}


@router.get("/api/v1/projects/{p}/expenses", response_model=Page[ExpenseOut])
def list_expenses(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    excluded: Annotated[bool | None, Query()] = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Expenses and refunds, newest first. `q` searches vendor, category and purpose."""
    with db() as c:
        c.execute("BEGIN")
        out = budget.list_expenses(c, p, q=q, excluded=excluded, cursor=cursor, limit=limit)
        out["items"] = receipts.attach(c, p, out["items"])
        return out


@router.get("/api/v1/projects/{p}/expenses/{i}", response_model=ExpenseOut)
def get_expense(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        currency = budget.owner(c, p)["currency"]
        found = rows(c, "SELECT * FROM expenses WHERE project_id=? AND id=? AND archived_at IS NULL", (p, i))
        if not found:
            fail("Record not found", 404)
        return receipts.attach(c, p, [budget.expense_view(found[0], currency)])[0]


@router.post("/api/v1/projects/{p}/expenses", status_code=201, response_model=CreatedOut)
def add_expense(p: str, body: ExpenseIn):
    with db() as c:
        write_tx(c)
        return {"id": budget.add_expense(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/expenses/{i}", response_model=SavedOut)
def edit_expense(p: str, i: str, body: ExpensePatch):
    """Partial update, checked together with what is stored."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": budget.edit_expense(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/expenses/{i}", response_model=SavedOut)
def archive_expense(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it no longer counts, and stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": budget.archive(c, p, "expenses", i, revision)}


@router.post("/api/v1/projects/{p}/expenses/{i}/receipts", status_code=201, response_model=CreatedOut)
def add_receipt(p: str, i: str, body: FileIn):
    """Attach a PDF or picture of at most 8 MB, as base64."""
    data = attachments.decode(body.content)
    with db() as c:
        write_tx(c)
        return {"id": receipts.add(c, p, i, body.filename, data)}


@router.get("/api/v1/projects/{p}/receipts/{i}", response_class=Response)
def download_receipt(p: str, i: str):
    """The file, checked against its stored hash. Always a download, never shown by the browser."""
    with db() as c:
        c.execute("BEGIN")
        row, data = receipts.read(c, p, i)
    headers = {"Content-Disposition": attachments.disposition(row["filename"])}
    return Response(data, media_type="application/octet-stream", headers=headers)


@router.delete("/api/v1/projects/{p}/receipts/{i}", response_model=SavedOut)
def remove_receipt(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: the file stays stored and in backups."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": receipts.remove(c, p, i, revision)}
