"""What the rows of a project file must look like (LC-17, D-066).

A project file can come from anywhere, so every value is checked before it is stored: what passes can be read by every
page, and nothing in it becomes a link, a file name or a reference that the app itself would not have made. The rules are
not stricter than that. A project made by this app must always be importable, so limits of the forms, such as the length
of a title, are not repeated here.

Every column of the schema has a rule. A test fails when a migration adds one without it."""

import datetime
import json
import re
from typing import Any, Callable, NamedTuple, get_args

from pydantic import ValidationError

from launch_control import schemas
from launch_control.responses import AssetReviewOut, ReviewOut, WeekFigures
from launch_control.schemas import AiAnswer, FeedbackPatch, GithubRules, PostFields
from launch_control.services import analyses, attachments, feedback, marketing
from launch_control.services.money import MAX_MINOR, NO_MINOR_UNITS

Row = dict[str, Any]
Tables = dict[str, list[Row]]


class Invalid(Exception):
    """Why a file cannot be imported, in words for the user."""


class Rule(NamedTuple):
    """`ok` is only asked about values that are there. `needed`: the app never leaves it empty."""

    ok: Callable[[Any], bool]
    what: str
    needed: bool = False


def needed(rule: Rule) -> Rule:
    return rule._replace(needed=True)


# Values ---------------------------------------------------------------------

_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_SHA = re.compile(r"[0-9a-f]{64}")
_MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")


def _time(form: str, length: int) -> Callable[[Any], bool]:
    """A real day or time in exactly this form, in the years the app knows."""

    def ok(v: Any) -> bool:
        if not isinstance(v, str) or len(v) != length:
            return False
        try:
            return 1900 <= datetime.datetime.strptime(v, form).year < 2200
        except ValueError:
            return False

    return ok


_is_day, _is_utc = _time("%Y-%m-%d", 10), _time("%Y-%m-%dT%H:%M:%SZ", 20)


def _matches(pattern: re.Pattern[str]) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, str) and pattern.fullmatch(v) is not None


def _whole(low: int, high: int) -> Rule:
    return Rule(lambda v: type(v) is int and low <= v <= high, f"a whole number from {low} to {high}")


def _one_of(choices: Any) -> Rule:
    known = get_args(choices)
    return Rule(lambda v: v in known, f"one of {', '.join(known)}")


def _link(v: Any) -> bool:
    try:
        return v == "" or (isinstance(v, str) and schemas._web_address(v) == v)
    except ValueError:
        return False


def _loaded(v: Any) -> Any:
    """The value of a JSON column. SQLite reads these columns too, and it knows no NaN."""

    def refuse(_: str) -> None:
        raise ValueError

    try:
        return json.loads(v, parse_constant=refuse)
    except (TypeError, ValueError, RecursionError):
        return None


def _texts(v: Any) -> bool:
    found = _loaded(v)
    return isinstance(found, list) and all(isinstance(x, str) for x in found)


ID = Rule(_matches(_UUID), "an ID")
TEXT = Rule(lambda v: isinstance(v, str), "text")
NAME = needed(TEXT)
DAY = Rule(_is_day, "a day")
MONTH = Rule(_matches(_MONTH), "a month")
UTC = Rule(_is_utc, "a time in UTC")
DAY_OR_UTC = Rule(lambda v: _is_day(v) or _is_utc(v), "a day or a time in UTC")
STAMP = Rule(_time("%Y-%m-%d %H:%M:%S", 19), "a time")
LINK = Rule(_link, "a web address")
NUMBER = Rule(lambda v: type(v) in (int, float) and abs(v) < 1e16, "a number")
SHA = needed(Rule(_matches(_SHA), "a checksum"))
TEXTS = Rule(_texts, "a list of texts")
RECORD = Rule(lambda v: isinstance(_loaded(v), dict), "a JSON object")
FLAG = _whole(0, 1)
RANK = _whole(-1_000_000, 1_000_000)
REVISION = needed(_whole(1, 2**53))
MINUTES = _whole(0, 10_000_000)
DAYS = _whole(-3_650, 3_650)
DEGREE = _whole(1, 5)
CURRENCY = Rule(
    lambda v: (isinstance(v, str) and re.fullmatch(r"[A-Z]{3}", v) is not None and v not in NO_MINOR_UNITS),
    "a currency",
)
AMOUNT = _whole(-MAX_MINOR, MAX_MINOR)
BUDGET = _whole(0, 10**17)  # an import takes it in major units

