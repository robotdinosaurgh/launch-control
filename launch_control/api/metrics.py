"""Analytics routes: observations, their series and chart, and the CSV import (LC-15a)."""

import datetime
import sqlite3
from typing import Annotated
from fastapi import APIRouter, Query


from launch_control.api.tasks import Today
from launch_control.errors import ApiError
from launch_control.logs import log
from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import (
    CreatedOut,
    MetricChartOut,
    MetricImportedOut,
    MetricImportPreviewOut,
    MetricOut,
    MetricSeriesOut,
    Page,
    SavedOut,
)
from launch_control.schemas import MetricImportIn, MetricImportPreviewIn, MetricIn, MetricPatch
from launch_control.services import backups, metrics


router = APIRouter()
Name = Annotated[str | None, Query(max_length=200)]
RequiredName = Annotated[str, Query(min_length=1, max_length=200)]


@router.get("/api/v1/projects/{p}/metrics", response_model=Page[MetricOut])
def list_metrics(
    p: str,
    metric: Name = None,
    source: Name = None,
    unit: Name = None,
    denominator_unit: Name = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Observations, the latest day first. `denominator_unit` only counts together with `unit`; a unit without it finds
    the observations that are not counted from anything."""
    series = {"metric": metric, "source": source, "unit": unit, "denominator_unit": denominator_unit}
    with db() as c:
        c.execute("BEGIN")
        return metrics.list_metrics(c, p, series=series, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/metric-series", response_model=Page[MetricSeriesOut])
def list_metric_series(p: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """What has been observed: each metric in one unit from one source, by name, with its latest observation."""
    with db() as c:
        c.execute("BEGIN")
        return metrics.list_series(c, p, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/metric-chart", response_model=MetricChartOut)
def metric_chart(p: str, metric: RequiredName, source: RequiredName, unit: RequiredName, denominator_unit: Name = None):
    """The observations of one series by day, at most the latest 1,000. A value that is not known is null."""
    series = {"metric": metric, "source": source, "unit": unit, "denominator_unit": denominator_unit}
    with db() as c:
        c.execute("BEGIN")
        return metrics.chart(c, p, series)


@router.get("/api/v1/projects/{p}/metrics/{i}", response_model=MetricOut)
def get_metric(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return metrics.get(c, p, i)


@router.post("/api/v1/projects/{p}/metrics", status_code=201, response_model=CreatedOut)
def add_metric(p: str, body: MetricIn, today: Today = None):
    """One observation. Numbers are sent as text, such as "1234.5". There is one for each metric, unit, source and day.
    `today` is the user's local day."""
    with db() as c:
        write_tx(c)
        b = body.model_dump(exclude={"revision"})
        return {"id": metrics.add(c, p, b, today or datetime.date.today())}


@router.post("/api/v1/projects/{p}/metric-import/preview", response_model=MetricImportPreviewOut)
def preview_metric_import(p: str, body: MetricImportPreviewIn, today: Today = None):
    """What an import of this CSV file would do with each row. Changes nothing."""
    with db() as c:
        c.execute("BEGIN")
        columns = body.columns.model_dump() if body.columns else None
        return metrics.preview(c, p, body.content, columns, body.texts.model_dump(), today or datetime.date.today())


@router.post("/api/v1/projects/{p}/metric-import/commit", status_code=201, response_model=MetricImportedOut)
def commit_metric_import(p: str, body: MetricImportIn, today: Today = None):
    """Import a previewed file. It is sent again with the digest of its preview: 409 if any row would now be treated
    differently. Rejected rows stop the import, unless `leave_out_rejected` says that the user knows. The database is
    backed up once every check has passed."""
    with db() as c:
        write_tx(c)
        done = metrics.commit(
            c,
            p,
            body.content,
            body.columns.model_dump(),
            body.texts.model_dump(),
            body.digest,
            body.leave_out_rejected,
            today or datetime.date.today(),
        )
        # Taken while this transaction holds the write lock, so the copy is the state before the import.
        try:
            saved = backups.backup("pre-import")
        except (OSError, sqlite3.Error):
            log.exception("backup before import failed")
            raise ApiError(500, "The backup before import failed, so nothing was imported.") from None
        return {**done, "backup": saved}


@router.patch("/api/v1/projects/{p}/metrics/{i}", response_model=SavedOut)
def edit_metric(p: str, i: str, body: MetricPatch, today: Today = None):
    """Partial update. The audit log keeps every change of the numbers, the day and the names."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        day = today or datetime.date.today()
        return {"ok": True, "revision": metrics.edit(c, p, i, body.revision, b, day)}


@router.delete("/api/v1/projects/{p}/metrics/{i}", response_model=SavedOut)
def archive_metric(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports. The day can then be recorded again."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": metrics.archive(c, p, i, revision)}
