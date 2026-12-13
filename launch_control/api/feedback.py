"""Feedback routes: reports, their review by hand, themes (LC-13c), and suggestions by an AI (LC-14a)."""

import datetime
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.api.tasks import Today
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import (
    AnalysisPreviewOut,
    CreatedOut,
    FeedbackOut,
    FeedbackSummaryOut,
    Page,
    SavedOut,
    ThemeOut,
)
from launch_control.schemas import (
    AnalysisIn,
    AnalysisPreviewIn,
    ArchiveIn,
    FeedbackCategory,
    FeedbackIn,
    FeedbackPatch,
    FeedbackStatus,
    FeedbackTaskIn,
    Sentiment,
    ThemeIn,
    ThemePatch,
)
from launch_control.services import analyses, feedback
from launch_control.services.budget import owner


router = APIRouter()


@router.get("/api/v1/projects/{p}/feedback", response_model=Page[FeedbackOut])
def list_feedback(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    category: FeedbackCategory | None = None,
    sentiment: Sentiment | None = None,
    status: FeedbackStatus | None = None,
    theme: Annotated[str | None, Query(max_length=64)] = None,
    critical_unlinked: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Reports: those nobody reviewed first, then the latest. `critical_unlinked`: rated critical, not decided, and
    without a linked issue. `q` searches every text field."""
    with db() as c:
        c.execute("BEGIN")
        return feedback.list_feedback(
            c,
            p,
            q=q,
            source=source,
            category=category,
            sentiment=sentiment,
            status=status,
            theme=theme,
            critical_unlinked=critical_unlinked,
            cursor=cursor,
            limit=limit,
        )


@router.get("/api/v1/projects/{p}/feedback-summary", response_model=FeedbackSummaryOut)
def feedback_summary(p: str):
    """How many reports there are, how many still need the user, and where they came from."""
    with db() as c:
        c.execute("BEGIN")
        return feedback.summary(c, p)


@router.get("/api/v1/projects/{p}/feedback/{i}", response_model=FeedbackOut)
def get_feedback(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return feedback.get(c, p, i)


@router.post("/api/v1/projects/{p}/feedback", status_code=201, response_model=CreatedOut)
def add_feedback(p: str, body: FeedbackIn, today: Today = None):
    """One report, with its text as it was written. The same ID in the same source is refused (422). The same text is
    refused (409, `same_text`) until `same_text_ok` says that it is another report. `today` is the user's local day."""
    with db() as c:
        write_tx(c)
        return {"id": feedback.add(c, p, body.model_dump(), today or datetime.date.today())}


@router.patch("/api/v1/projects/{p}/feedback/{i}", response_model=SavedOut)
def edit_feedback(p: str, i: str, body: FeedbackPatch, today: Today = None):
    """Partial update of where the report came from and of its review. The original text cannot be changed. The audit
    log keeps each change of the status, categories, sentiment and severity. `analysis_id` marks the AI suggestion that
    the review was made from as used."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": feedback.edit(c, p, i, body.revision, b, day)}


@router.post("/api/v1/projects/{p}/feedback/{i}/task", status_code=201, response_model=CreatedOut)
def add_feedback_task(p: str, i: str, body: FeedbackTaskIn):
    """Make a task for the approved action and link it to the report. Returns the id of the task."""
    with db() as c:
        write_tx(c)
        return {"id": feedback.add_task(c, p, i, body.revision, body.title)}


@router.post("/api/v1/projects/{p}/feedback/{i}/remove-text", response_model=SavedOut)
def remove_feedback_text(p: str, i: str, body: ArchiveIn):
    """Remove the text, author, address, ID and AI suggestions for good, for privacy. The review and the links stay.
    Backups and exports made before still have them."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": feedback.remove_text(c, p, i, body.revision)}


@router.post("/api/v1/projects/{p}/feedback/{i}/analysis-preview", response_model=AnalysisPreviewOut)
def preview_analysis(p: str, i: str, body: AnalysisPreviewIn):
    """The exact text to give to an AI, without personal details. Nothing is stored or sent."""
    with db() as c:
        c.execute("BEGIN")
        owner(c, p)
        return analyses.preview(c, p, i, body.remove)


@router.post("/api/v1/projects/{p}/feedback/{i}/analyses", status_code=201, response_model=CreatedOut)
def add_analysis(p: str, i: str, body: AnalysisIn):
    """Keep the answer of an AI as a suggestion. It is refused as a whole (422, `bad_answer`) unless it has the form that
    was asked for and its excerpts are in the text. Nothing else about the report changes."""
    with db() as c:
        write_tx(c)
        owner(c, p)
        return {"id": analyses.add(c, p, i, body.model_dump())}


@router.post("/api/v1/projects/{p}/feedback/{i}/analyses/{a}/reject", response_model=SavedOut)
def reject_analysis(p: str, i: str, a: str, body: ArchiveIn):
    """The user does not agree with a suggestion. It is kept. Saving a review with `analysis_id` marks it as used."""
    with db() as c:
        write_tx(c)
        owner(c, p)
        return {"ok": True, "revision": analyses.decide(c, p, i, a, body.revision, "rejected")}


@router.delete("/api/v1/projects/{p}/feedback/{i}", response_model=SavedOut)
def archive_feedback(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": feedback.archive(c, p, i, revision)}


@router.get("/api/v1/projects/{p}/themes", response_model=Page[ThemeOut])
def list_themes(p: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Themes with the most reports first."""
    with db() as c:
        c.execute("BEGIN")
        return feedback.list_themes(c, p, cursor=cursor, limit=limit)


@router.post("/api/v1/projects/{p}/themes", status_code=201, response_model=CreatedOut)
def add_theme(p: str, body: ThemeIn):
    with db() as c:
        write_tx(c)
        return {"id": feedback.add_theme(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/themes/{i}", response_model=SavedOut)
def edit_theme(p: str, i: str, body: ThemePatch):
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": feedback.edit_theme(c, p, i, body.revision, b)}


@router.delete("/api/v1/projects/{p}/themes/{i}", response_model=SavedOut)
def archive_theme(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted. Its reports stay, without this theme."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": feedback.archive_theme(c, p, i, revision)}
