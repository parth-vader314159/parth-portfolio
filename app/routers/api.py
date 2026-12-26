"""Public JSON API.

Backs the archive's filter/pagination without a reload and accepts the
contact form. Read endpoints only ever expose published rows.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Category
from app.schemas import (
    InquiryCreate,
    PhotoOut,
    PhotoPage,
    SeriesDetail,
    SeriesOut,
    SiteStats,
)
from app.services import gallery
from app.services.inquiries import InquiryRateLimited, receive_brief

router = APIRouter(prefix="/api", tags=["public"])


@router.get("/photos", response_model=PhotoPage)
def list_photos(
    category: Category | None = None,
    series: str | None = None,
    q: str | None = Query(default=None, max_length=120),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=gallery.DEFAULT_PAGE_SIZE, ge=1, le=gallery.MAX_PAGE_SIZE),
    sort: gallery.PhotoSort = gallery.PhotoSort.album,
    show: Literal["all"] | None = None,
    db: Session = Depends(get_db),
) -> PhotoPage:
    series_id = None
    if series:
        found = gallery.get_series_by_slug(db, series)
        if found is None or not found.is_published:
            raise HTTPException(status_code=404, detail="Series not found")
        series_id = found.id

    page = gallery.list_photos(
        db, category=category, series_id=series_id, search=q, sort=sort,
        offset=offset, limit=None if show == "all" else limit,
    )
    # The client renders a "category · location" strap under each plate.
    for item in page.items:
        item.meta = item.category.label + (f" · {item.location}" if item.location else "")
    return page


@router.get("/photos/{slug}", response_model=PhotoOut)
def get_photo(slug: str, db: Session = Depends(get_db)) -> PhotoOut:
    photo = gallery.get_photo_by_slug(db, slug)
    if photo is None or not photo.is_published:
        raise HTTPException(status_code=404, detail="Photograph not found")
    return gallery.to_photo_out(photo)


@router.get("/series", response_model=list[SeriesOut])
def list_series(db: Session = Depends(get_db)) -> list[SeriesOut]:
    return [gallery.to_series_out(s) for s in gallery.list_series(db)]


@router.get("/series/{slug}", response_model=SeriesDetail)
def get_series(slug: str, db: Session = Depends(get_db)) -> SeriesDetail:
    series = gallery.get_series_by_slug(db, slug)
    if series is None or not series.is_published:
        raise HTTPException(status_code=404, detail="Series not found")
    detail = SeriesDetail.model_validate(series)
    detail.photo_count = series.photo_count
    detail.photos = [gallery.to_photo_out(p) for p in series.photos if p.is_published]
    return detail


@router.get("/categories")
def category_counts(db: Session = Depends(get_db)) -> dict:
    counts = gallery.category_counts(db)
    return {
        "all": counts["all"],
        "categories": [
            {
                "value": c.value,
                "label": c.label,
                "short_label": c.short_label,
                "count": counts[c.value],
            }
            for c in Category
        ],
    }


@router.get("/stats", response_model=SiteStats)
def site_stats(db: Session = Depends(get_db)) -> SiteStats:
    return gallery.site_stats(db)


@router.post("/inquiries", status_code=status.HTTP_201_CREATED)
def submit_inquiry(
    payload: InquiryCreate, request: Request, db: Session = Depends(get_db)
) -> dict:
    try:
        confirmed = receive_brief(db, payload, request.client.host if request.client else None)
    except InquiryRateLimited:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You've sent a few already — try again in a minute.",
        )
    # Deliberately thin: never echo the stored row back to an anonymous caller.
    return {"ok": True, "message": "Brief received.", "confirmed": confirmed}
