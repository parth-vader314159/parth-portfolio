"""Server-rendered pages. One route per artboard in the design canvas."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import base_context, templates
from app.models import Category, Photo, Series, ShootType
from app.schemas import InquiryCreate
from app.services import gallery
from app.services.inquiries import InquiryRateLimited, create_inquiry

router = APIRouter()

ARCHIVE_PAGE_SIZE = gallery.DEFAULT_PAGE_SIZE


def _year_from(db: Session) -> int:
    earliest = db.scalar(select(func.min(Series.year)))
    return earliest or datetime.now(timezone.utc).year


@router.get("/", response_class=HTMLResponse, name="home")
def home(request: Request, db: Session = Depends(get_db)):
    series_list = gallery.list_series(db)
    hero = gallery.hero_photo(db)
    featured = gallery.featured_photos(db, limit=3)

    return templates.TemplateResponse(
        request,
        "index.html",
        base_context(
            request,
            "index",
            hero=gallery.to_photo_out(hero) if hero else None,
            featured=[gallery.to_photo_out(p) for p in featured],
            recent=[gallery.to_photo_out(p) for p in gallery.recent_photos(db, 5)],
            series_list=[gallery.to_series_out(s) for s in series_list],
            series_count=len(series_list),
            stats=gallery.site_stats(db),
            category_counts=gallery.category_counts(db),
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
        try:
            active = Category(category)
        except ValueError:
            # Unknown filter — show everything rather than a dead end.
            return RedirectResponse(request.url_for("archive"), status_code=302)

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
        ),
    )


@router.get("/series", response_class=HTMLResponse, name="series_index")
def series_index(request: Request, db: Session = Depends(get_db)):
    series_list = gallery.list_series(db)

    rows = []
    for s in series_list:
        out = gallery.to_series_out(s)
        published = [p for p in s.photos if p.is_published]
        out.thumbs = [gallery.to_photo_out(p) for p in published[:3]]
        rows.append(out)

    # The canvas shows the third series expanded beneath the contents table.
    opened = series_list[2] if len(series_list) >= 3 else (series_list[0] if series_list else None)
    opened_index = (series_list.index(opened) + 1) if opened else 0
    opened_photos = [p for p in opened.photos if p.is_published] if opened else []

    return templates.TemplateResponse(
        request,
        "series_index.html",
        base_context(
            request,
            "series",
            series_list=rows,
            opened=gallery.to_series_out(opened) if opened else None,
            opened_index=opened_index,
            opened_cover=gallery.to_photo_out(opened_photos[0]) if opened_photos else None,
            opened_plates=[gallery.to_photo_out(p) for p in opened_photos[1:4]],
        ),
    )


@router.get("/series/{slug}", response_class=HTMLResponse, name="series_detail")
def series_detail(slug: str, request: Request, db: Session = Depends(get_db)):
    series = gallery.get_series_by_slug(db, slug)
    if series is None or not series.is_published:
        raise HTTPException(status_code=404, detail="Series not found")

    photos = [p for p in series.photos if p.is_published]
    return templates.TemplateResponse(
        request,
        "series_detail.html",
        base_context(
            request,
            "series",
            series=gallery.to_series_out(series),
            cover=gallery.to_photo_out(photos[0]) if photos else None,
            plates=[gallery.to_photo_out(p) for p in photos[1:]],
        ),
    )


@router.get("/photo/{slug}", response_class=HTMLResponse, name="photo_detail")
def photo_detail(slug: str, request: Request, db: Session = Depends(get_db)):
    photo = gallery.get_photo_by_slug(db, slug)
    if photo is None or not photo.is_published:
        raise HTTPException(status_code=404, detail="Photograph not found")

    related = db.scalars(
        select(Photo)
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
            shoot_kinds=shoot_kinds or ["Automotive", "Wildlife", "Street", "Portrait"],
        ),
    )


def _contact_context(request: Request, **extra) -> dict:
    values = {"name": "", "email": "", "shoot_type": ShootType.automotive.value, "brief": ""}
    values.update(extra.pop("values", {}))
    return base_context(
        request,
        "contact",
        shoot_types=list(ShootType),
        values=values,
        errors=extra.pop("errors", {}),
        form_error=extra.pop("form_error", None),
        sent=extra.pop("sent", False),
        sent_email=extra.pop("sent_email", ""),
        **extra,
    )


@router.get("/contact", response_class=HTMLResponse, name="contact")
def contact(request: Request, sent: bool = False, email: str = ""):
    return templates.TemplateResponse(
        request,
        "contact.html", _contact_context(request, sent=sent, sent_email=email)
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
                values=submitted,
                errors=errors,
                form_error="Please check the highlighted fields.",
            ),
            status_code=422,
        )

    try:
        create_inquiry(db, payload, request.client.host if request.client else None)
    except InquiryRateLimited:
        return templates.TemplateResponse(
            request,
            "contact.html",
            _contact_context(
                request,
                values=submitted,
                form_error="You've sent a few already — try again in a minute.",
            ),
            status_code=429,
        )

    # POST/redirect/GET so a refresh cannot resubmit the brief.
    return RedirectResponse(
        f"{request.url_for('contact')}?sent=1&email={payload.email}",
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
    urls += [f"{base}/series/{s.slug}" for s in gallery.list_series(db)]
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
