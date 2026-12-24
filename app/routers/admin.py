"""Admin area — manage photographs, series and enquiries.

The design canvas has no admin artboard, so these screens are assembled from
the same design-system components the public site uses (.nav, .table, .input,
.seg, .btn) rather than inventing a second visual language.
"""
from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.db import get_db
from app.deps import base_context, require_admin_page, templates
from app.models import AdminUser, Category, Inquiry, InquiryStatus, Photo, Series
from app.services import gallery, images

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


def _redirect(path: str, **params) -> RedirectResponse:
    if params:
        query = urlencode({k: v for k, v in params.items() if v is not None})
        path = f"{path}?{query}"
    return RedirectResponse(path, status_code=status.HTTP_303_SEE_OTHER)


def _series_or_none(db: Session, raw: str) -> int | None:
    """The album picked in the form, or none if it has since been deleted."""
    if not raw.isascii() or not raw.isdigit() or len(raw) > 9:
        return None
    return db.scalar(select(Series.id).where(Series.id == int(raw)))


def _admin_context(request: Request, admin: AdminUser, section: str, **extra) -> dict:
    return base_context(
        request,
        "admin",
        admin=admin,
        section=section,
        notice=request.query_params.get("notice"),
        error=request.query_params.get("error"),
        **extra,
    )


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------


@router.get("", response_class=HTMLResponse, name="admin_home")
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    total_photos = db.scalar(select(func.count()).select_from(Photo)) or 0
    published = db.scalar(
        select(func.count()).select_from(Photo).where(Photo.is_published.is_(True))
    ) or 0
    new_inquiries = db.scalar(
        select(func.count()).select_from(Inquiry).where(Inquiry.status == InquiryStatus.new)
    ) or 0
    latest = db.scalars(
        select(Inquiry).order_by(Inquiry.created_at.desc()).limit(5)
    ).all()

    return templates.TemplateResponse(
        request,
        "admin/dashboard.html",
        _admin_context(
            request,
            admin,
            "dashboard",
            total_photos=total_photos,
            published=published,
            drafts=total_photos - published,
            series_count=db.scalar(select(func.count()).select_from(Series)) or 0,
            new_inquiries=new_inquiries,
            latest=latest,
            stats=gallery.site_stats(db),
        ),
    )


# --------------------------------------------------------------------------
# Photographs
# --------------------------------------------------------------------------


@router.get("/photos", response_class=HTMLResponse, name="admin_photos")
def photo_list(
    request: Request,
    category: str | None = None,
    q: str | None = None,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    active = None
    if category:
        try:
            active = Category(category)
        except ValueError:
            active = None

    stmt = select(Photo)
    if active is not None:
        stmt = stmt.where(Photo.category == active)
    if q:
        term = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            func.lower(Photo.title).like(term)
            | func.lower(func.coalesce(Photo.caption, "")).like(term)
            | func.lower(func.coalesce(Photo.location, "")).like(term)
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Photo.position.asc(), Photo.id.desc()).limit(200)).all()

    return templates.TemplateResponse(
        request,
        "admin/photos.html",
        _admin_context(
            request,
            admin,
            "photos",
            photos=rows,
            total=total,
            categories=list(Category),
            active_category=active,
            search=q or "",
            series_list=gallery.list_series(db, include_unpublished=True),
        ),
    )


