"""The budget of a project: what is planned per category, what was spent, and the totals (LC-09a, D-043).

Refunds are stored negative (spec §5). Excluded entries are kept apart and never count against the budget."""

import sqlite3
import unicodedata
from typing import Any

from launch_control.errors import fail
from launch_control.pagination import page
from launch_control.repository import audit, current, insert, project, rows, uid, update, utc_now
from launch_control.services.money import NO_MINOR_UNITS, to_minor, to_text

Row = dict[str, Any]
BUDGETS = ("budget", "budget_min", "budget_max")


def same_category(name: str) -> str:
    """What two spellings of one category have in common."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def owner(c: sqlite3.Connection, p: str) -> Row:
    """The project, which must be active."""
    project(c, p)
    return rows(c, "SELECT * FROM projects WHERE id=?", (p,))[0]


def active(c: sqlite3.Connection, table: str, i: str, p: str, rev: int) -> Row:
    row: Row = current(c, table, i, p, rev)
    if row["archived_at"] is not None:
        fail("Record not found", 404)
    return row


def same_currency(seen: str, currency: str) -> None:
    if seen != currency:
        fail(f"This project uses {currency}, not {seen}. Reload and try again.", 409, field="currency")


def check_currency(b: Row, currency: str) -> None:
    """An amount means something only in the currency the user saw. It may have changed in another tab."""
    if "amount" not in b:
        return
    if not b.get("currency"):
        fail("Say which currency the amount is in", field="currency")
    same_currency(b["currency"], currency)


def set_budget(c: sqlite3.Connection, p: str, rev: int, b: Row) -> int:
    project(c, p)
    row = current(c, "projects", p, None, rev)
    d = {f"{k}_minor": None if v is None else to_minor(v, row["currency"], k) for k, v in b.items()}
    low, high = ({**row, **d}[k] for k in ("budget_min_minor", "budget_max_minor"))
    if low is not None and high is not None and low > high:
        fail("The lowest budget is above the highest", field="budget_min")
    changed = {k: v for k, v in d.items() if v != row[k]}
    new = update(c, "projects", p, None, rev, changed)
    if changed:
        before = {k: row[k] for k in changed}
        audit(c, p, "budget.changed", "project", p, currency=row["currency"], before=before, after=changed)
    return new


def allocation_columns(c: sqlite3.Connection, p: str, currency: str, b: Row, i: str | None = None) -> Row:
    check_currency(b, currency)
    d: Row = {}
    if "category" in b:
        wanted = same_category(b["category"])
        for other in rows(c, "SELECT id,category FROM allocations WHERE project_id=? AND archived_at IS NULL", (p,)):
            if other["id"] != i and same_category(other["category"]) == wanted:
                fail(f"“{other['category']}” already has an allocation. Change that one instead", field="category")
        d["category"] = b["category"]
    if "amount" in b:
        d["amount_minor"] = to_minor(b["amount"], currency, "amount")
    return d


def add_allocation(c: sqlite3.Connection, p: str, b: Row) -> str:
    i: str = uid()
    insert(c, "allocations", {"id": i, "project_id": p, **allocation_columns(c, p, owner(c, p)["currency"], b)})
    return i


def edit_allocation(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    currency = owner(c, p)["currency"]
    row = active(c, "allocations", i, p, rev)
    d = allocation_columns(c, p, currency, b, i)
    new = update(c, "allocations", i, p, rev, d)
    if d.get("amount_minor", row["amount_minor"]) != row["amount_minor"]:
        audit(c, p, "allocation.amount_changed", "allocation", i, before=row["amount_minor"], after=d["amount_minor"])
    return new


def archive(c: sqlite3.Connection, p: str, table: str, i: str, rev: int) -> int:
    """Take an allocation or expense out of the budget. The row stays in backups and exports (spec §8)."""
    owner(c, p)
    row = active(c, table, i, p, rev)
    new = update(c, table, i, p, rev, {"archived_at": utc_now()})
    kind = table.removesuffix("s")
    audit(c, p, f"{kind}.archived", kind, i, amount_minor=row["amount_minor"])
    return new


def expense_view(row: Row, currency: str) -> Row:
    """An expense as it is entered: amounts without a sign, and a kind."""
    original = row["original_amount_minor"]
    return {
        **row,
        "kind": "refund" if row["amount_minor"] < 0 else "expense",
        "amount": to_text(abs(row["amount_minor"]), currency),
        "excluded": bool(row["excluded"]),
        "original_amount": None if original is None else to_text(abs(original), row["original_currency"]),
    }


def expense_columns(b: Row, currency: str) -> Row:
    """The columns for a complete set of fields."""
    amount = to_minor(b["amount"], currency, "amount")
    if not amount:
        fail("The amount must be more than zero", field="amount")
    original, paid_in = None, b["original_currency"]
    if paid_in is None and b["original_amount"] is None:
        if b["conversion_note"]:
            fail("Enter the currency and amount that were converted, or clear the note", field="conversion_note")
    elif paid_in is None:
        fail("Enter the currency that was paid in", field="original_currency")
    elif b["original_amount"] is None:
        fail(f"Enter the amount that was paid in {paid_in}", field="original_amount")
    elif paid_in == currency:
        fail(f"The project already uses {currency}: leave this blank", field="original_currency")
    elif paid_in in NO_MINOR_UNITS:
        fail(f"{paid_in} is not a currency that amounts can use", field="original_currency")
    else:
        original = to_minor(b["original_amount"], paid_in, "original_amount")
        if not original:
            fail("The amount must be more than zero", field="original_amount")
    sign = -1 if b["kind"] == "refund" else 1
    return {
        "amount_minor": sign * amount,
        "original_amount_minor": None if original is None else sign * original,
        "excluded": int(b["excluded"]),
        **{k: b[k] for k in ("date", "vendor", "category", "purpose", "original_currency", "conversion_note")},
    }


def add_expense(c: sqlite3.Connection, p: str, b: Row) -> str:
    i: str = uid()
    currency = owner(c, p)["currency"]
    check_currency(b, currency)
    insert(c, "expenses", {"id": i, "project_id": p, **expense_columns(b, currency)})
    return i


def edit_expense(c: sqlite3.Connection, p: str, i: str, rev: int, b: Row) -> int:
    """Partial update: the fields given, checked together with the stored ones."""
    currency = owner(c, p)["currency"]
    row = active(c, "expenses", i, p, rev)
    check_currency(b, currency)
    if not b:
        return rev
    d = expense_columns({**expense_view(row, currency), **b}, currency)
    new = update(c, "expenses", i, p, rev, d)
    before = {k: row[k] for k in ("amount_minor", "excluded") if row[k] != d[k]}
    if before:
        audit(c, p, "expense.amount_changed", "expense", i, before=before, after={k: d[k] for k in before})
    return new


SEARCHED = ("vendor", "category", "purpose")


def list_expenses(
    c: sqlite3.Connection, p: str, *, q: str | None, excluded: bool | None, cursor: str | None, limit: int
) -> Row:
    """Newest first."""
    currency = owner(c, p)["currency"]
    where, args = ["project_id=?", "archived_at IS NULL"], [p]
    if excluded is not None:
        where.append(f"excluded={int(excluded)}")
    if q:
        wanted = q.casefold()  # SQLite's own lower() only knows ASCII letters
        c.create_function("lc_found", -1, lambda *fields: any(wanted in f.casefold() for f in fields if f))
        where.append(f"lc_found({','.join(SEARCHED)})")
    out = page(
        c,
        name="expenses",
        columns="*",
        source="expenses",
        where=" AND ".join(where),
        args=args,
        keys=[("-CAST(strftime('%s',date) AS INTEGER)", int), ("-rowid", int)],
        cursor=cursor,
        limit=limit,
    )
    out["items"] = [expense_view(r, currency) for r in out["items"]]
    return out


def summary(c: sqlite3.Connection, p: str) -> Row:
    row = owner(c, p)
    currency = row["currency"]

    def money(minor: int | None) -> Row | None:
        return None if minor is None else {"minor": minor, "text": to_text(minor, currency)}

    def less(a: int | None, b: int) -> int | None:
        return None if a is None else a - b

    allocations = rows(
        c,
        "SELECT id,category,amount_minor,revision FROM allocations WHERE project_id=? AND archived_at IS NULL"
        " ORDER BY rowid",
        (p,),
    )
    groups: dict[str, Row] = {
        same_category(a["category"]): {"category": a["category"], "allocation": a, "spent": 0, "entries": 0}
        for a in allocations
    }
    expenses = refunds = excluded = entries = excluded_entries = 0
    for g in c.execute(
        "SELECT category,excluded,amount_minor<0,sum(amount_minor),count(*) FROM expenses"
        " WHERE project_id=? AND archived_at IS NULL GROUP BY 1,2,3 ORDER BY min(rowid)",
        (p,),
    ):
        category, is_excluded, is_refund, total, count = g
        if is_excluded:
            excluded += total
            excluded_entries += count
            continue
        entries += count
        if is_refund:
            refunds -= total
        else:
            expenses += total
        new = {"category": category, "allocation": None, "spent": 0, "entries": 0}
        group = groups.setdefault(same_category(category), new)
        group["spent"] += total
        group["entries"] += count
    allocated = sum(a["amount_minor"] for a in allocations)
    spent = expenses - refunds
    categories = []
    for _, x in sorted(groups.items()):
        a = x["allocation"]
        planned = a and a["amount_minor"]
        categories.append(
            {
                "category": x["category"],
                "allocation_id": a and a["id"],
                "allocation_revision": a and a["revision"],
                "allocated": money(planned),
                "spent": money(x["spent"]),
                "remaining": money(less(planned, x["spent"])),
                "entries": x["entries"],
            }
        )
    return {
        "currency": currency,
        "revision": row["revision"],
        **{k: money(row[f"{k}_minor"]) for k in BUDGETS},
        "allocated": money(allocated),
        "unallocated": money(less(row["budget_minor"], allocated)),
        "expenses": money(expenses),
        "refunds": money(refunds),
        "spent": money(spent),
        "remaining": money(less(row["budget_minor"], spent)),
        "entries": entries,
        "excluded": money(excluded),
        "excluded_entries": excluded_entries,
        "categories": categories,
    }


def scenario(c: sqlite3.Connection, p: str, b: Row) -> Row:
    """The budget as it is, and as it would be with another budget amount and more costs. Writes nothing."""
    now = summary(c, p)
    currency = now["currency"]
    same_currency(b["currency"], currency)

    def money(minor: int | None) -> Row | None:
        return None if minor is None else {"minor": minor, "text": to_text(minor, currency)}

    budget = now["budget"] and now["budget"]["minor"]
    new_budget = budget if b["budget"] is None else to_minor(b["budget"], currency, "budget")
    planned: dict[str, int] = {}
    names: dict[str, str] = {}
    for n, cost in enumerate(b["costs"]):
        amount = to_minor(cost["amount"], currency, f"costs.{n}.amount")
        if not amount:
            fail("The amount must be more than zero", field=f"costs.{n}.amount")
        key = same_category(cost["category"])
        names.setdefault(key, cost["category"])
        planned[key] = planned.get(key, 0) + amount

    groups = {
        same_category(x["category"]): (x["category"], x["allocated"] and x["allocated"]["minor"], x["spent"]["minor"])
        for x in now["categories"]
    }
    for key, name in names.items():
        groups.setdefault(key, (name, None, 0))

    def figures(amount: int | None, added: dict[str, int]) -> Row:
        spent = used = 0
        for key, (_, allocated, before) in groups.items():
            total = before + added.get(key, 0)
            spent += total
            used += total if allocated is None else max(allocated, total)
        return {
            "budget": money(amount),
            "spent": money(spent),
            "remaining": money(None if amount is None else amount - spent),
            "free": money(None if amount is None else amount - used),
        }

    categories = []
    for key in sorted(planned):
        name, allocated, before = groups[key]
        after = before + planned[key]
        categories.append(
            {
                "category": name,
                "allocated": money(allocated),
                "spent_now": money(before),
                "spent_then": money(after),
                "remaining_then": money(None if allocated is None else allocated - after),
            }
        )
    return {
        "currency": currency,
        "costs": money(sum(planned.values())),
        "now": figures(budget, {}),
        "then": figures(new_budget, planned),
        "categories": categories,
    }
