"""Read queries backing the public pages and the JSON API.

Kept in one place so the HTML routes and the API cannot answer the same
question differently.
"""
from __future__ import annotations

import colorsys
import re
import unicodedata
from enum import Enum

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.config import settings
from app.models import Category, Inquiry, InquiryStatus, Photo, Series
from app.schemas import PhotoOut, PhotoPage, SeriesOut, SiteStats
from app.services import images

MAX_PAGE_SIZE = 60
DEFAULT_PAGE_SIZE = 13  # matches the archive's first screen in artboard 2c


class PhotoSort(str, Enum):
    """The ways the Pictures page can be ordered. The first is the default."""

    album = "album"
    newest = "newest"
    oldest = "oldest"
    name = "name"
    colour = "colour"

    @property
    def label(self) -> str:
        return {
            "album": "Album order",
            "newest": "Newest first",
            "oldest": "Oldest first",
            "name": "Name, A to Z",
            "colour": "Colour",
        }[self.value]


# A picture with no date is neither new nor old, so it comes last both ways.
_ORDER_BY = {
    PhotoSort.album: (Photo.position.asc(), Photo.id.desc()),
    PhotoSort.newest: (Photo.captured_at.desc().nulls_last(), Photo.id.desc()),
    PhotoSort.oldest: (Photo.captured_at.asc().nulls_last(), Photo.id.asc()),
}


def _name_key(title: str) -> list:
    """So that "Birds 10" follows "Birds 9" rather than "Birds 1"."""
    return [
        (0, int(part), "") if part.isdecimal() else (1, 0, part)
        for part in re.split(r"(\d+)", title.casefold())
        if part
    ]


