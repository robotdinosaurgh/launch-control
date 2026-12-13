"""Pydantic response models: what the API returns. docs/openapi.json is generated from these and schemas.py."""

from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

from launch_control.schemas import (
    AiAnswer,
    AiPolicy,
    CampaignStatus,
    ContentStatus,
    DecisionStatus,
    Disposition,
    ExpenseKind,
    FeedbackCategory,
    FeedbackSeverity,
    FeedbackStatus,
    GateStatus,
    GithubRules,
    IssueSeverity,
    IssueStatus,
    MetricColumns,
    Module,
    PostState,
    Priority,
    ReleaseCheckKind,
    ReleaseCheckStatus,
    RightsStatus,
    RiskStatus,
    Sentiment,
    Suggestion,
    TaskStatus,
    Visibility,
)

T = TypeVar("T")


class FieldError(BaseModel):
    field: str
    message: str


class ErrorOut(BaseModel):
    code: str
    message: str
    field_errors: list[FieldError]
    request_id: str | None


class Page(BaseModel, Generic[T]):
    """One page of a list. `total` counts every item that matches the filters; `next_cursor` is null on the
    last page, otherwise pass it back as `cursor` with the same filters."""

    items: list[T]
    next_cursor: str | None
    total: int


class CreatedOut(BaseModel):
    id: str


class SavedOut(BaseModel):
    ok: Literal[True]
    revision: int


class ArchivedOut(SavedOut):
    archived_at: str | None


class ProjectOut(BaseModel):
    id: str
    external_id: str | None
    name: str
    studio: str | None
    engine: str | None
    platforms: list[str]
    team_size: int | None
    stage: str | None
    currency: str
    budget_min_minor: int | None
    budget_max_minor: int | None
    budget_minor: int | None
    release_start_month: str | None
    release_end_month: str | None
    preferred_release_month: str | None
    planned_release_date: str | None
    actual_release_date: str | None  # recorded by the user: the game was released on this day
    north_star: str | None
    hidden_modules: list[Module]
    release_gate_id: str | None  # the milestone that checks assets, critical issues and the release checklist
    created_at: str | None
    updated_at: str | None
    revision: int
    archived_at: str | None


class Record(BaseModel):
    """Columns every project-owned record has."""

    id: str
    project_id: str
    external_id: str | None  # unique within its source_namespace
    source_namespace: str
    created_at: str
    updated_at: str
    revision: int


class DependencyOut(BaseModel):
    """A predecessor of a task: the edge, and enough of the predecessor to show it."""

    predecessor_id: str
    waiver_note: str | None
    external_id: str | None
    title: str
    status: TaskStatus


class DaySpan(BaseModel):
    earliest: str
    latest: str


class TaskOut(Record):
    title: str
    description: str | None
    workstream: str | None
    priority: Priority
    status: TaskStatus
    planning_month: str | None
    due_date: str | None
    relative_days: int | None  # days from the release day; negative is before it
    estimate_minutes: int | None
    acceptance_criteria: str | None
    completion_note: str | None
    blocker: str | None
    parent_id: str | None
    milestone_id: str | None
    pinned_rank: int | None
    recurrence_id: str | None  # the rule that created it
    occurrence_key: str | None  # the day of the rule it stands for; the due date may have moved since
    # Derived, never stored: blocked is only true for open tasks; overdue follows the spec's month rule.
    blocked: bool
    overdue: bool
    # Counted from the preferred release month while the release day is not known; null otherwise.
    tentative: DaySpan | None
    dependencies: list[DependencyOut]


class TaskRef(BaseModel):
    id: str
    title: str


class TaskSavedOut(SavedOut):
    # Present only when the edit reopened the task: done tasks that still rely on it.
    affected_dependents: list[TaskRef] | None = None
    # Present only when reopening moved the due date, because the release day changed while the task was closed.
    new_due_date: str | None = None


class DependencySavedOut(BaseModel):
    task_id: str
    predecessor_id: str
    revision: int


