"""Pydantic request models for the API (field sets mirror what the UI sends)."""

import datetime
import re
import urllib.parse
from typing import Annotated, Any, Literal, Optional
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, field_validator


from launch_control.errors import MAX_BODY


# Request models ---------------------------------------------------------------
# Field sets mirror what the UI sends. On create, omitted fields take the defaults below.


def _blank_to_none(v):
    return None if v == "" else v


Text100 = Annotated[str, StringConstraints(strict=True, max_length=100)]


Text200 = Annotated[str, StringConstraints(strict=True, max_length=200)]


Text500 = Annotated[str, StringConstraints(strict=True, max_length=500)]


Text2000 = Annotated[str, StringConstraints(strict=True, max_length=2_000)]


Text20000 = Annotated[str, StringConstraints(strict=True, max_length=20_000)]


Title = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=500)]


Month = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]],
    BeforeValidator(_blank_to_none),
]


def _real_day(v: str) -> str:
    """The pattern allows 2031-02-30; the calendar does not. The year range keeps time zone arithmetic safe."""
    try:
        year = datetime.datetime.fromisoformat(v).year
    except ValueError:
        raise ValueError("this date does not exist") from None
    if not 1900 <= year < 2200:
        raise ValueError("the year must be from 1900 to 2199")
    return v


RequiredDay = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_real_day)
]


Day = Annotated[Optional[RequiredDay], BeforeValidator(_blank_to_none)]


# Counted from the release day; negative is before it.
RelativeDays = Optional[Annotated[int, Field(strict=True, ge=-3_650, le=3_650)]]


# A time on the clock of the event's own time zone, to the minute.
LocalTime = Annotated[
    Optional[
        Annotated[
            str,
            StringConstraints(strict=True, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$"),
            AfterValidator(_real_day),
        ]
    ],
    BeforeValidator(_blank_to_none),
]


# For a local time that happens twice when the clocks go back: 0 is the first, 1 the second.
Fold = Optional[Literal[0, 1]]


Id = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=64)]


OptionalId = Annotated[Optional[Id], BeforeValidator(_blank_to_none)]


Revision = Annotated[int, Field(strict=True, ge=1)]


# A rationale or waiver must say something: surrounding whitespace is trimmed and blank is rejected.
Note = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=2_000)]


LongNote = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=20_000)]


Waivers = Annotated[dict[Id, Optional[Note]], Field(max_length=500)]


TaskStatus = Literal["not_started", "in_progress", "blocked", "done", "canceled"]


Priority = Literal["P0", "P1", "P2", "P3"]


GateStatus = Literal["pending", "ready_for_review", "passed", "deferred", "failed"]


ExpenseKind = Literal["expense", "refund"]


Currency = Annotated[str, StringConstraints(strict=True, pattern=r"^[A-Z]{3}$")]


Platforms = Annotated[
    list[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200)]],
    Field(max_length=50),
]


# Pages a project can hide (spec §3). Overview and Settings are always there. Add each new page here.
Module = Literal[
    "tasks",
    "roadmap",
    "calendar",
    "budget",
    "assets",
    "risks",
    "resources",
    "reviews",
    "decisions",
    "marketing",
    "creators",
    "playtests",
    "issues",
    "feedback",
    "analytics",
    "release",
    "time",
]


