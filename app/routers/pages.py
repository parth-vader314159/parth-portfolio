"""Server-rendered pages. One route per artboard in the design canvas."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.db import get_db
from app.deps import base_context, templates
from app.models import Category, Photo, Series, ShootType
from app.schemas import InquiryCreate
from app.services import gallery
from app.services.inquiries import InquiryRateLimited, receive_brief

router = APIRouter()

ARCHIVE_PAGE_SIZE = gallery.DEFAULT_PAGE_SIZE


def _year_from(db: Session) -> int:
    earliest = db.scalar(select(func.min(Series.year)))
    return earliest or datetime.now(timezone.utc).year


@router.get("/", response_class=HTMLResponse, name="home")
def home(request: Request, db: Session = Depends(get_db)):
    series_list = gallery.list_series(db)
    hero = gallery.hero_photo(db)
    counts = gallery.category_counts(db)

    # The canvas isolates one frame between the statement and the instrument.
    featured = gallery.featured_photos(db, limit=2)
    solo = featured[1] if len(featured) > 1 else (featured[0] if featured else None)

    rows = _album_rows(db)

    # "New — <series>, <year>": the most recent body of work.
    latest = max(series_list, key=lambda x: x.year) if series_list else None

    return templates.TemplateResponse(
        request,
        "index.html",
        base_context(
            request,
            "index",
            hero=gallery.to_photo_out(hero) if hero else None,
            solo=gallery.to_photo_out(solo) if solo else None,
            solo_index=(solo.position + 1) if solo else 1,
            main_albums=gallery.main_albums(rows),
            latest_series=gallery.to_series_out(latest) if latest else None,
            subjects=[c.label for c in Category if counts.get(c.value)],
            stats=gallery.site_stats(db),
            # The grid under the albums on the Gallery's landing screen.
            recent=[gallery.to_photo_out(p) for p in gallery.recent_photos(db, 8)],
            category_counts=counts,
            year_from=_year_from(db),
            **gallery.menu_extras(db),
        ),
    )


@router.get("/archive", response_class=HTMLResponse, name="archive")
def archive(
    request: Request,
    category: str | None = None,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    active = None
    if category:
        active = Category.find(category)
        if active is None:
            # Unknown filter — show everything rather than a dead end.
            return RedirectResponse(request.url_for("archive"), status_code=302)
        if active.value != category:
            target = request.url_for("archive").include_query_params(category=active.value)
            return RedirectResponse(target, status_code=301)

    # A deep-linked "Load more" URL renders every frame up to that offset so
    # the page matches what the reader would have had after clicking.
    limit = max(ARCHIVE_PAGE_SIZE, min(offset + ARCHIVE_PAGE_SIZE, gallery.MAX_PAGE_SIZE))
    page_data = gallery.list_photos(db, category=active, offset=0, limit=limit)

    return templates.TemplateResponse(
        request,
        "archive.html",
        base_context(
            request,
            "archive",
            page_data=page_data,
            active_category=active,
            categories=list(Category),
            category_counts=gallery.category_counts(db),
            year_from=_year_from(db),
            **gallery.menu_extras(db),
        ),
    )


def _album_rows(db: Session) -> list:
    """Every published album with its cover, ready to be drawn as a tile."""
    rows = []
    for item in gallery.list_series(db):
        out = gallery.to_series_out(item)
        published = [p for p in item.photos if p.is_published]
        out.thumbs = [gallery.to_photo_out(p) for p in published[:1]]
        rows.append(out)
    return rows


@router.get("/series", response_class=HTMLResponse, name="series_index")
def series_index(request: Request, db: Session = Depends(get_db)):
    return templates.TemplateResponse(
        request,
        "series_index.html",
        base_context(
            request,
            "series",
            main_albums=gallery.main_albums(_album_rows(db)),
            **gallery.menu_extras(db),
        ),
    )


@router.get("/albums/{name}", response_class=HTMLResponse, name="main_album")
def main_album(name: str, request: Request, db: Session = Depends(get_db)):
    """One of the five main albums: the albums inside it."""
    category = Category.find(name)
    if category is not None and category.value != name:
        return RedirectResponse(
            request.url_for("main_album", name=category.value), status_code=301
        )
    mains = gallery.main_albums(_album_rows(db))
    current = next((m for m in mains if category and m["slug"] == category.value), None)
    if current is None:
        raise HTTPException(status_code=404, detail="Album not found")

    return templates.TemplateResponse(
        request,
        "main_album.html",
        base_context(
            request,
            "series",
            main=current,
            main_albums=mains,
            **gallery.menu_extras(db),
        ),
    )


# Albums that were folded into another, so links to them still land.
MERGED_ALBUMS = {"moto-expo-arrivals": "moto-expo"}


@router.get("/series/{slug}", response_class=HTMLResponse, name="series_detail")
def series_detail(slug: str, request: Request, db: Session = Depends(get_db)):
    series = gallery.get_series_by_slug(db, slug)
    if series is None or not series.is_published:
        if slug in MERGED_ALBUMS:
            return RedirectResponse(
                request.url_for("series_detail", slug=MERGED_ALBUMS[slug]), status_code=301
            )
        raise HTTPException(status_code=404, detail="Series not found")

    photos = [p for p in series.photos if p.is_published]

    # Its neighbours are the albums in the same main album, so "Next album"
    # and the chip row never wander out of it.
    published = [x for x in gallery.list_series(db) if x.category == series.category]
    ids = [x.id for x in published]
    index = ids.index(series.id) + 1 if series.id in ids else 1
    following = published[index % len(published)] if len(published) > 1 else None

    # Location is read off the frames rather than stored on the series.
    places = [p.location for p in photos if p.location]
    location = Counter(places).most_common(1)[0][0] if places else None

    return templates.TemplateResponse(
        request,
        "series_detail.html",
        base_context(
            request,
            "series",
            series=gallery.to_series_out(series),
            series_index=index,
            series_location=location,
            next_series=gallery.to_series_out(following) if following else None,
            cover=gallery.to_photo_out(photos[0]) if photos else None,
            # v5's album screen is a full grid, not a cover plus a pair.
            photos=[gallery.to_photo_out(p) for p in photos],
            # The chip row across the top switches between albums.
            siblings=[gallery.to_series_out(x) for x in published],
            **gallery.menu_extras(db),
        ),
    )


@router.get("/photo/{slug}", response_class=HTMLResponse, name="photo_detail")
def photo_detail(slug: str, request: Request, db: Session = Depends(get_db)):
    photo = gallery.get_photo_by_slug(db, slug)
    if photo is None or not photo.is_published:
        raise HTTPException(status_code=404, detail="Photograph not found")

    related = db.scalars(
        select(Photo).options(joinedload(Photo.series))
        .where(
            Photo.is_published.is_(True),
            Photo.category == photo.category,
            Photo.id != photo.id,
        )
        .order_by(Photo.position.asc(), Photo.id.desc())
        .limit(3)
    ).all()

    series = db.get(Series, photo.series_id) if photo.series_id else None

    return templates.TemplateResponse(
        request,
        "photo_detail.html",
        base_context(
            request,
            "archive",
            photo=gallery.to_photo_out(photo),
            series=gallery.to_series_out(series) if series and series.is_published else None,
            related=[gallery.to_photo_out(p) for p in related],
            **gallery.menu_extras(db),
        ),
    )


@router.get("/about", response_class=HTMLResponse, name="about")
def about(request: Request, db: Session = Depends(get_db)):
    portrait = db.scalar(
        select(Photo)
        .where(Photo.is_published.is_(True), Photo.category == Category.portrait)
        .order_by(Photo.position.asc(), Photo.id.desc())
        .limit(1)
    )
    counts = gallery.category_counts(db)
    shoot_kinds = [c.label for c in Category if counts.get(c.value)]

    return templates.TemplateResponse(
        request,
        "about.html",
        base_context(
            request,
            "about",
            portrait=gallery.to_photo_out(portrait) if portrait else None,
            stats=gallery.site_stats(db),
            shoot_kinds=shoot_kinds or [c.label for c in Category],
            strip=[
                gallery.to_photo_out(p)
                for p in gallery.recent_photos(db, 3)
                if portrait is None or p.id != portrait.id
            ],
            **gallery.menu_extras(db),
        ),
    )


def _contact_context(request: Request, db: Session | None = None, **extra) -> dict:
    values = {"name": "", "email": "", "shoot_type": ShootType.automotive.value, "brief": ""}
    values.update(extra.pop("values", {}))
    if db is not None:
        closing = gallery.hero_photo(db)
        extra.setdefault("closing", gallery.to_photo_out(closing) if closing else None)
        extra.update(gallery.menu_extras(db))
    return base_context(
        request,
        "contact",
        shoot_types=list(ShootType),
        values=values,
        errors=extra.pop("errors", {}),
        form_error=extra.pop("form_error", None),
        sent=extra.pop("sent", False),
        sent_email=extra.pop("sent_email", ""),
        confirmed=extra.pop("confirmed", False),
        **extra,
    )


@router.get("/contact", response_class=HTMLResponse, name="contact")
def contact(
    request: Request,
    sent: bool = False,
    email: str = "",
    confirmed: bool = False,
    db: Session = Depends(get_db),
):
    return templates.TemplateResponse(
        request,
        "contact.html",
        _contact_context(request, db=db, sent=sent, sent_email=email, confirmed=confirmed),
    )


@router.post("/contact", response_class=HTMLResponse, name="contact_submit")
def contact_submit(
    request: Request,
    name: str = Form(""),
    email: str = Form(""),
    shoot_type: str = Form(ShootType.automotive.value),
    brief: str = Form(""),
    website: str = Form(""),
    db: Session = Depends(get_db),
):
    """No-JavaScript path for the contact form. Re-renders with errors inline."""
    submitted = {"name": name, "email": email, "shoot_type": shoot_type, "brief": brief}

    try:
        payload = InquiryCreate(
            name=name, email=email, shoot_type=shoot_type, brief=brief, website=website
        )
    except ValidationError as exc:
        errors: dict[str, str] = {}
        for err in exc.errors():
            field = str(err["loc"][-1])
            errors.setdefault(field, _friendly(field, err))
        return templates.TemplateResponse(
            request,
            "contact.html",
            _contact_context(
                request,
                db=db,
                values=submitted,
                errors=errors,
                form_error="Please check the highlighted fields.",
            ),
            status_code=422,
        )

    try:
        confirmed = receive_brief(db, payload, request.client.host if request.client else None)
    except InquiryRateLimited:
        return templates.TemplateResponse(
            request,
            "contact.html",
            _contact_context(
                request,
                db=db,
                values=submitted,
                form_error="You've sent a few already — try again in a minute.",
            ),
            status_code=429,
        )

    # POST/redirect/GET so a refresh cannot resubmit the brief.
    query = {"sent": 1, "email": payload.email, "confirmed": int(confirmed)}
    return RedirectResponse(
        f"{request.url_for('contact')}?{urlencode(query)}",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _friendly(field: str, err: dict) -> str:
    kind = err.get("type", "")
    if field == "email":
        return "That email address doesn't look right."
    if field == "name":
        return "Please enter your name." if "short" in kind or "missing" in kind else "That name looks too short."
    if field == "brief":
        return "A few more words would help — at least a sentence."
    return err.get("msg", "Please check this field.")


@router.get("/robots.txt", include_in_schema=False)
def robots():
    body = f"User-agent: *\nAllow: /\nDisallow: /admin\nSitemap: {settings.base_url.rstrip('/')}/sitemap.xml\n"
    return HTMLResponse(body, media_type="text/plain")


@router.get("/sitemap.xml", include_in_schema=False)
def sitemap(request: Request, db: Session = Depends(get_db)):
    base = settings.base_url.rstrip("/")
    urls = [f"{base}/", f"{base}/archive", f"{base}/series", f"{base}/about", f"{base}/contact"]
    albums = gallery.list_series(db)
    held = {s.category for s in albums if s.photo_count}
    urls += [f"{base}/albums/{c.value}" for c in Category if c in held]
    urls += [f"{base}/series/{s.slug}" for s in albums]
    urls += [
        f"{base}/photo/{slug}"
        for slug in db.scalars(
            select(Photo.slug).where(Photo.is_published.is_(True)).order_by(Photo.id)
        ).all()
    ]
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(f"<url><loc>{u}</loc></url>" for u in urls)
        + "</urlset>"
    )
    return HTMLResponse(body, media_type="application/xml")