class MilestoneOut(Record):
    title: str
    acceptance_criteria: str
    status: GateStatus
    target_month: str | None
    target_date: str | None
    relative_days: int | None  # days from the release day; negative is before it
    tentative: DaySpan | None  # as for tasks
    actual_date: str | None
    evidence: str | None
    review_note: str | None


class EventOut(Record):
    title: str
    kind: str | None
    notes: str | None
    # Whole days; end_date is the last day, or null for one day.
    start_date: str | None
    end_date: str | None
    # Or times: stored in UTC, and shown as entered, on the clock of `timezone`.
    start_utc: str | None
    end_utc: str | None
    timezone: str | None
    start_local: str | None
    end_local: str | None
    start_fold: int | None
    end_fold: int | None


class CalendarItem(BaseModel):
    """One entry on the calendar. `starts` has the precision that is known: YYYY-MM, YYYY-MM-DD or a UTC time."""

    # `launch` and `support` are open entries of those lists of the Release page.
    type: Literal[
        "task", "milestone", "milestone_passed", "event", "campaign", "post", "post_published", "launch", "support"
    ]
    id: str
    external_id: str | None
    title: str  # for a post, the title of its content
    revision: int
    status: TaskStatus | GateStatus | CampaignStatus | PostState | None  # null for events, launch and support
    # An event's kind or a post's platform. For a campaign with only one known day, which one: first_day or last_day.
    label: str | None
    starts: str
    ends: str | None  # the last day, or the end time
    timezone: str | None
    relative_days: int | None  # counted from the release: its date cannot be set by hand


class ReviewedOut(SavedOut):
    status: GateStatus
    actual_date: str | None
    # Present only when taking back a pass moved the target, because the release day changed in between.
    new_target_date: str | None = None


class UnresolvedAsset(BaseModel):
    id: str
    name: str
    rights_status: RightsStatus


class CriticalIssue(BaseModel):
    id: str
    title: str
    status: IssueStatus


class WaivedCheck(BaseModel):
    id: str
    title: str
    waiver_note: str


class ReviewOut(BaseModel):
    at: str
    previous_status: GateStatus
    status: GateStatus
    evidence: str | None
    review_note: str
    actual_date: str | None
    # Set when the release gate was passed while assets were without cleared rights, as they were then.
    asset_reason: str | None = None
    unresolved_assets: list[UnresolvedAsset] = []
    # The same for unresolved critical issues.
    issue_reason: str | None = None
    critical_issues: list[CriticalIssue] = []
    # The required checks of the release checklist that were waived at that time.
    waived_checks: list[WaivedCheck] = []


class MonthOut(Record):
    month: str
    phase: str
    objective: str


class RecurrenceOut(Record):
    title: str
    cadence: str  # in words, as written or imported; it may be empty
    interval_days: int | None
    anchor_date: str | None
    workstream: str | None
    acceptance_criteria: str | None


class OccurrenceOut(BaseModel):
    date: str
    task_id: str | None  # the task this day already has, whatever its state


class OccurrencesOut(BaseModel):
    """At most 100 days; a longer range is refused, not cut short."""

    revision: int  # of the rule; send it back to create these tasks
    items: list[OccurrenceOut]
    off_schedule: int  # tasks in the range from an earlier schedule of the rule


class TasksCreatedOut(BaseModel):
    created: list[str]  # the days that got a task now


class MovedItem(BaseModel):
    """An open task, a milestone not yet passed, or an open entry of the launch-day checklist or the support reviews,
    counted from the release. One day when the release day is known, a span when only the preferred month is, null when
    neither is."""

    type: Literal["task", "milestone", "launch", "support"]
    id: str
    external_id: str | None
    title: str
    relative_days: int
    before: DaySpan | None
    after: DaySpan | None


class RebaselinePreviewOut(BaseModel):
    revision: int  # of the project
    digest: str  # send both back to commit exactly this
    total: int
    items: list[MovedItem]  # the first 100


class ReleaseCheckOut(Record):
    kind: ReleaseCheckKind
    title: str
    required: bool  # false for every entry that is not a check of the release gate
    relative_days: int | None  # days from the release day; negative is before it
    # Worked out from the release day, never stored, and only while the entry is open.
    due_date: str | None
    tentative: DaySpan | None  # counted from the preferred release month while the release day is not known
    overdue: bool
    status: ReleaseCheckStatus
    blocking: bool  # required and still open: the release gate does not pass
    evidence: str | None
    waiver_note: str | None