HiddenModules = Annotated[list[Module], Field(max_length=20)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectIn(Body):
    name: Title
    studio: Optional[Text200] = None
    engine: Optional[Text200] = None
    platforms: Platforms = []
    team_size: Optional[Annotated[int, Field(strict=True, ge=1, le=10_000)]] = None
    stage: Optional[Text100] = None
    currency: Currency = "USD"
    release_start_month: Month = None
    release_end_month: Month = None
    preferred_release_month: Month = None
    north_star: Optional[Text20000] = None
    hidden_modules: HiddenModules = []
    revision: Optional[Revision] = None

    @field_validator("platforms", "hidden_modules")
    @classmethod
    def _no_repeats(cls, v):
        if len({x.casefold() for x in v}) != len(v):
            raise ValueError("each entry may appear only once")
        return v


# PATCH models (GA-5, F1): only the keys present in the body are written (model_dump(exclude_unset=True)).
# Non-nullable fields default to None only so they can be omitted; an explicit null is still rejected,
# because defaults are not validated but supplied values are. A nullable field set to null is cleared.


OMITTED: Any = None


class ProjectPatch(ProjectIn):
    name: Title = OMITTED
    platforms: Platforms = OMITTED
    currency: Currency = OMITTED
    hidden_modules: HiddenModules = OMITTED
    release_gate_id: OptionalId = None  # the one milestone that checks assets and critical issues; null clears it
    revision: Revision


class TaskIn(Body):
    title: Title
    description: Optional[Text20000] = None
    workstream: Optional[Text100] = None
    priority: Priority = "P1"
    status: TaskStatus = "not_started"
    planning_month: Month = None  # when the work is planned; not a deadline
    due_date: Day = None
    relative_days: RelativeDays = None  # the due date then follows from it
    estimate_minutes: Optional[Annotated[int, Field(strict=True, ge=0, le=10_000_000)]] = None
    acceptance_criteria: Optional[Text20000] = None
    completion_note: Optional[Text20000] = None
    blocker: Optional[Text2000] = None
    pinned_rank: Optional[Annotated[int, Field(strict=True, ge=-1_000_000, le=1_000_000)]] = None
    milestone_id: OptionalId = None
    parent_id: OptionalId = None
    dependencies: Annotated[list[Id], Field(max_length=500)] = []
    revision: Optional[Revision] = None

    @field_validator("dependencies")
    @classmethod
    def _unique(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("each predecessor may appear only once")
        return v


class TaskPatch(TaskIn):
    title: Title = OMITTED
    priority: Priority = OMITTED
    status: TaskStatus = OMITTED
    # Present: the predecessor set becomes exactly this list (edges kept, added or removed as needed).
    # Omitted: edges are untouched.
    dependencies: Annotated[list[Id], Field(max_length=500)] = OMITTED
    # Write-only (GA-6): waiver notes per predecessor edge (a note sets, null clears), applied after
    # `dependencies`; and the rationale for reopening a done task, recorded in the audit log.
    waivers: Waivers = OMITTED
    rationale: LongNote = OMITTED
    revision: Revision


class CompleteIn(Body):
    completion_note: Optional[LongNote] = None  # omitted or null: the stored note is used
    waivers: Waivers = OMITTED
    revision: Revision


class DependencyIn(Body):
    predecessor_id: Id
    revision: Revision


class MilestoneIn(Body):
    title: Title
    acceptance_criteria: Annotated[Optional[Text20000], BeforeValidator(lambda v: "" if v is None else v)] = ""
    target_month: Month = None
    target_date: Day = None  # more precise than the month, which then follows from it
    relative_days: RelativeDays = None  # the target then follows from it
    status: GateStatus = "pending"
    evidence: Optional[Text20000] = None
    review_note: Optional[Text20000] = None
    revision: Optional[Revision] = None


class MilestonePatch(MilestoneIn):
    title: Title = OMITTED
    status: GateStatus = OMITTED
    revision: Revision


class EventIn(Body):
    """Whole days (start_date, and end_date for the last day) or times (start_local, end_local, timezone)."""

    title: Title
    kind: Optional[Text100] = None
    notes: Optional[Text20000] = None
    start_date: Day = None
    end_date: Day = None
    start_local: LocalTime = None
    end_local: LocalTime = None
    timezone: OptionalId = None
    start_fold: Fold = None
    end_fold: Fold = None
    revision: Optional[Revision] = None


class EventPatch(EventIn):
    title: Title = OMITTED
    revision: Revision


class RecurrenceIn(Body):
    """A recurring task: every interval_days days from anchor_date, or neither while it has no schedule."""

    title: Title
    cadence: Text500 = ""  # in the user's words; never read as a schedule
    interval_days: Optional[Annotated[int, Field(strict=True, ge=1, le=3_650)]] = None
    anchor_date: Day = None
    workstream: Optional[Text100] = None
    acceptance_criteria: Optional[Text20000] = None
    revision: Optional[Revision] = None


class RecurrencePatch(RecurrenceIn):
    title: Title = OMITTED
    cadence: Text500 = OMITTED
    revision: Revision


class OccurrencesIn(Body):
    start: RequiredDay
    end: RequiredDay  # the last day, included
    revision: Revision


class RebaselinePreviewIn(Body):
    release_date: Day = OMITTED  # the planned day
    actual_release_date: Day = OMITTED  # the day the game was released
    preferred_release_month: Month = OMITTED


class RebaselineIn(Body):
    """One of the two days. Null clears it: the plan is open again, or the game was not released after all."""

    release_date: Optional[RequiredDay] = OMITTED
    actual_release_date: Optional[RequiredDay] = OMITTED
    digest: Annotated[str, StringConstraints(strict=True, max_length=64)]  # from the preview
    revision: Revision


# An amount as typed, in major units of its currency: "1250.50". services/money.py checks it, because how many
# decimals are allowed depends on the currency.
Amount = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=50)]