# Every table except projects and the two that only join has these.
_RECORD = {
    "id": needed(ID),
    "project_id": needed(ID),
    "external_id": TEXT,
    "source_namespace": NAME,
    "created_at": needed(STAMP),
    "updated_at": needed(STAMP),
    "revision": REVISION,
    "archived_at": STAMP,
}

RULES: dict[str, dict[str, Rule]] = {
    "projects": {
        "id": needed(ID),
        "external_id": TEXT,
        "name": NAME,
        "studio": TEXT,
        "engine": TEXT,
        "platforms_json": TEXTS,
        "team_size": _whole(1, 10_000),
        "stage": TEXT,
        "currency": needed(CURRENCY),
        "budget_min_minor": BUDGET,
        "budget_max_minor": BUDGET,
        "budget_minor": BUDGET,
        "release_start_month": MONTH,
        "release_end_month": MONTH,
        "preferred_release_month": MONTH,
        "actual_release_date": DAY,
        "planned_release_date": DAY,
        "north_star": TEXT,
        "settings_json": RECORD,
        "notes_json": TEXTS,
        "created_at": STAMP,
        "updated_at": STAMP,
        "revision": REVISION,
        "archived_at": STAMP,
    },
    "milestones": {
        **_RECORD,
        "title": NAME,
        "acceptance_criteria": NAME,
        "status": needed(_one_of(schemas.GateStatus)),
        "target_month": MONTH,
        "target_date": DAY,
        "actual_date": DAY,
        "evidence": TEXT,
        "review_note": TEXT,
        "relative_days": DAYS,
    },
    "months": {**_RECORD, "month": needed(MONTH), "phase": NAME, "objective": NAME},
    "recurrences": {
        **_RECORD,
        "title": NAME,
        "cadence": NAME,
        "interval_days": _whole(1, 3_650),
        "anchor_date": DAY,
        "workstream": TEXT,
        "acceptance_criteria": TEXT,
    },
    "tasks": {
        **_RECORD,
        "title": NAME,
        "description": TEXT,
        "workstream": TEXT,
        "priority": needed(_one_of(schemas.Priority)),
        "status": needed(_one_of(schemas.TaskStatus)),
        "planning_month": MONTH,
        "due_date": DAY,
        "relative_days": DAYS,
        "estimate_minutes": MINUTES,
        "acceptance_criteria": TEXT,
        "completion_note": TEXT,
        "blocker": TEXT,
        "parent_id": ID,
        "milestone_id": ID,
        "recurrence_id": ID,
        "occurrence_key": TEXT,
        "pinned_rank": RANK,
    },
    "events": {
        **_RECORD,
        "title": NAME,
        "start_date": DAY,
        "end_date": DAY,
        "start_utc": UTC,
        "end_utc": UTC,
        "timezone": TEXT,
        "relative_days": DAYS,
        "kind": TEXT,
        "notes": TEXT,
    },
    "allocations": {**_RECORD, "category": NAME, "amount_minor": needed(_whole(0, MAX_MINOR))},
    "expenses": {
        **_RECORD,
        "date": needed(DAY),
        "vendor": TEXT,
        "category": NAME,
        "amount_minor": needed(AMOUNT),
        "excluded": needed(FLAG),
        "purpose": TEXT,
        "original_currency": CURRENCY,
        "original_amount_minor": AMOUNT,
        "conversion_note": TEXT,
    },
    "assets": {
        **_RECORD,
        "name": NAME,
        "kind": TEXT,
        "path_hint": TEXT,
        "origin": TEXT,
        "model_version": TEXT,
        "source_url": LINK,
        "license": TEXT,
        "rights_status": needed(_one_of(schemas.RightsStatus)),
        "attribution": TEXT,
        "review_note": TEXT,
        "provenance_json": RECORD,
    },
    "risks": {
        **_RECORD,
        "title": NAME,
        "likelihood": DEGREE,
        "impact": DEGREE,
        "mitigation": TEXT,
        "trigger": TEXT,
        "owner": TEXT,
        "review_date": DAY,
        "status": needed(_one_of(schemas.RiskStatus)),
        "rationale": TEXT,
    },
    "resources": {
        **_RECORD,
        "title": NAME,
        "body_markdown": TEXT,
        "source_url": LINK,
        "source_date": DAY,
        "filename": TEXT,
        "tags_json": TEXTS,
    },
    "resource_versions": {**_RECORD, "resource_id": needed(ID), "body_markdown": NAME},
    "weekly_reviews": {
        **_RECORD,
        "week_start": needed(DAY),
        "accomplishments": TEXT,
        "blockers": TEXT,
        "lessons": TEXT,
        "priorities_json": TEXTS,
        "rest_plan": TEXT,
        "snapshot_json": RECORD,
        "minutes_worked": MINUTES,
    },
    "decisions": {
        **_RECORD,
        "question": NAME,
        "alternatives": TEXT,
        "rationale": TEXT,
        "decision": TEXT,
        "evidence": TEXT,
        "decision_date": DAY,
        "revisit_date": DAY,
        "supersedes_id": ID,
    },
    "campaigns": {
        **_RECORD,
        "title": NAME,
        "objective": TEXT,
        "start_date": DAY,
        "end_date": DAY,
        "status": needed(_one_of(schemas.CampaignStatus)),
    },
    "content_items": {
        **_RECORD,
        "title": NAME,
        "campaign_id": ID,
        "concept": TEXT,
        "status": needed(_one_of(schemas.ContentStatus)),
    },
    "posts": {
        **_RECORD,
        "content_id": needed(ID),
        "platform": NAME,
        "scheduled_at": DAY_OR_UTC,
        "published_at": DAY,
        "url": LINK,
        "results_json": RECORD,
        "timezone": TEXT,
    },
    "creators": {
        **_RECORD,
        "name": NAME,
        "platform": TEXT,
        "contact": TEXT,
        "fit_note": TEXT,
        "ai_policy": needed(_one_of(schemas.AiPolicy)),
        "policy_source": TEXT,
        "policy_checked_date": DAY,
        "opted_out": needed(FLAG),
    },
    "outreach": {
        **_RECORD,
        "creator_id": needed(ID),
        "date": DAY,
        "channel": TEXT,
        "message": TEXT,
        "response": TEXT,
        "followup_date": DAY,
    },
    "playtests": {
        **_RECORD,
        "build": TEXT,
        "tester_code": TEXT,
        "consent_note": TEXT,
        "hypothesis": TEXT,
        "observed": TEXT,
        "reported": TEXT,
        "duration_minutes": MINUTES,
        "replay": FLAG,
        "rating": DEGREE,
        "session_date": DAY,
    },
    "issues": {
        **_RECORD,
        "title": NAME,
        "severity": needed(_one_of(schemas.IssueSeverity)),
        "reproduction": TEXT,
        "expected": TEXT,
        "actual": TEXT,
        "build": TEXT,
        "platform": TEXT,
        "status": needed(_one_of(schemas.IssueStatus)),
        "verification": TEXT,
        "duplicate_id": ID,
    },
    "feedback": {
        **_RECORD,
        "source": NAME,
        "source_id": TEXT,
        "url": LINK,
        "received_at": DAY,
        "build": TEXT,
        "language": TEXT,
        "original_text": NAME,
        "author_label": TEXT,
        "visibility": needed(_one_of(schemas.Visibility)),
        "content_hash": TEXT,
    },
    "analyses": {
        **_RECORD,
        "feedback_id": needed(ID),
        "provider": NAME,
        "model_version": TEXT,
        "prompt_version": TEXT,
        "result_json": needed(RECORD),
        "disposition": NAME,  # its values depend on who made it: see _analysis
    },
    "themes": {**_RECORD, "title": NAME, "description": TEXT, "status": TEXT},
    "metrics": {
        **_RECORD,
        "metric": NAME,
        "observed_date": needed(DAY),
        "value": NUMBER,
        "denominator": NUMBER,
        "unit": NAME,
        "source": NAME,
        "notes": TEXT,
    },
    "release_checks": {
        **_RECORD,
        "title": NAME,
        "required": FLAG,
        "status": _one_of(schemas.ReleaseCheckStatus),
        "evidence": TEXT,
        "waiver_note": TEXT,
        "milestone_id": ID,
        "kind": needed(_one_of(schemas.ReleaseCheckKind)),
        "relative_days": DAYS,
    },
    "time_sessions": {
        **_RECORD,
        "task_id": ID,
        "started_at": needed(DAY_OR_UTC),
        "ended_at": UTC,
        "duration_minutes": MINUTES,
        "notes": TEXT,
    },
    "attachments": {
        **_RECORD,
        "sha256": SHA,
        "filename": NAME,
        "mime": needed(Rule(lambda v: v in attachments.EXTENSIONS, "a kind of file that can be attached")),
        "size_bytes": needed(_whole(0, 10**9)),
    },
    "entity_links": {
        **_RECORD,
        "from_type": NAME,
        "from_id": needed(ID),
        "to_type": NAME,
        "to_id": needed(ID),
        "relation": NAME,
    },
    "imports": {**_RECORD, "digest": NAME, "source_json": NAME, "source_version": TEXT, "imported_at": STAMP},
    "audit_events": {**_RECORD, "action": NAME, "entity_type": TEXT, "entity_id": ID, "detail_json": needed(RECORD)},
    "task_dependencies": {
        "project_id": needed(ID),
        "task_id": needed(ID),
        "predecessor_id": needed(ID),
        "waiver_note": TEXT,
    },
    "feedback_themes": {"project_id": needed(ID), "feedback_id": needed(ID), "theme_id": needed(ID)},
}