class RebaselinedOut(SavedOut):
    moved: int  # tasks, milestones, launch-day entries and support reviews whose date changed


class Money(BaseModel):
    """An amount in the project's currency."""

    minor: int  # in the currency's smallest unit
    text: str  # the same in major units, for example "1250.50"


class BudgetCategory(BaseModel):
    """One category: what is planned for it and what was spent. Categories match whatever their capitals."""

    category: str
    allocation_id: str | None  # null: money was spent here, but nothing is allocated
    allocation_revision: int | None
    allocated: Money | None
    spent: Money  # expenses less refunds, without the excluded ones
    remaining: Money | None
    entries: int


class BudgetOut(BaseModel):
    """`spent` is always `expenses` less `refunds`, and the sum over the categories. Excluded entries are only in
    `excluded`. Nothing is estimated: without a chosen budget, `unallocated` and `remaining` are null."""

    currency: str
    revision: int  # of the project
    budget: Money | None
    budget_min: Money | None
    budget_max: Money | None
    allocated: Money
    unallocated: Money | None
    expenses: Money
    refunds: Money
    spent: Money
    remaining: Money | None
    entries: int
    excluded: Money  # expenses less refunds
    excluded_entries: int
    categories: list[BudgetCategory]


class ScenarioFigures(BaseModel):
    budget: Money | None
    spent: Money
    remaining: Money | None  # budget less spent
    # What is left once every allocation is used up too: budget less, for each category, the larger of its
    # allocation and its spending.
    free: Money | None


class ScenarioCategory(BaseModel):
    category: str
    allocated: Money | None
    spent_now: Money
    spent_then: Money
    remaining_then: Money | None


class ScenarioOut(BaseModel):
    """What the budget would look like. Only the categories with a planned cost are listed."""

    currency: str
    costs: Money
    now: ScenarioFigures
    then: ScenarioFigures
    categories: list[ScenarioCategory]


class FileOut(BaseModel):
    """An attached file: a receipt, license evidence, or a file of a resource or an issue."""

    id: str
    filename: str
    mime: str
    size_bytes: int
    revision: int


class ExpenseOut(Record):
    date: str
    kind: ExpenseKind
    vendor: str | None
    category: str
    amount: str  # without a sign, as entered
    amount_minor: int  # as stored: a refund is negative
    excluded: bool
    purpose: str | None
    original_currency: str | None
    original_amount: str | None
    conversion_note: str | None
    receipts: list[FileOut]


class LinkedTask(BaseModel):
    id: str
    external_id: str | None
    title: str
    status: TaskStatus


class AssetOut(Record):
    name: str
    kind: str | None
    path_hint: str | None
    origin: str | None
    model_version: str | None
    source_url: str | None
    license: str | None
    attribution: str | None
    rights_status: RightsStatus  # only `cleared` is resolved
    review_note: str | None  # of the latest review
    evidence: list[FileOut]
    tasks: list[LinkedTask]


class AssetSavedOut(SavedOut):
    reopened: bool  # the change took back a clearance: the rights need a review again


class AssetReviewedOut(SavedOut):
    rights_status: RightsStatus


class AssetReviewOut(BaseModel):
    """A decision with what it was based on, or (`changed`) what took a clearance back."""

    at: str
    previous_status: RightsStatus
    status: RightsStatus
    review_note: str | None = None
    origin: str | None = None
    model_version: str | None = None
    source_url: str | None = None
    license: str | None = None
    evidence: list[str]  # file names
    changed: list[str] | None = None


class RiskOut(Record):
    title: str
    likelihood: int | None
    impact: int | None
    score: int | None  # likelihood times impact, from 1 to 25; null while either is not known
    rationale: str | None
    mitigation: str | None
    trigger: str | None
    owner: str | None
    review_date: str | None
    review_overdue: bool  # the review day has passed and the risk is not resolved
    status: RiskStatus
    tasks: list[LinkedTask]