OptionalAmount = Annotated[Optional[Amount], BeforeValidator(_blank_to_none)]


Category = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]


class BudgetPatch(Body):
    """Amounts in the project's currency. A currency change raises the project's revision, so it is noticed."""

    budget: OptionalAmount = None  # the one the user decided on; spending is compared with it
    budget_min: OptionalAmount = None
    budget_max: OptionalAmount = None
    revision: Revision


class AllocationIn(Body):
    category: Category
    amount: Amount
    currency: Currency  # the project's, as the user saw it: refused if it has changed since
    revision: Optional[Revision] = None


class AllocationPatch(AllocationIn):
    category: Category = OMITTED
    amount: Amount = OMITTED
    currency: Currency = OMITTED  # needed with an amount
    revision: Revision


class ExpenseIn(Body):
    """Amounts have no sign; `kind` says whether the money was spent or came back."""

    date: RequiredDay
    kind: ExpenseKind = "expense"
    category: Category
    amount: Amount
    currency: Currency  # as for allocations
    excluded: Annotated[bool, Field(strict=True)] = False  # recorded, but not counted against the budget
    vendor: Optional[Text200] = None
    purpose: Optional[Text2000] = None
    # Paid in another currency: what was paid. `amount` is then the user's own conversion; none is calculated.
    original_currency: Annotated[Optional[Currency], BeforeValidator(_blank_to_none)] = None
    original_amount: OptionalAmount = None
    conversion_note: Optional[Text500] = None
    revision: Optional[Revision] = None


class ExpensePatch(ExpenseIn):
    date: RequiredDay = OMITTED
    kind: ExpenseKind = OMITTED
    category: Category = OMITTED
    amount: Amount = OMITTED
    currency: Currency = OMITTED  # needed with an amount
    excluded: Annotated[bool, Field(strict=True)] = OMITTED
    revision: Revision


class PlannedCost(Body):
    category: Category
    amount: Amount


class ScenarioIn(Body):
    """A question, not a record: nothing of it is stored."""

    currency: Currency  # as for allocations
    budget: OptionalAmount = None  # omitted or null: the project's own budget
    costs: Annotated[list[PlannedCost], Field(max_length=50)] = []


class FileIn(Body):
    """A file to attach: a receipt, license evidence, or a file of a resource or an issue."""

    filename: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=500)]
    content: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_BODY)]  # base64


# Trimmed, and only spaces count as nothing: what is not known must never look like an answer.
Line = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, max_length=500)]],
    AfterValidator(_blank_to_none),
]


Lines = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, max_length=20_000)]],
    AfterValidator(_blank_to_none),
]


def _web_address(v):
    """Shown as a link, never fetched by the app. Other schemes (javascript:, file:) must not become links."""
    if not v:
        return None
    try:
        parts = urllib.parse.urlsplit(v)
        ok = parts.scheme in ("http", "https") and parts.hostname and v.isprintable() and " " not in v
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("enter a web address that starts with https:// or http://")
    return v


WebAddress = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, max_length=2_000)]],
    AfterValidator(_web_address),
]


def _each_once(v):
    if len(set(v)) != len(v):
        raise ValueError("each record may appear only once")
    return v


TaskIds = Annotated[list[Id], Field(max_length=100), AfterValidator(_each_once)]
MilestoneIds = TaskIds
AssetIds = TaskIds
IssueIds = TaskIds


RightsStatus = Literal["unknown", "needs_review", "cleared", "not_allowed"]


class AssetIn(Body):
    """The rights are not here: only a review changes them."""

    name: Title
    kind: Line = None
    path_hint: Line = None  # a note for the user; never opened or checked
    origin: Line = None
    model_version: Line = None
    source_url: WebAddress = None
    license: Line = None
    attribution: Lines = None
    task_ids: TaskIds = []
    revision: Optional[Revision] = None


class AssetPatch(AssetIn):
    name: Title = OMITTED
    task_ids: TaskIds = OMITTED  # present: the links become exactly these
    revision: Revision


class AssetReviewIn(Body):
    decision: Literal["needs_review", "cleared", "not_allowed"]
    review_note: LongNote  # what the decision is based on
    revision: Revision


# Only `resolved` is over; an accepted risk can still happen.
RiskStatus = Literal["open", "mitigating", "accepted", "resolved"]