# The table that each kind of record in entity_links is in.
LINKED = {
    "asset": "assets",
    "attachment": "attachments",
    "content": "content_items",
    "decision": "decisions",
    "expense": "expenses",
    "feedback": "feedback",
    "issue": "issues",
    "milestone": "milestones",
    "playtest": "playtests",
    "resource": "resources",
    "risk": "risks",
    "task": "tasks",
}
# Columns with IDs inside their JSON. The other JSON columns hold only what the user wrote.
WITH_IDS = ("settings_json", "detail_json", "snapshot_json")
# A record can name another of its kind, but never in a circle.
_CHAINS = {"tasks": "parent_id", "issues": "duplicate_id", "decisions": "supersedes_id"}


# Rules about more than one column --------------------------------------------


def _expense(r: Row) -> str | None:
    both = (r["original_currency"] is None) == (r["original_amount_minor"] is None)
    return None if both else "an amount in another currency needs that currency"


def _post(r: Row) -> str | None:
    if _is_utc(r["scheduled_at"]) != (r["timezone"] is not None):
        return "a planned time needs a time zone, and a planned day has none"
    results = _loaded(r["results_json"]) if r["results_json"] else {}
    if not set(results) <= set(marketing.RESULTS):
        return "its results have a field this version does not know"
    PostFields.model_validate({"platform": "any", **results})
    return None