class NearIssue(BaseModel):
    """The original of a duplicate, a duplicate, or an issue linked to a playtest or to feedback."""

    id: str
    title: str
    severity: IssueSeverity
    status: IssueStatus


class IssueOut(Record):
    title: str
    severity: IssueSeverity
    status: IssueStatus
    unresolved: bool  # not a duplicate, and neither verified as fixed nor found to be no defect
    reproduction: str | None
    expected: str | None
    actual: str | None
    build: str | None
    platform: str | None
    verification: str | None
    duplicate_id: str | None
    duplicate_of: NearIssue | None
    duplicates: list[NearIssue]
    evidence: list[FileOut]
    tasks: list[LinkedTask]


class PlaytestOut(Record):
    session_date: str | None  # null while it is planned
    build: str | None
    tester_code: str | None
    consent_note: str | None
    hypothesis: str | None
    observed: str | None
    duration_minutes: int | None
    replay: bool | None  # played again unasked; null when nobody noted it
    reported: str | None
    rating: int | None  # 1 to 5, given by the tester
    issues: list[NearIssue]


class PlaytestSummaryOut(BaseModel):
    """Sessions that took place, for one build or for all. Each figure has the number of sessions it is based on."""

    sessions: int
    testers: int  # different ones
    without_consent: int
    minutes: int
    timed: int  # sessions with a duration
    replayed: int
    replay_noted: int  # sessions where it was noted whether the tester played again
    ratings: list[int]  # how many sessions gave 1, 2, 3, 4 and 5
    rated: int
    builds: list[str]  # every build of the project's sessions, the latest first


class PlaytestReportOut(BaseModel):
    filename: str
    text: str
    sessions: int
    testers: int
    left_out: int  # sessions without a consent note
    removed: int  # passages taken out of the texts
    not_found: list[str]  # words to remove that are in no text


class MetricOut(Record):
    metric: str
    observed_date: str
    value: float | None  # null when it is not known, which is not zero
    unit: str
    denominator: float | None
    denominator_unit: str | None
    rate: float | None  # value / denominator, from 0 to 1; null without a value or a denominator above 0
    source: str
    notes: str | None


class MetricPoint(BaseModel):
    observed_date: str
    value: float | None
    denominator: float | None
    rate: float | None


class MetricSeriesOut(BaseModel):
    """The observations of one metric in one unit from one source. Different sources are never added up."""

    metric: str
    unit: str
    denominator_unit: str | None
    source: str
    observations: int
    unknown: int  # observations without a value
    latest: MetricPoint


class MetricChartOut(BaseModel):
    points: list[MetricPoint]  # the oldest first
    total: int  # observations in the series; more than there are points when the oldest are left out


class CsvLine(BaseModel):
    line: int  # where the row starts in the file
    reason: str
    text: str  # the row, cut off when it is long


class MetricRow(MetricPoint):
    line: int
    metric: str
    unit: str
    denominator_unit: str | None
    source: str
    notes: str | None


class MetricImportPreviewOut(BaseModel):
    headings: list[str]
    columns: MetricColumns  # as given, or as found by their names
    missing: list[str]  # fields that still need a column or a text; then no row was checked
    rows: int  # rows with something in them
    new: int
    unknown: int  # new ones without a value
    sample: list[MetricRow]  # the first new ones
    duplicates: list[CsvLine]  # already recorded with the same numbers, or repeated in the file
    rejected: list[CsvLine]
    digest: str | None  # for the import; null while fields are missing


class MetricImportedOut(BaseModel):
    imported: int
    duplicates: int
    left_out: int
    backup: str  # made just before the import


class NearTheme(BaseModel):
    id: str
    title: str


class AnalysisOut(AiAnswer):
    """What an AI suggested about a report. It was checked for its form and its excerpts, not for being right."""

    id: str
    created_at: str
    revision: int
    provider: str
    model: str | None
    prompt_version: str
    disposition: Disposition


class AnalysisPreviewOut(BaseModel):
    text: str  # exactly what the AI gets
    report: str  # the part of it that comes from the report
    digest: str
    prompt_version: str
    removed: int  # passages taken out of the report
    not_found: list[str]  # words to remove that are not in it