Degree = Optional[Annotated[int, Field(strict=True, ge=1, le=5)]]


class RiskIn(Body):
    """The score is not here: it is always likelihood times impact."""

    title: Title
    likelihood: Degree = None
    impact: Degree = None
    rationale: Lines = None  # why it has this likelihood and impact
    mitigation: Lines = None
    trigger: Lines = None  # the sign that it is happening
    owner: Line = None
    review_date: Day = None
    status: RiskStatus = "open"
    task_ids: TaskIds = []
    revision: Optional[Revision] = None


class RiskPatch(RiskIn):
    title: Title = OMITTED
    status: RiskStatus = OMITTED
    task_ids: TaskIds = OMITTED  # present: the links become exactly these
    revision: Revision


# Kept exactly as typed: spaces and line ends mean something in Markdown. As long as a guide an import accepts.
MarkdownText = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, max_length=5_000_000)]], BeforeValidator(_blank_to_none)
]


def _tag(v):
    if "," in v or not v.isprintable():
        raise ValueError("a tag cannot contain a comma or a line break")
    return v


Tag = Annotated[
    str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=50), AfterValidator(_tag)
]


def _no_repeated_tags(v):
    if len({t.casefold() for t in v}) != len(v):
        raise ValueError("each tag may appear only once")
    return v


Tags = Annotated[list[Tag], Field(max_length=20), AfterValidator(_no_repeated_tags)]


class ResourceIn(Body):
    title: Title
    body_markdown: MarkdownText = None
    source_url: WebAddress = None
    source_date: Day = None  # the day of the source, or when it was looked at
    tags: Tags = []
    task_ids: TaskIds = []
    revision: Optional[Revision] = None


class ResourcePatch(ResourceIn):
    title: Title = OMITTED
    tags: Tags = OMITTED
    task_ids: TaskIds = OMITTED  # present: the links become exactly these
    revision: Revision


# Worked out, never stored: open while there is no decision, superseded once a newer decision replaced it.
DecisionStatus = Literal["open", "decided", "superseded"]


class DecisionFields(Body):
    question: Title
    alternatives: Lines = None
    rationale: Lines = None
    decision: Lines = None  # none while the question is open
    evidence: Lines = None
    decision_date: Day = None
    revisit_date: Day = None
    task_ids: TaskIds = []
    milestone_ids: MilestoneIds = []
    revision: Optional[Revision] = None


class DecisionIn(DecisionFields):
    supersedes_id: OptionalId = None  # the decision this one replaces; it cannot be changed later
    supersedes_revision: Optional[Revision] = None  # of that decision, as the user saw it


class DecisionPatch(DecisionFields):
    question: Title = OMITTED
    task_ids: TaskIds = OMITTED  # present: the links become exactly these
    milestone_ids: MilestoneIds = OMITTED
    revision: Revision


def _monday(v):
    if datetime.date.fromisoformat(v).weekday():
        raise ValueError("a week starts on a Monday")
    return v


Priorities = Annotated[list[Title], Field(max_length=3)]


class WeeklyReviewFields(Body):
    accomplishments: Lines = None
    blockers: Lines = None
    lessons: Lines = None
    rest_plan: Lines = None
    minutes_worked: Optional[Annotated[int, Field(strict=True, ge=0, le=7 * 24 * 60)]] = None
    priorities: Priorities = []  # for the week after
    revision: Optional[Revision] = None


class WeeklyReviewIn(WeeklyReviewFields):
    week_start: Annotated[RequiredDay, AfterValidator(_monday)]  # it cannot be changed later


class WeeklyReviewPatch(WeeklyReviewFields):
    priorities: Priorities = OMITTED
    revision: Revision


class FinishIn(Body):
    revision: Revision


CampaignStatus = Literal["planned", "active", "finished", "canceled"]


# The work on it. Whether it was published is known from its posts.
ContentStatus = Literal["idea", "in_progress", "ready", "canceled"]


# Worked out, never stored. `overdue`: the planned day or time has passed and no publication is recorded.
# `canceled`: not published, and its content was canceled.
PostState = Literal["unscheduled", "scheduled", "overdue", "published", "canceled"]


Platform = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]


# Null is not known, which is not zero.
Count = Optional[Annotated[int, Field(strict=True, ge=0, le=1_000_000_000_000)]]


class CampaignIn(Body):
    title: Title
    objective: Lines = None
    start_date: Day = None
    end_date: Day = None  # the last day
    status: CampaignStatus = "planned"
    revision: Optional[Revision] = None