def _colour_key(hex_colour: str) -> tuple:
    """Round the colour wheel from red, dark to light; the greys come last."""
    try:
        r, g, b = (int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
    except ValueError:
        return (2, 0, 0.0)
    hue, light, _ = colorsys.rgb_to_hls(r, g, b)
    if max(r, g, b) - min(r, g, b) < 0.06:
        return (1, 0, light)
    # Red sits on both ends of the wheel. Half a step over keeps it together.
    return (0, int((hue * 12 + 0.5) % 12), light)


def slugify(value: str, *, max_length: int = 120) -> str:
    normalised = unicodedata.normalize("NFKD", value)
    ascii_only = normalised.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-").lower()
    return (slug or "untitled")[:max_length]


def unique_slug(db: Session, model, value: str) -> str:
    base = slugify(value)
    candidate = base
    n = 2
    while db.scalar(select(model.id).where(model.slug == candidate)) is not None:
        suffix = f"-{n}"
        candidate = f"{base[: 120 - len(suffix)]}{suffix}"
        n += 1
    return candidate


def to_photo_out(photo: Photo) -> PhotoOut:
    out = PhotoOut.model_validate(photo)
    out.src = images.src_for(photo.filename, photo.width)
    out.srcset = images.srcset_for(photo.filename, photo.width)
    out.full = images.full_src_for(photo.filename)
    # The viewer footer wants a year and a series name; prefer the date the
    # frame was taken, and fall back to the series it belongs to.
    if photo.captured_at is not None:
        out.year = photo.captured_at.year
    elif photo.series is not None:
        out.year = photo.series.year
    out.series_title = photo.series.title if photo.series is not None else None
    out.subject = photo.category.label
    return out


def list_photos(
    db: Session,
    *,
    category: Category | None = None,
    series_id: int | None = None,
    search: str | None = None,
    offset: int = 0,
    limit: int | None = DEFAULT_PAGE_SIZE,
    include_unpublished: bool = False,
    sort: PhotoSort = PhotoSort.album,
) -> PhotoPage:
    """One page of pictures, or with `limit=None` all of them from `offset` on."""
    if limit is not None:
        limit = max(1, min(limit, MAX_PAGE_SIZE))
    offset = max(0, offset)

    filters = []
    if not include_unpublished:
        filters.append(Photo.is_published.is_(True))
    if category is not None:
        filters.append(Photo.category == category)
    if series_id is not None:
        filters.append(Photo.series_id == series_id)
    if search:
        term = f"%{search.strip().lower()}%"
        filters.append(
            func.lower(Photo.title).like(term)
            | func.lower(func.coalesce(Photo.caption, "")).like(term)
            | func.lower(func.coalesce(Photo.location, "")).like(term)
        )

    total = db.scalar(select(func.count()).select_from(Photo).where(*filters)) or 0
    query = select(Photo).options(joinedload(Photo.series))
    if sort in _ORDER_BY:
        query = query.where(*filters).order_by(*_ORDER_BY[sort]).offset(offset)
        rows = db.scalars(query.limit(limit) if limit is not None else query).all()
    else:
        # Orders a database cannot express: worked out from the two short
        # columns they need, then only the pictures on this page are read.
        keys = db.execute(
            select(Photo.id, Photo.title, Photo.placeholder_color).where(*filters)
        ).all()
        if sort is PhotoSort.name:
            keys.sort(key=lambda k: (_name_key(k.title), k.id))
        else:
            keys.sort(key=lambda k: (_colour_key(k.placeholder_color), k.id))
        ids = [k.id for k in keys[offset : None if limit is None else offset + limit]]
        found = {p.id: p for p in db.scalars(query.where(Photo.id.in_(ids)))}
        rows = [found[i] for i in ids if i in found]

    return PhotoPage(
        items=[to_photo_out(p) for p in rows],
        total=total,
        offset=offset,
        limit=len(rows) if limit is None else limit,
        has_more=offset + len(rows) < total,
    )


def get_photo_by_slug(db: Session, slug: str) -> Photo | None:
    return db.scalar(
        select(Photo).options(joinedload(Photo.series)).where(Photo.slug == slug)
    )


def featured_photos(db: Session, limit: int = 3) -> list[Photo]:
    """The work index on the home page: featured first, newest otherwise."""
    rows = db.scalars(
        select(Photo).options(joinedload(Photo.series))
        .where(Photo.is_published.is_(True), Photo.is_featured.is_(True))
        .order_by(Photo.position.asc(), Photo.id.desc())
        .limit(limit)
    ).all()
    if len(rows) < limit:
        seen = {p.id for p in rows}
        filler = db.scalars(
            select(Photo).options(joinedload(Photo.series))
            .where(Photo.is_published.is_(True))
            .order_by(Photo.position.asc(), Photo.id.desc())
            .limit(limit * 3)
        ).all()
        for p in filler:
            if p.id not in seen:
                rows.append(p)
                seen.add(p.id)
            if len(rows) == limit:
                break
    return list(rows[:limit])


def hero_photo(db: Session) -> Photo | None:
    """The opening frame — the first featured photograph, else the newest."""
    return db.scalar(
        select(Photo).options(joinedload(Photo.series))
        .where(Photo.is_published.is_(True))
        .order_by(Photo.is_featured.desc(), Photo.position.asc(), Photo.id.desc())
        .limit(1)
    )


def recent_photos(db: Session, limit: int = 5) -> list[Photo]:
    """The newest pictures by when they were taken, as the camera recorded it.

    Not by when they were uploaded: a whole archive goes up in an afternoon,
    in folder order. A file with no date cannot claim to be recent, so those
    come last.
    """
    return list(
        db.scalars(
            select(Photo).options(joinedload(Photo.series))
            .where(Photo.is_published.is_(True))
            .order_by(Photo.captured_at.desc().nulls_last(), Photo.id.desc())
            .limit(limit)
        ).all()
    )


def list_series(
    db: Session, *, include_unpublished: bool = False
) -> list[Series]:
    stmt = select(Series).options(selectinload(Series.photos))
    if not include_unpublished:
        stmt = stmt.where(Series.is_published.is_(True))
    return list(
        db.scalars(stmt.order_by(Series.position.asc(), Series.year.desc())).all()
    )


def get_series_by_slug(db: Session, slug: str) -> Series | None:
    return db.scalar(
        select(Series).options(selectinload(Series.photos)).where(Series.slug == slug)
    )


def to_series_out(series: Series) -> SeriesOut:
    out = SeriesOut.model_validate(series)
    out.photo_count = series.photo_count
    return out


def category_counts(db: Session) -> dict[str, int]:
    """Counts for the archive filter chips, keyed by category value plus "all"."""
    rows = db.execute(
        select(Photo.category, func.count())
        .where(Photo.is_published.is_(True))
        .group_by(Photo.category)
    ).all()
    counts = {c.value: 0 for c in Category}
    for category, count in rows:
        key = category.value if isinstance(category, Category) else str(category)
        counts[key] += count
    counts["all"] = sum(counts[c.value] for c in Category)
    return counts


def set_cover(db: Session, photo: Photo, cover_for: str | None) -> None:
    """Choose or unchoose a cover, standing down whichever held the place."""
    cover_for = cover_for if cover_for in ("album", "main") and photo.series_id else None
    if cover_for:
        db.execute(
            update(Photo)
            .where(Photo.series_id == photo.series_id, Photo.id != photo.id)
            .values(cover_for=None)
        )
    if cover_for == "main":
        db.execute(
            update(Photo)
            .where(Photo.category == photo.category, Photo.id != photo.id,
                   Photo.cover_for == "main")
            .values(cover_for="album")
        )
    photo.cover_for = cover_for


def main_albums(albums: list[SeriesOut]) -> list[dict]:
    """The five main albums, each holding the albums filed under it.

    Shaped like an album so the same cover draws both. The cover is the
    photograph chosen for it, or else the one its first album wears; a main
    album with nothing in it is left out.
    """
    mains = []
    for category in Category:
        inside = [a for a in albums if a.category == category and a.photo_count]
        if inside:
            chosen = [a for a in inside if a.thumbs and a.thumbs[0].cover_for == "main"]
            mains.append({
                "slug": category.value,
                "title": category.label,
                "albums": inside,
                "photo_count": sum(a.photo_count for a in inside),
                "thumbs": (chosen or inside)[0].thumbs,
            })
    return mains


def site_stats(db: Session) -> SiteStats:
    frames = db.scalar(
        select(func.count()).select_from(Photo).where(Photo.is_published.is_(True))
    ) or 0
    series_count = db.scalar(
        select(func.count()).select_from(Series).where(Series.is_published.is_(True))
    ) or 0
    commissions = db.scalar(
        select(func.count())
        .select_from(Inquiry)
        .where(Inquiry.status == InquiryStatus.replied)
    ) or 0
    return SiteStats(
        frames_online=frames,
        years_shooting=settings.years_shooting,
        commissions=commissions,
        ongoing_series=series_count,
    )


def menu_extras(db: Session) -> dict:
    """Counts and the preview plate for the full-screen navigation overlay."""
    counts = category_counts(db)
    series_total = db.scalar(
        select(func.count()).select_from(Series).where(Series.is_published.is_(True))
    ) or 0
    latest = recent_photos(db, 1)
    return {
        "menu_counts": {
            "archive": str(counts["all"]),
            "series": f"{series_total:02d}",
        },
        "menu_photo": to_photo_out(latest[0]) if latest else None,
    }