class FeedbackOut(Record):
    source: str
    source_id: str | None
    url: str | None
    received_date: str | None
    build: str | None
    language: str | None
    original_text: str  # exactly as it was entered; empty when it was removed for privacy
    text_removed: bool
    author_label: str | None
    visibility: Visibility
    same_text: int  # other reports with this text, apart from capitals and spaces
    # The review, made by the user.
    status: FeedbackStatus
    categories: list[FeedbackCategory]
    sentiment: Sentiment | None
    severity: FeedbackSeverity
    proposed_action: str | None
    review_note: str | None
    themes: list[NearTheme]
    analyses: list[AnalysisOut]  # suggestions by an AI, the latest first; apart from the review
    tasks: list[LinkedTask]
    issues: list[NearIssue]


class SourceCount(BaseModel):
    source: str
    count: int


class FeedbackSummaryOut(BaseModel):
    reports: int
    unreviewed: int
    critical_unlinked: int  # rated critical, not decided, and without a linked issue
    sources: list[SourceCount]  # most reports first


class SentimentCounts(BaseModel):
    positive: int
    mixed: int
    negative: int
    unknown: int  # not judged


class ThemeOut(Record):
    title: str
    description: str | None
    reports: int
    sample: int  # all reports of the project
    first_day: str | None
    last_day: str | None
    undated: int  # reports without a day, which are not in the time range
    sources: list[SourceCount]  # most reports first
    sentiments: SentimentCounts


class LinkedMilestone(BaseModel):
    id: str
    external_id: str | None
    title: str
    status: GateStatus


class NearDecision(BaseModel):
    """The decision before or after another one: enough to show it."""

    id: str
    question: str
    decision: str | None
    decision_date: str | None


class DecisionOut(Record):
    question: str
    alternatives: str | None
    rationale: str | None
    decision: str | None
    evidence: str | None
    decision_date: str | None
    revisit_date: str | None
    revisit_overdue: bool  # the revisit day has passed and the decision is not superseded
    status: DecisionStatus
    supersedes: NearDecision | None
    superseded_by: NearDecision | None
    tasks: list[LinkedTask]
    milestones: list[LinkedMilestone]


class DecisionArchivedOut(SavedOut):
    current_again: str | None  # the id of the decision that the archived one had superseded


class WeeklyReviewItemOut(Record):
    week_start: str  # a Monday
    week_end: str
    accomplishments: str | None
    blockers: str | None
    lessons: str | None
    rest_plan: str | None
    minutes_worked: int | None
    priorities: list[str]  # for the week after
    finished_at: str | None  # null for a draft
    archived_at: str | None


class CompletedTask(BaseModel):
    id: str
    external_id: str | None
    title: str


class GateReviewed(BaseModel):
    id: str
    external_id: str | None
    title: str
    decision: GateStatus


class DecisionMade(BaseModel):
    id: str
    question: str
    decision: str


class WeekFigures(BaseModel):
    """What happened in the week, then how the project stood when the figures were taken. Finished reviews store
    them in this form, so a field added later must be optional."""

    completed: list[CompletedTask]  # still done when the figures were taken
    gate_reviews: list[GateReviewed]
    decisions: list[DecisionMade]  # with a decision date in the week
    planned: list[str]  # the priorities from the review of the week before
    currency: str
    spent_in_week: Money  # expenses less refunds, without those marked as not counted
    entries_in_week: int
    spent: Money
    remaining: Money | None
    tasks: int
    tasks_done: int
    tasks_open: int
    tasks_blocked: int
    tasks_overdue: int
    unresolved_risks: int
    highest_risk: int | None
    unresolved_assets: int
    minutes_recorded: int | None = None  # on the Time page; null in a review finished before there was one (LC-16a)


class WeeklyReviewOut(WeeklyReviewItemOut):
    figures: WeekFigures


class GithubLabel(BaseModel):
    name: str
    issues: int  # how many have it


class GithubItem(BaseModel):
    item: str  # its number on GitHub: "#12" for an issue, "M3" for a milestone
    title: str