class CampaignPatch(CampaignIn):
    title: Title = OMITTED
    status: CampaignStatus = OMITTED
    revision: Revision


class ContentIn(Body):
    """One idea or piece of content. Each place it is published has its own post."""

    title: Title
    concept: Lines = None
    status: ContentStatus = "idea"
    campaign_id: OptionalId = None
    asset_ids: AssetIds = []
    revision: Optional[Revision] = None


class ContentPatch(ContentIn):
    title: Title = OMITTED
    status: ContentStatus = OMITTED
    asset_ids: AssetIds = OMITTED  # present: the links become exactly these
    revision: Revision


class PostFields(Body):
    """A record of what the user does: the app never posts, and never reads results from a platform.

    Planned for a whole day (scheduled_date), or for a time (scheduled_local and timezone), or neither."""

    platform: Platform
    scheduled_date: Day = None
    scheduled_local: LocalTime = None
    timezone: OptionalId = None
    scheduled_fold: Fold = None
    published_date: Day = None
    url: WebAddress = None
    # Results, as read by the user on results_date.
    results_date: Day = None
    views: Count = None
    likes: Count = None
    comments: Count = None
    shares: Count = None
    clicks: Count = None
    results_note: Lines = None
    revision: Optional[Revision] = None


class PostIn(PostFields):
    content_id: Id  # it cannot be changed later


class PostPatch(PostFields):
    platform: Platform = OMITTED
    revision: Revision


# What a creator says about games made with AI. `unknown` is the start, and is never read as a yes.
AiPolicy = Literal["unknown", "accepts", "conditions", "refuses"]


# Worked out, never stored: why a creator is worth writing to now.
Suggestion = Literal["follow_up", "first_contact"]


class CreatorIn(Body):
    name: Title
    platform: Line = None
    contact: Line = None
    fit_note: Lines = None
    ai_policy: AiPolicy = "unknown"
    policy_source: Lines = None  # where it says so
    policy_checked_date: Day = None
    opted_out: Annotated[bool, Field(strict=True)] = False  # do not contact
    revision: Optional[Revision] = None


class CreatorPatch(CreatorIn):
    name: Title = OMITTED
    ai_policy: AiPolicy = OMITTED
    opted_out: Annotated[bool, Field(strict=True)] = OMITTED
    revision: Revision


class OutreachFields(Body):
    """A record of one contact with one creator: the app never sends anything."""

    date: Day = None  # the day of the contact; without it, a draft
    channel: Line = None
    message: Lines = None
    response: Lines = None
    followup_date: Day = None
    revision: Optional[Revision] = None


class OutreachIn(OutreachFields):
    creator_id: Id  # exactly one, and it cannot be changed later


class OutreachPatch(OutreachFields):
    revision: Revision


# How bad it is for a player. `unrated` is the start, and is never read as harmless.
IssueSeverity = Literal["unrated", "critical", "major", "minor", "trivial"]


# `needs_verification`: a fix is made, but nobody has checked it yet. Only `verified` and `not_a_defect` are over: what
# will not be fixed is still in the game.
IssueStatus = Literal["open", "in_progress", "needs_verification", "verified", "will_not_fix", "not_a_defect"]


class IssueIn(Body):
    title: Title
    severity: IssueSeverity = "unrated"
    status: IssueStatus = "open"
    reproduction: Lines = None
    expected: Lines = None
    actual: Lines = None
    build: Line = None
    platform: Line = None
    verification: Lines = None  # how the fix was checked, or why it was closed without one; only for closed issues
    duplicate_id: OptionalId = None  # the original, which is then the one that counts
    task_ids: TaskIds = []
    revision: Optional[Revision] = None


class IssuePatch(IssueIn):
    title: Title = OMITTED
    severity: IssueSeverity = OMITTED
    status: IssueStatus = OMITTED
    task_ids: TaskIds = OMITTED  # present: the links become exactly these
    revision: Revision


ReleaseCheckStatus = Literal["open", "done", "waived"]
# The checks of the release gate, the launch-day checklist, and the support reviews after the release.
ReleaseCheckKind = Literal["gate", "launch", "support"]


