"""Gate review rules (F4), the release gate's check of asset rights (D-047), critical issues (D-055) and the release
checklist (D-062), and target dates (LC-08a, LC-08d)."""

from launch_control.errors import fail
from launch_control.services import release_checks
from launch_control.services.assets import without_rights
from launch_control.services.issues import critical
from launch_control.services.projects import release_gate
from launch_control.services.release import due_date, release_day, target_columns

REVIEW_FIELDS = ("status", "evidence", "review_note")


REVIEW_ONLY = "Gate status, evidence and review note change only through a review (Review on the Roadmap)."


NAMED = 5  # records in a message


def release_override(c, p, i, b):
    """What the review b of milestone i records about assets without cleared rights (D-047), unresolved critical
    issues (D-055) and waived release checks (D-062). Passing the release gate with any of the first two is refused,
    unless a reason is given that covers each of them as it is now. Each of the two has its own reason. A required
    check that is open is always refused: its own waiver is where the reason belongs."""
    settings = c.execute("SELECT settings_json FROM projects WHERE id=?", (p,)).fetchone()
    checks = b.decision == "passed" and release_gate(settings) == i
    unchecked = release_checks.blocking(c, p) if checks else []
    if unchecked:
        names = ", ".join(f"“{x['title']}”" for x in unchecked[:NAMED])
        more = f" and {len(unchecked) - NAMED} more" if len(unchecked) > NAMED else ""
        fail(
            f"Required release checks are still open: {names}{more}. On the Release page, do or waive each of them first"
        )
    waived = release_checks.waived(c, p) if checks else []
    assets = _covered(
        without_rights(c, p) if checks else [],
        b.asset_reason,
        b.accepted_assets,
        field="asset_reason",
        name="name",
        state="rights_status",
        heading="Assets without cleared rights",
        what="assets",
        idle="A reason about assets is only for passing the release gate while assets are without cleared rights",
        remedy="Clear their rights on the Assets page",
    )
    issues = _covered(
        critical(c, p) if checks else [],
        b.issue_reason,
        b.accepted_issues,
        field="issue_reason",
        name="title",
        state="status",
        heading="Unresolved critical issues",
        what="critical issues",
        idle="A reason about critical issues is only for passing the release gate while there are unresolved ones",
        remedy="Resolve them on the Issues page",
    )
    return {
        **({"asset_reason": b.asset_reason, "unresolved_assets": assets} if assets else {}),
        **({"issue_reason": b.issue_reason, "critical_issues": issues} if issues else {}),
        **({"waived_checks": waived} if waived else {}),
    }


def _covered(found, reason, accepted, *, field, name, state, heading, what, idle, remedy):
    """What is kept of the found records, once the reason is known to cover every one of them."""

    def named(records):
        names = [f"“{r[name]}” ({r[state].replace('_', ' ')})" for r in records[:NAMED]]
        return ", ".join(names) + (f" and {len(records) - NAMED} more" if len(records) > NAMED else "")

    if not found:
        if reason:
            fail(f"{idle}. Clear this field", field=field)
        return []
    if not reason:
        fail(f"{heading}: {named(found)}. {remedy}, or give a reason to pass the release gate anyway", field=field)
    unseen = [r for r in found if accepted.get(r["id"]) != r["revision"]]
    if unseen:
        fail(f"The reason does not cover {what} that are new or changed: {named(unseen)}. Reload and review again", 409)
    return [{k: r[k] for k in ("id", name, state)} for r in found]


def target(b, old=None):
    """Target day and month as columns, for the request fields b on top of the stored milestone (old). The day is
    the same target, known more precisely: the month follows from it, and the two may never disagree."""
    stored = old or {"target_month": None, "target_date": None}
    day, month = (b[k] if k in b else stored[k] for k in ("target_date", "target_month"))
    if day and b.get("target_date") and not b.get("target_month"):
        month = day[:7]
    if day and month != day[:7]:
        fail(f"The target month does not match the target day {day}. Change or clear the day", field="target_month")
    return {"target_month": month, "target_date": day}


def counted_target(c, p, days):
    """The target of a milestone counted from the release: none while the release day is not known."""
    return target_columns(due_date(release_day(c, p), days))


def resolve_target(c, p, b, old=None):
    """The target columns for the request fields b of a new milestone or an edit of old. As for tasks (D-041), a
    target that contradicts relative_days is refused, never replaced."""
    stored = old or {"relative_days": None, "target_month": None, "target_date": None}
    days = b.get("relative_days", stored["relative_days"])
    extra = {"relative_days": days} if days != stored["relative_days"] else {}
    if days is None:
        return {**extra, **(target(b, old) if old is None or "target_month" in b or "target_date" in b else {})}
    wanted = counted_target(c, p, days) if extra else {k: stored[k] for k in ("target_month", "target_date")}
    plain = stored["relative_days"] is None
    given = {k: b[k] if k in b else (stored[k] if plain else v) for k, v in wanted.items()}
    if given != wanted and not (extra and not any(given.values())):
        wrong = [k for k in ("target_date", "target_month") if given[k] != wanted[k]]
        fail(
            "This milestone is counted from the release, so its target cannot be set by hand. Clear the target month "
            "and day, or clear the days from release",
            field=next((k for k in wrong if given[k]), wrong[0]),  # the one that was filled in
        )
    return {**extra, **wanted}