class GithubLeftOut(GithubItem):
    reason: str


class GithubNew(GithubItem):
    type: Literal["issue", "task", "milestone"]
    status: str  # the status it gets here
    milestone: str | None  # the one it is linked to; only tasks have a milestone here
    target_date: str | None  # of a milestone
    notes: list[str]  # what is not taken over as it is


class GithubField(BaseModel):
    name: Literal["title", "text", "status", "target_date"]
    here: str | None
    github: str | None  # for a status: what that of GitHub becomes here
    changed_here: bool  # both sides changed it since the last import
    suggested: bool  # only GitHub changed it, and it is no deadline


class GithubChange(GithubItem):
    type: Literal["issue", "task", "milestone"]
    fields: list[GithubField]
    notes: list[str]


class GithubPreviewOut(BaseModel):
    repository: str
    labels: list[GithubLabel]
    issues: int
    milestones: int
    pull_requests: int  # in the file, and never imported
    rules: GithubRules | None  # as given, or of the last import; null: nothing was compared yet
    new: list[GithubNew]
    changes: list[GithubChange]  # changed on GitHub since the last import
    left_out: list[GithubLeftOut]
    unchanged: int
    kept: int  # differ only because they were changed here
    older: int  # the file has an older state than the last import
    digest: str | None  # for the import


class GithubImportedOut(BaseModel):
    issues: int
    tasks: int
    milestones: int
    updated: int
    backup: str  # made just before the import


class SharedTime(BaseModel):
    """Another session at the same time."""

    id: str
    started_at: str
    ended_at: str | None  # null for the running timer


class TimeSessionOut(Record):
    task_id: str | None
    task: LinkedTask | None  # also when the task was archived
    started_at: str  # a UTC time, or only a day when the hours are not known
    ended_at: str | None  # null with only a day, and while the timer runs
    duration_minutes: int | None  # the time worked, without breaks; null only while the timer runs
    notes: str | None
    overlaps: list[SharedTime]  # worked out, never stored


class TimerOut(BaseModel):
    running: TimeSessionOut | None


class TimerStoppedOut(SavedOut):
    minutes: int
    overlaps: int  # how many other sessions share time with it


class TimeSummaryOut(BaseModel):
    minutes: int
    sessions: int
    minutes_without_task: int
    overlapping: int  # sessions that share time with another, whose shared time is counted in each


class TaskTimeOut(LinkedTask):
    estimate_minutes: int | None
    minutes: int  # in the period
    total_minutes: int  # in all sessions, to compare with the estimate


class ResourceBase(Record):
    title: str
    source_url: str | None
    source_date: str | None
    filename: str | None  # of an imported guide
    tags: list[str]
    files: list[FileOut]
    tasks: list[LinkedTask]


class ResourceItemOut(ResourceBase):
    """A resource in a list, without its text."""

    excerpt: str | None  # the first line of the text that matches the search


class ResourceOut(ResourceBase):
    body_markdown: str | None


class ResourceVersionItemOut(BaseModel):
    id: str
    saved_at: str
    characters: int


class ResourceVersionOut(ResourceVersionItemOut):
    body_markdown: str


class TagCount(BaseModel):
    tag: str
    count: int


class TagsOut(BaseModel):
    items: list[TagCount]


class BackupOut(BaseModel):
    filename: str
    kind: str
    created_local: str
    size: int


class StorageOut(BaseModel):
    """Where the data is on this computer."""

    data_folder: str
    backups_folder: str
    database_version: int


class BackupMadeOut(BaseModel):
    filename: str
    files: int  # attached files in it
    missing_files: int  # attached files that were missing or damaged, so they are not in it


class DataCounts(BaseModel):
    projects: int  # archived projects included
    archived_projects: int
    tasks: int
    milestones: int


class BackupProject(BaseModel):
    name: str
    archived: bool


class RestorePreviewOut(BaseModel):
    restore_id: str
    filename: str
    version: int
    upgraded_to: int | None
    counts: DataCounts
    current: DataCounts
    files: int  # attached files the backup refers to
    missing_files: int  # those that are neither in the backup nor in the current data
    projects: list[BackupProject]  # the first 20: active, then archived, by name