class ReleaseCheckIn(Body):
    kind: ReleaseCheckKind = "gate"  # the list it belongs to; cannot be changed later
    title: Title
    # The release gate does not pass while it is open. Only for `gate`, where it is true unless given.
    required: Annotated[bool, Field(strict=True)] = OMITTED
    # Days from the release: 0 or less for `launch`, 1 or more for `support`, none for `gate`.
    relative_days: RelativeDays = None
    status: ReleaseCheckStatus = "open"
    evidence: Lines = None  # only for `done`: what shows it, what a review found, or for `launch` an optional note
    waiver_note: Lines = None  # why it is left out; only for `waived`
    revision: Optional[Revision] = None


class ReleaseCheckPatch(Body):
    title: Title = OMITTED
    required: Annotated[bool, Field(strict=True)] = OMITTED
    relative_days: RelativeDays = None
    status: ReleaseCheckStatus = OMITTED
    evidence: Lines = None
    waiver_note: Lines = None
    revision: Revision


def _tester_code(v):
    """A letter and a digit keep out most names, and let the report find the code in a text."""
    if v is None:
        return None
    form = re.fullmatch(r"[A-Za-z0-9]+([_-][A-Za-z0-9]+)*", v)
    if not (form and re.search(r"[A-Za-z]", v) and re.search(r"[0-9]", v)):
        raise ValueError("enter a code such as T-07, with a letter and a digit and without spaces, not a name")
    return v


TesterCode = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, max_length=40)]],
    AfterValidator(_blank_to_none),
    AfterValidator(_tester_code),
]


class PlaytestIn(Body):
    """One session with one tester. What was seen and what the tester said are never mixed."""

    session_date: Day = None  # without it, the session is planned and has no results
    build: Line = None
    tester_code: TesterCode = None  # needed once the session took place
    consent_note: Lines = None  # what the tester agreed to; without it, the session is not in the report
    hypothesis: Lines = None  # what the session is meant to find out
    observed: Lines = None
    duration_minutes: Optional[Annotated[int, Field(strict=True, ge=1, le=24 * 60)]] = None
    replay: Optional[Annotated[bool, Field(strict=True)]] = None  # observed: played again unasked; null is not noted
    reported: Lines = None
    rating: Degree = None  # reported: given by the tester
    issue_ids: IssueIds = []
    revision: Optional[Revision] = None


class PlaytestPatch(PlaytestIn):
    issue_ids: IssueIds = OMITTED  # present: the links become exactly these
    revision: Revision


Word = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=100)]


class PlaytestReportIn(Body):
    """A question, not a record: nothing of it is stored."""

    build: Line = None  # omitted or null: every build
    remove: Annotated[list[Word], Field(max_length=200)] = []  # names and other words to leave out


# A report can be several of these: praise can come with a bug.
FeedbackCategory = Literal[
    "bug",
    "usability",
    "onboarding",
    "balance",
    "content",
    "presentation",
    "accessibility",
    "performance",
    "localization",
    "praise",
    "unclear",
]


# The tone, which says nothing about how bad a problem is.
Sentiment = Literal["positive", "mixed", "negative"]


# How bad the problem it describes is for a player. Null is not judged, and is never read as harmless.
FeedbackSeverity = Optional[Literal["critical", "major", "minor", "trivial"]]


# `new`: nobody reviewed it. `proposed` and `approved` are about its action. `verified`: after an update, the action was
# checked and solved it.
FeedbackStatus = Literal["new", "proposed", "approved", "no_action", "verified"]


# Whether anyone can read it where it was written.
Visibility = Literal["unknown", "public", "private"]


def _says_something(v: str) -> str:
    if not v.strip():
        raise ValueError("enter the text as it was written")
    return v


# Stored exactly as it was entered, spaces included.
OriginalText = Annotated[str, StringConstraints(strict=True, max_length=20_000), AfterValidator(_says_something)]


class FeedbackFields(Body):
    """Where a report came from."""

    source: Platform
    source_id: Line = None  # its ID there: one ID in one source is one report
    url: WebAddress = None
    received_date: Day = None
    build: Line = None
    language: Line = None
    author_label: Line = None
    visibility: Visibility = "unknown"


class FeedbackIn(FeedbackFields):
    original_text: OriginalText  # it cannot be changed later
    same_text_ok: Annotated[bool, Field(strict=True)] = False  # another report has this text, and is not this one