@router.post("/photos", name="admin_photo_create")
async def photo_create(
    request: Request,
    title: str = Form(...),
    category: str = Form(...),
    series_id: str = Form(""),
    caption: str = Form(""),
    location: str = Form(""),
    exposure: str = Form(""),
    is_published: str = Form(""),
    is_featured: str = Form(""),
    upload: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    title = title.strip()
    if not title:
        return _redirect("/admin/photos", error="A title is required.")

    try:
        cat = Category(category)
    except ValueError:
        return _redirect("/admin/photos", error="Pick a main album.")

    # Everything that can be refused is settled before any file is stored.
    series = _series_or_none(db, series_id)
    slug = gallery.unique_slug(db, Photo, title)
    next_position = (db.scalar(select(func.max(Photo.position))) or 0) + 1

    # One byte past the limit is enough to know it is over it.
    data = await upload.read(settings.max_upload_bytes + 1)
    try:
        stored = images.store_image(data, upload.filename or "upload.jpg")
    except images.ImageError as exc:
        return _redirect("/admin/photos", error=str(exc))

    photo = Photo(
        slug=slug,
        title=title,
        category=cat,
        series_id=series,
        caption=caption.strip() or None,
        location=location.strip() or None,
        exposure=exposure.strip() or None,
        filename=stored.filename,
        width=stored.width,
        height=stored.height,
        placeholder_color=stored.placeholder_color,
        is_published=bool(is_published),
        is_featured=bool(is_featured),
        position=next_position,
    )
    db.add(photo)
    try:
        db.commit()
    except Exception:
        # The bytes are already on Cloudinary but the row did not land. Take the
        # bytes back out so a failed upload cannot leave files paying for storage
        # that nothing on the site will ever reference again.
        db.rollback()
        logger.exception("Photo row failed to save; removing upload %s", stored.filename)
        images.discard_image(stored.filename)
        return _redirect("/admin/photos", error="Could not save that photograph. Try again.")
    logger.info("Admin %s added photo %s", admin.email, photo.slug)
    return _redirect("/admin/photos", notice=f"Added “{photo.title}”.")


@router.post("/photos/{photo_id}", name="admin_photo_update")
def photo_update(
    photo_id: int,
    title: str = Form(...),
    category: str = Form(...),
    series_id: str = Form(""),
    caption: str = Form(""),
    location: str = Form(""),
    exposure: str = Form(""),
    is_published: str = Form(""),
    is_featured: str = Form(""),
    position: str = Form(""),
    cover_for: str = Form(""),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photograph not found")

    title = title.strip()
    if not title:
        return _redirect("/admin/photos", error="A title is required.")

    try:
        photo.category = Category(category)
    except ValueError:
        return _redirect("/admin/photos", error="Pick a main album.")

    if title != photo.title:
        photo.title = title
        photo.slug = gallery.unique_slug(db, Photo, title)
    photo.series_id = _series_or_none(db, series_id)
    photo.caption = caption.strip() or None
    photo.location = location.strip() or None
    photo.exposure = exposure.strip() or None
    photo.is_published = bool(is_published)
    photo.is_featured = bool(is_featured)
    if position.strip().lstrip("-").isdigit():
        photo.position = int(position)
    gallery.set_cover(db, photo, cover_for)

    db.commit()
    logger.info("Admin %s updated photo %s", admin.email, photo.slug)
    return _redirect("/admin/photos", notice=f"Saved “{photo.title}”.")


@router.post("/photos/{photo_id}/delete", name="admin_photo_delete")
def photo_delete(
    photo_id: int,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="Photograph not found")

    title, filename = photo.title, photo.filename
    db.delete(photo)
    db.commit()
    # Only unlink after the row is gone, so a failed commit cannot orphan files.
    # The photograph is already gone from the site at this point; if the store
    # cannot be reached, the files are left behind rather than failing the
    # request, and logged so they can be swept later.
    images.discard_image(filename)
    logger.info("Admin %s deleted photo %r", admin.email, title)
    return _redirect("/admin/photos", notice=f"Deleted “{title}”.")


# --------------------------------------------------------------------------
# Series
# --------------------------------------------------------------------------


@router.get("/series", response_class=HTMLResponse, name="admin_series")
def series_list(
    request: Request,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    rows = db.scalars(
        select(Series)
        .options(selectinload(Series.photos))
        .order_by(Series.position.asc(), Series.year.desc())
    ).all()
    return templates.TemplateResponse(
        request,
        "admin/series.html",
        _admin_context(
            request, admin, "series", series_list=rows, categories=list(Category)
        ),
    )


@router.post("/series", name="admin_series_create")
def series_create(
    title: str = Form(...),
    category: str = Form(...),
    year: int = Form(...),
    summary: str = Form(""),
    category_note: str = Form(""),
    is_published: str = Form(""),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    title = title.strip()
    if not title:
        return _redirect("/admin/series", error="A title is required.")
    try:
        cat = Category(category)
    except ValueError:
        return _redirect("/admin/series", error="Pick a main album.")
    if not 1900 <= year <= 2200:
        return _redirect("/admin/series", error="That year looks wrong.")

    next_position = (db.scalar(select(func.max(Series.position))) or 0) + 1
    series = Series(
        slug=gallery.unique_slug(db, Series, title),
        title=title,
        category=cat,
        year=year,
        summary=summary.strip() or None,
        category_note=category_note.strip() or None,
        is_published=bool(is_published),
        position=next_position,
    )
    db.add(series)
    db.commit()
    logger.info("Admin %s created series %s", admin.email, series.slug)
    return _redirect("/admin/series", notice=f"Created “{series.title}”.")


@router.post("/series/{series_id}", name="admin_series_update")
def series_update(
    series_id: int,
    title: str = Form(...),
    category: str = Form(...),
    year: int = Form(...),
    summary: str = Form(""),
    category_note: str = Form(""),
    is_published: str = Form(""),
    position: str = Form(""),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    series = db.get(Series, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")

    title = title.strip()
    if not title:
        return _redirect("/admin/series", error="A title is required.")
    try:
        series.category = Category(category)
    except ValueError:
        return _redirect("/admin/series", error="Pick a main album.")

    if not 1900 <= year <= 2200:
        db.rollback()
        return _redirect("/admin/series", error="That year looks wrong.")

    if title != series.title:
        series.title = title
        series.slug = gallery.unique_slug(db, Series, title)
    series.year = year
    series.summary = summary.strip() or None
    series.category_note = category_note.strip() or None
    series.is_published = bool(is_published)
    if position.strip().lstrip("-").isdigit():
        series.position = int(position)

    db.commit()
    logger.info("Admin %s updated series %s", admin.email, series.slug)
    return _redirect("/admin/series", notice=f"Saved “{series.title}”.")


@router.post("/series/{series_id}/delete", name="admin_series_delete")
def series_delete(
    series_id: int,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    series = db.get(Series, series_id)
    if series is None:
        raise HTTPException(status_code=404, detail="Series not found")

    title = series.title
    # Photographs outlive their series; the FK is ON DELETE SET NULL.
    for photo in series.photos:
        photo.series_id = None
    db.delete(series)
    db.commit()
    logger.info("Admin %s deleted series %r", admin.email, title)
    return _redirect("/admin/series", notice=f"Deleted “{title}”. Its frames were kept.")


# --------------------------------------------------------------------------
# Enquiries
# --------------------------------------------------------------------------


@router.get("/inquiries", response_class=HTMLResponse, name="admin_inquiries")
def inquiry_list(
    request: Request,
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    active = None
    if status_filter:
        try:
            active = InquiryStatus(status_filter)
        except ValueError:
            active = None

    stmt = select(Inquiry).order_by(Inquiry.created_at.desc())
    if active is not None:
        stmt = stmt.where(Inquiry.status == active)

    counts = {
        s.value: db.scalar(
            select(func.count()).select_from(Inquiry).where(Inquiry.status == s)
        ) or 0
        for s in InquiryStatus
    }
    counts["all"] = sum(counts.values())

    return templates.TemplateResponse(
        request,
        "admin/inquiries.html",
        _admin_context(
            request,
            admin,
            "inquiries",
            inquiries=db.scalars(stmt).all(),
            statuses=list(InquiryStatus),
            active_status=active,
            counts=counts,
        ),
    )


@router.post("/inquiries/{inquiry_id}/status", name="admin_inquiry_status")
def inquiry_status(
    inquiry_id: int,
    new_status: str = Form(...),
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    inquiry = db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    try:
        inquiry.status = InquiryStatus(new_status)
    except ValueError:
        return _redirect("/admin/inquiries", error="Unknown status.")
    db.commit()
    return _redirect("/admin/inquiries", notice=f"Marked as {inquiry.status.value}.")


@router.post("/inquiries/{inquiry_id}/delete", name="admin_inquiry_delete")
def inquiry_delete(
    inquiry_id: int,
    db: Session = Depends(get_db),
    admin: AdminUser = Depends(require_admin_page),
):
    inquiry = db.get(Inquiry, inquiry_id)
    if inquiry is None:
        raise HTTPException(status_code=404, detail="Enquiry not found")
    db.delete(inquiry)
    db.commit()
    logger.info("Admin %s deleted enquiry %s", admin.email, inquiry_id)
    return _redirect("/admin/inquiries", notice="Enquiry deleted.")