class RestoredOut(BaseModel):
    restored: str
    rollback_backup: str


class ImportCounts(BaseModel):
    tasks: int
    milestones: int
    months: int
    recurring_tasks: int


class ImportWarning(BaseModel):
    code: str
    message: str
    field: str | None = None
    count: int | None = None
    files: list[str] | None = None


class ImportPreviewOut(BaseModel):
    """`duplicate`: the archive is already imported as project `id`, and nothing was or would be imported."""

    duplicate: bool
    id: str | None = None
    archived: bool | None = None
    counts: ImportCounts
    resources: int
    digest: str
    warnings: list[ImportWarning]


class ImportCommitOut(ImportPreviewOut):
    """201 with the new project `id` and the pre-import `backup`, or 200 with `duplicate`: nothing was imported."""

    backup: str | None = None


class UploadOut(BaseModel):
    upload_id: str
    part_size: int  # the most bytes that one part can have


class UploadPartOut(BaseModel):
    received: int  # bytes so far


class ProjectHere(BaseModel):
    name: str
    archived: bool


class ProjectFilePreviewOut(BaseModel):
    """What is in a project file that passed every check, and what an import would do."""

    name: str
    archived: bool  # the project is archived in the file, and stays so
    exported_at: str
    upgraded_from: int | None  # the database version it was made with, when that is older
    counts: dict[str, int]  # rows by table, without the empty ones
    files: int  # attached files in it
    missing_files: int  # attached files that neither the file nor this computer has
    timer_running: bool  # its timer was running, and goes on from the same start
    exists: ProjectHere | None  # the same project is here: it can only be imported as a separate copy
    new_ids: bool  # some of its IDs are used here, so the import gives it new ones
    digest: str  # for the import


class ProjectFileImportedOut(BaseModel):
    id: str
    archived: bool
    new_ids: bool
    backup: str  # made just before the import


class TemplateOut(BaseModel):
    """A template a new project can start from (LC-19a). `counts`: the records it adds, by table."""

    id: str
    name: str
    description: str
    counts: dict[str, int]


class OkOut(BaseModel):
    ok: Literal[True]


class HealthOut(BaseModel):
    status: str
    version: str


class SessionOut(BaseModel):
    csrf: str


class StoppingOut(BaseModel):
    status: str


class CampaignOut(Record):
    title: str
    objective: str | None
    start_date: str | None
    end_date: str | None
    status: CampaignStatus
    # What is in it now.
    content: int
    posts: int
    published: int


class LinkedCampaign(BaseModel):
    id: str
    title: str
    status: CampaignStatus


class LinkedAsset(BaseModel):
    id: str
    name: str
    rights_status: RightsStatus


class PostOut(Record):
    content_id: str
    content_title: str
    platform: str
    state: PostState
    # A whole day, or a time: stored in UTC, and shown as entered, on the clock of `timezone`.
    scheduled_date: str | None
    scheduled_utc: str | None
    timezone: str | None
    scheduled_local: str | None
    scheduled_fold: int | None
    published_date: str | None
    url: str | None
    # Typed in by the user; null is not known, which is not zero.
    results_date: str | None
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    clicks: int | None
    results_note: str | None


class ContentOut(Record):
    title: str
    concept: str | None
    status: ContentStatus
    campaign: LinkedCampaign | None
    assets: list[LinkedAsset]
    posts: list[PostOut]


class OutreachOut(Record):
    creator_id: str
    creator_name: str
    date: str | None  # null for a draft
    channel: str | None
    message: str | None
    response: str | None
    followup_date: str | None


class CreatorOut(Record):
    name: str
    platform: str | None
    contact: str | None
    fit_note: str | None
    ai_policy: AiPolicy
    policy_source: str | None
    policy_checked_date: str | None
    opted_out: bool
    # From the latest contact; drafts do not count.
    last_contact: str | None
    follow_up: str | None
    suggestion: Suggestion | None  # always null for a creator who opted out
    outreach: list[OutreachOut]  # drafts first, then the latest