class FeedbackPatch(FeedbackFields):
    source: Platform = OMITTED
    visibility: Visibility = OMITTED
    # The review, made by the user.
    status: FeedbackStatus = OMITTED
    categories: Annotated[list[FeedbackCategory], Field(max_length=11), AfterValidator(_each_once)] = OMITTED
    sentiment: Optional[Sentiment] = None
    severity: FeedbackSeverity = None
    proposed_action: Lines = None
    review_note: Lines = None  # needed for `verified`: how it was checked
    theme_ids: TaskIds = OMITTED  # present: the themes and links become exactly these
    task_ids: TaskIds = OMITTED
    issue_ids: IssueIds = OMITTED
    # The AI suggestion this review was made from, and its revision: saving the review marks it as used.
    analysis_id: OptionalId = None
    analysis_revision: Optional[Revision] = None
    revision: Revision


# What the user made of an AI suggestion. `new`: nothing yet.
Disposition = Literal["new", "used", "rejected"]


Confidence = Literal["low", "medium", "high"]


AiText = Annotated[str, StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=2_000)]
Excerpt = Annotated[str, StringConstraints(strict=True, min_length=1, max_length=2_000)]


class AiAnswer(Body):
    """The form an AI's answer must have (spec §6). Every key is needed, and no other is allowed."""

    summary: AiText
    sentiment: Optional[Sentiment]
    categories: Annotated[list[FeedbackCategory], Field(min_length=1, max_length=11), AfterValidator(_each_once)]
    evidence: Annotated[list[Excerpt], Field(min_length=1, max_length=5)]
    issue_hypothesis: Optional[AiText]
    proposed_action: Optional[AiText]
    severity: FeedbackSeverity
    confidence: Confidence
    uncertainty: AiText


class AnalysisPreviewIn(Body):
    """A question, not a record: nothing of it is stored."""

    remove: Annotated[list[Word], Field(max_length=200)] = []  # names and other words to leave out


class AnalysisIn(AnalysisPreviewIn):
    digest: Annotated[str, StringConstraints(strict=True, max_length=64)]  # from the preview: what the AI was given
    provider: Platform  # the AI, as the user calls it
    model: Line = None
    answer: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=50_000)]


class FeedbackTaskIn(Body):
    title: Title
    revision: Revision


class ThemeIn(Body):
    title: Title
    description: Lines = None
    revision: Optional[Revision] = None


class ThemePatch(ThemeIn):
    title: Title = OMITTED
    revision: Revision


def _one_line(v: str) -> str:
    """Names that identify a series of observations: spaces never make two of them differ."""
    v = " ".join(v.split())
    if not v:
        raise ValueError("enter a name")
    return v


MetricName = Annotated[str, StringConstraints(strict=True, max_length=200), AfterValidator(_one_line)]
MetricUnit = Annotated[str, StringConstraints(strict=True, max_length=100), AfterValidator(_one_line)]


def _plain_number(v: str | None) -> str | None:
    """Text, so that 1,234 and 12 % are refused instead of read as something else. 15 digits are what SQLite's REAL
    gives back exactly as they were entered."""
    if not v:
        return None
    found = re.fullmatch(r"-?([0-9]+)(?:\.([0-9]{1,6}))?", v)
    if not found or len(found[1].lstrip("0")) + len(found[2] or "") > 15:
        raise ValueError(
            "enter a plain number such as 1234.5, without separators, % or a currency, with at most 6 decimals and 15"
            " digits. Leave it blank if it is not known"
        )
    return v


NumberText = Annotated[
    Optional[Annotated[str, StringConstraints(strict=True, strip_whitespace=True, max_length=50)]],
    AfterValidator(_plain_number),
]


class MetricIn(Body):
    """One observation: what a source showed for one metric on one day."""

    metric: MetricName
    observed_date: RequiredDay
    value: NumberText = None  # null is not known, which is not zero
    unit: MetricUnit
    denominator: NumberText = None  # how many the value was counted from; the rate follows from it
    denominator_unit: Annotated[Optional[MetricUnit], BeforeValidator(_blank_to_none)] = (
        None  # needed for a denominator
    )
    source: MetricName
    notes: Lines = None
    revision: Optional[Revision] = None


class MetricPatch(MetricIn):
    metric: MetricName = OMITTED
    observed_date: RequiredDay = OMITTED
    unit: MetricUnit = OMITTED
    source: MetricName = OMITTED
    revision: Revision


ColumnName = Optional[Annotated[str, StringConstraints(strict=True, min_length=1, max_length=500)]]


class MetricColumns(Body):
    """The column of a CSV file that each field comes from, by its heading."""

    metric: ColumnName = None
    observed_date: ColumnName = None
    value: ColumnName = None
    unit: ColumnName = None
    denominator: ColumnName = None
    denominator_unit: ColumnName = None
    source: ColumnName = None
    notes: ColumnName = None