def _event(r: Row) -> str | None:
    if (r["start_date"] is None) == (r["start_utc"] is None):
        return "an event has either days or times"
    return None


def _playtest(r: Row) -> str | None:
    """The report counts the testers of the sessions that took place."""
    return (
        "a session that took place needs the code of its tester" if r["session_date"] and not r["tester_code"] else None
    )


def _session(r: Row) -> str | None:
    if r["ended_at"] is not None and (not _is_utc(r["started_at"]) or r["ended_at"] < r["started_at"]):
        return "it ends before it starts"
    if r["duration_minutes"] is None and (r["ended_at"] is not None or not _is_utc(r["started_at"])):
        return "the time worked is missing"
    return None


def _analysis(r: Row) -> str | None:
    """Its result is spread over the report it belongs to, so it must not have other fields."""
    result = _loaded(r["result_json"])
    if r["source_namespace"] == feedback.MANUAL:
        if r["external_id"] != r["feedback_id"]:
            return "a review belongs to the report it names"
        if not set(result) <= set(feedback.BLANK):
            return "its result has a field this version does not know"
        FeedbackPatch.model_validate({**result, "status": r["disposition"], "revision": 1})
    elif r["source_namespace"] == analyses.PASTED:
        AiAnswer.model_validate(result)
        if r["disposition"] not in get_args(schemas.Disposition) or r["prompt_version"] is None:
            return "it is not a suggestion this version knows"
    return None


