"""Asset routes: assets, the evidence for their licenses, and the review of their rights (LC-10a)."""

from typing import Annotated
from fastapi import APIRouter, Query, Response


from launch_control.pagination import MAX_LIMIT, Cursor, Limit
from launch_control.repository import db, write_tx
from launch_control.responses import (
    AssetOut,
    AssetReviewedOut,
    AssetReviewOut,
    AssetSavedOut,
    CreatedOut,
    Page,
    SavedOut,
)
from launch_control.schemas import AssetIn, AssetPatch, AssetReviewIn, FileIn, RightsStatus
from launch_control.services import assets, attachments


router = APIRouter()


@router.get("/api/v1/projects/{p}/assets", response_model=Page[AssetOut])
def list_assets(
    p: str,
    q: Annotated[str | None, Query(max_length=200)] = None,
    rights: RightsStatus | None = None,
    unresolved: bool | None = None,
    cursor: Cursor = None,
    limit: Limit = MAX_LIMIT,
):
    """Assets, those without cleared rights first. unresolved=true lists only those. `q` searches every text
    field of an asset."""
    with db() as c:
        c.execute("BEGIN")
        return assets.list_assets(c, p, q=q, rights=rights, unresolved=unresolved, cursor=cursor, limit=limit)


@router.get("/api/v1/projects/{p}/assets/{i}", response_model=AssetOut)
def get_asset(p: str, i: str):
    with db() as c:
        c.execute("BEGIN")
        return assets.get(c, p, i)


@router.post("/api/v1/projects/{p}/assets", status_code=201, response_model=CreatedOut)
def add_asset(p: str, body: AssetIn):
    """A new asset always has unknown rights: only a review clears them."""
    with db() as c:
        write_tx(c)
        return {"id": assets.add(c, p, body.model_dump(exclude={"revision"}))}


@router.patch("/api/v1/projects/{p}/assets/{i}", response_model=AssetSavedOut)
def edit_asset(p: str, i: str, body: AssetPatch):
    """Partial update. Changing the origin, version, source or license of a cleared asset takes the clearance
    back, and the answer says so (`reopened`)."""
    b = body.model_dump(exclude_unset=True, exclude={"revision"})
    with db() as c:
        write_tx(c)
        return assets.edit(c, p, i, body.revision, b)


@router.delete("/api/v1/projects/{p}/assets/{i}", response_model=SavedOut)
def archive_asset(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: it stays in backups and exports."""
    with db() as c:
        write_tx(c)
        return {"ok": True, "revision": assets.archive(c, p, i, revision)}


@router.post("/api/v1/projects/{p}/assets/{i}/review", response_model=AssetReviewedOut)
def review_asset(p: str, i: str, body: AssetReviewIn):
    """Record a decision on the rights. Every decision needs a note; clearing also needs the license."""
    with db() as c:
        write_tx(c)
        return assets.review(c, p, i, body.revision, body.decision, body.review_note)


@router.get("/api/v1/projects/{p}/assets/{i}/reviews", response_model=Page[AssetReviewOut])
def asset_reviews(p: str, i: str, cursor: Cursor = None, limit: Limit = MAX_LIMIT):
    """Every change of an asset's rights, newest first."""
    with db() as c:
        c.execute("BEGIN")
        return assets.history(c, p, i, cursor, limit)


@router.post("/api/v1/projects/{p}/assets/{i}/evidence", status_code=201, response_model=CreatedOut)
def add_evidence(p: str, i: str, body: FileIn):
    """Attach a PDF, picture or plain text of at most 8 MB, as base64."""
    data = attachments.decode(body.content)
    with db() as c:
        write_tx(c)
        return {"id": assets.add_evidence(c, p, i, body.filename, data)}


@router.get("/api/v1/projects/{p}/evidence/{i}", response_class=Response)
def download_evidence(p: str, i: str):
    """The file, checked against its stored hash. Always a download, never shown by the browser."""
    with db() as c:
        c.execute("BEGIN")
        row, data = attachments.read(c, assets.EVIDENCE, p, i)
    headers = {"Content-Disposition": attachments.disposition(row["filename"])}
    return Response(data, media_type="application/octet-stream", headers=headers)


@router.delete("/api/v1/projects/{p}/evidence/{i}", response_model=AssetSavedOut)
def remove_evidence(p: str, i: str, revision: Annotated[int, Query(ge=1)]):
    """Archived, not deleted: the file stays stored and in backups. `revision` is the file's. A cleared asset
    goes back to needs_review."""
    with db() as c:
        write_tx(c)
        return assets.remove_evidence(c, p, i, revision)