class MetricTexts(Body):
    """What is the same for every row and not in the file."""

    metric: Optional[MetricName] = None
    unit: Optional[MetricUnit] = None
    denominator_unit: Optional[MetricUnit] = None
    source: Optional[MetricName] = None


class MetricImportPreviewIn(Body):
    content: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_BODY)]  # the file, base64
    columns: Optional[MetricColumns] = None  # null: columns with the names of the fields are used
    texts: MetricTexts = MetricTexts()


class MetricImportIn(MetricImportPreviewIn):
    columns: MetricColumns
    digest: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=100)]  # from the preview
    leave_out_rejected: Annotated[bool, Field(strict=True)] = False  # rejected rows stop the import unless this is set


class ReviewIn(Body):
    decision: GateStatus
    evidence: Optional[LongNote] = None  # omitted or null (a blank form field): the stored evidence is kept
    review_note: LongNote  # every decision records why (spec: defer/waiver with rationale)
    # Only to pass the release gate while assets are without cleared rights (D-047): why, and the revision of
    # each asset that the reason covers, so it never covers one the user has not seen.
    asset_reason: Annotated[Optional[LongNote], BeforeValidator(_blank_to_none)] = None
    accepted_assets: Annotated[dict[Id, Revision], Field(max_length=10_000)] = {}
    # The same for unresolved critical issues (D-055).
    issue_reason: Annotated[Optional[LongNote], BeforeValidator(_blank_to_none)] = None
    accepted_issues: Annotated[dict[Id, Revision], Field(max_length=10_000)] = {}
    revision: Revision


GithubPlace = Literal["issue", "task", "leave_out"]


class GithubRules(Body):
    """Where the items of a GitHub repository go when they are new here. One that is here already stays what it is."""

    labels: Annotated[dict[Text200, GithubPlace], Field(max_length=1_000)] = {}
    others: GithubPlace  # issues with none of these labels
    milestones: Literal["import", "leave_out"]
    closed: Literal["import", "leave_out"]  # what is closed on GitHub


class GithubPreviewIn(Body):
    content: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_BODY)]  # the file, base64
    rules: Optional[GithubRules] = None  # null: those of the last import from this repository


class GithubImportIn(GithubPreviewIn):
    rules: GithubRules
    digest: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=100)]  # from the preview
    # The differences to take from GitHub, such as "#12:title". The others stay as they are here.
    take: Annotated[list[Text100], Field(max_length=20_000)] = []


class TimerIn(Body):
    task_id: OptionalId = None
    notes: Lines = None


class TimeSessionIn(TimerIn):
    """When the work started and ended (start_local, end_local, timezone), or only its day and the time worked."""

    day: Day = None  # when the hours are not known
    start_local: LocalTime = None
    end_local: LocalTime = None
    timezone: OptionalId = None
    start_fold: Fold = None
    end_fold: Fold = None
    # With a start and an end: less than the time between them, when there were breaks. Omitted: all of it.
    duration_minutes: Optional[Annotated[int, Field(strict=True, ge=1, le=24 * 60)]] = None
    allow_overlap: Annotated[bool, Field(strict=True)] = False  # the user saw which session it shares time with
    revision: Optional[Revision] = None


class TimeSessionPatch(TimeSessionIn):
    revision: Revision


class ImportIn(Body):
    archive: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_BODY)]
    clone: Annotated[bool, Field(strict=True)] = False  # import a separate copy of an already imported archive


class ImportCommitIn(ImportIn):
    digest: Annotated[str, StringConstraints(strict=True, max_length=64)]  # from the preview


class UploadIn(Body):
    size: Annotated[int, Field(strict=True, ge=1)]  # of the whole file, in bytes


class UploadPartIn(Body):
    offset: Annotated[int, Field(strict=True, ge=0)]  # where in the file it starts
    content: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=MAX_BODY)]  # base64


class ProjectFileImportIn(Body):
    digest: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=100)]  # from the preview
    as_copy: Annotated[bool, Field(strict=True)] = False  # needed when the same project is here already
    name: Optional[Title] = None  # null: the name in the file


class SessionIn(Body):
    token: Annotated[str, StringConstraints(strict=True, max_length=200)]


class RestorePreviewIn(Body):
    filename: Annotated[str, StringConstraints(strict=True, min_length=1, max_length=200)]


class RestoreIn(Body):
    restore_id: Id
    confirm: Annotated[str, StringConstraints(strict=True, max_length=20)]


class ArchiveIn(Body):
    revision: Revision