def _attachment(r: Row) -> str | None:
    safe = attachments.safe_name(r["filename"], r["mime"], "file") == r["filename"]
    return None if safe else "its file name is not safe"


def _review(r: Row) -> str | None:
    snapshot = _loaded(r["snapshot_json"]) if r["snapshot_json"] else None
    if snapshot is not None:
        if not _is_utc(snapshot.get("finished_at")):
            return "its figures do not say when they were taken"
        WeekFigures.model_validate(snapshot.get("figures"))
    return None


def _import(r: Row) -> str | None:
    """Only what a later import from GitHub is compared with is read again."""
    if r["source_namespace"].startswith("github:"):
        kept = _loaded(r["source_json"])
        GithubRules.model_validate(kept["rules"])
        for x in kept["seen"].values():
            if not isinstance(x["updated_at"], str) or not isinstance(x["fields"], dict):
                return "what it keeps of GitHub cannot be read"
    return None


def _audit(r: Row) -> str | None:
    detail = _loaded(r["detail_json"])
    if r["action"] == "milestone.reviewed":
        ReviewOut.model_validate({**detail, "at": r["created_at"]})
    elif r["action"] in ("asset.reviewed", "asset.reopened"):
        names = [f["filename"] for f in detail.get("evidence", [])]
        AssetReviewOut.model_validate({**detail, "evidence": names, "at": r["created_at"]})
    return None


_ROWS: dict[str, Callable[[Row], str | None]] = {
    "expenses": _expense,
    "posts": _post,
    "events": _event,
    "playtests": _playtest,
    "time_sessions": _session,
    "analyses": _analysis,
    "attachments": _attachment,
    "weekly_reviews": _review,
    "imports": _import,
    "audit_events": _audit,
}


def _where(table: str, n: int) -> str:
    return f"{table.replace('_', ' ')}, entry {n}"


def _check_rows(table: str, found: list[Row]) -> None:
    rules, whole = RULES[table], _ROWS.get(table)
    for n, r in enumerate(found, 1):
        for column, rule in rules.items():
            v = r[column]
            if rule.needed if v is None else not rule.ok(v):
                raise Invalid(f"{_where(table, n)}: {column} is not {rule.what}")
        if whole:
            try:
                why = whole(r)
            except ValidationError as e:
                where = ".".join(str(x) for x in e.errors(include_input=False, include_url=False)[0]["loc"])[:100]
                why = f"its stored {where or 'data'} cannot be read"
            except (KeyError, TypeError, AttributeError):
                why = "its stored data cannot be read"
            if why:
                raise Invalid(f"{_where(table, n)}: {why}")


def _check_chains(tables: Tables) -> None:
    for table, column in _CHAINS.items():
        above = {r["id"]: r[column] for r in tables[table]}
        clear: set[str | None] = {None}
        for start in above:
            path: set[str | None] = set()
            at: str | None = start
            while at not in clear:
                if at in path:
                    raise Invalid(f"{table}: {column} goes round in a circle")
                path.add(at)
                at = above.get(at or "")
            clear |= path


def check(project: Row, tables: Tables) -> None:
    """Raise Invalid unless every row can be stored and read. References between tables that SQLite knows are checked
    by SQLite; these are the others."""
    _check_rows("projects", [project])
    for table, found in tables.items():
        _check_rows(table, found)
        for n, r in enumerate(found, 1):
            if r["project_id"] != project["id"]:
                raise Invalid(f"{_where(table, n)}: it belongs to another project")
    _check_chains(tables)
    ids = {kind: {r["id"] for r in tables[table]} for kind, table in LINKED.items()}
    for n, r in enumerate(tables["entity_links"], 1):
        for end in ("from", "to"):
            if r[f"{end}_id"] not in ids.get(r[f"{end}_type"], ()):
                raise Invalid(f"{_where('entity_links', n)}: it links to a record that is not in the file")
    gate = (_loaded(project["settings_json"]) if project["settings_json"] else {}).get("release_gate_id")
    if gate is not None and gate not in ids["milestone"]:
        raise Invalid("the release gate is not in the file")
