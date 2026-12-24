"""Shared FastAPI dependencies: templates, the current admin, rate limiting."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR, settings
from app.db import get_db
from app.models import AdminUser
from app.security import COOKIE_NAME, decode_access_token, session_matches
from app.services import images

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# path -> content hash, filled on first use and kept for the process.
_STAMPS: dict[str, str] = {}


def asset(path: str) -> str:
    """A static URL stamped with the file's own modification time.

    Without this a browser holds on to a cached stylesheet, script or image
    and the page keeps running yesterday's code — invisible in development,
    where the markup reloads but the assets do not, and a wrong-looking site
    in production for anyone who visited before a deploy. The stamp changes
    only when the file does, so the cache still does its job the rest of the
    time. The path is the mount's own, which keeps it usable from inside a
    Jinja macro, where there is no request to ask.

    The stamp is a hash of the bytes, not the mtime. A build checkout does not
    preserve modification times: on Vercel every file comes out stamped
    1540000000, the same sentinel for all of them, for ever. That is harmless
    while nothing is cached and fatal once something is — the URL would never
    change again, and a visitor holding an immutable copy would keep yesterday's
    stylesheet for the full year it was promised. Hashing the content means the
    URL changes exactly when the file does, on any host, with no clock involved.
    Read once per file per process and kept; except on your own machine, where
    an edited stylesheet should show on the next reload.
    """
    url = f"/static/{path}"
    stamp = _STAMPS.get(path)
    if stamp is None or not settings.is_production:
        try:
            raw = (BASE_DIR / "static" / path).read_bytes()
        except OSError:
            return url
        stamp = _STAMPS[path] = hashlib.blake2b(raw, digest_size=6).hexdigest()
    return f"{url}?v={stamp}"


templates.env.globals["asset"] = asset
# The smallest copy of a photograph, wherever photographs are kept.
templates.env.filters["thumb"] = lambda photo: images.src_for(photo.filename, photo.width, 320)


def absolute_url(path: str) -> str:
    """Make a media path absolute for an og:image, without doubling a host.

    Social scrapers (WhatsApp, Slack, iMessage, Twitter) will not fetch a
    relative og:image, so the path has to carry a host. When photographs sit
    on the local disk, `.full` is "/media/…" and needs the site's own host in
    front. On Cloudinary `.full` is already "https://res.cloudinary.com/…", so
    prepending the site host builds "https://site…https://res…" — a broken URL
    and a blank link preview, which is exactly what sharing a page showed.
    Prepend the host only when the path does not already carry one.
    """
    if not path or path.startswith(("http://", "https://", "//")):
        return path
    return f"{settings.base_url.rstrip('/')}{path}"


templates.env.filters["absolute_url"] = absolute_url

_NUMBER_WORDS = {
    0: "No", 1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five",
    6: "Six", 7: "Seven", 8: "Eight", 9: "Nine", 10: "Ten",
}


def _spell_count(value: int) -> str:
    """"Four bodies of work" reads better than "4" in the kicker (artboard 2a)."""
    return _NUMBER_WORDS.get(value, str(value))


templates.env.filters["spell_count"] = _spell_count


class SiteContext:
    """Values the templates read as `site`."""

    def __init__(self) -> None:
        self.name = settings.app_name
        self.base_url = settings.base_url.rstrip("/")
        self.contact_email = settings.display_email
        self.contact_phone = settings.contact_phone
        self.contact_instagram = settings.contact_instagram
        self.contact_studio = settings.contact_studio
        self.bookings_open = settings.bookings_open
        self.shot_on = settings.shot_on
        # Where the photographs live, so the page can open that connection early.
        self.media_source = settings.media_source


site_context = SiteContext()


def menu_links(request: Request, counts: dict[str, str] | None = None) -> list[dict]:
    """The five links in the full-screen overlay, numbered as the canvas has them."""
    counts = counts or {}
    return [
        {"label": "Index", "href": request.url_for("home"), "meta": ""},
        {"label": "Archive", "href": request.url_for("archive"), "meta": counts.get("archive", "")},
        {"label": "Series", "href": request.url_for("series_index"), "meta": counts.get("series", "")},
        {"label": "About me", "href": request.url_for("about"), "meta": ""},
        {"label": "Contact us", "href": request.url_for("contact"), "meta": ""},
    ]


def base_context(request: Request, page: str, **extra) -> dict:
    """Context every page needs. The overlay menu is part of the shell, so it
    is built here — routes with a session pass `menu_counts`/`menu_photo` to
    fill in the frame counts and the preview plate."""
    counts = extra.pop("menu_counts", None)
    ctx = {
        "request": request,
        "page": page,
        "site": site_context,
        "static_build": settings.static_build,
        "current_year": datetime.now(timezone.utc).year,
        "menu_links": menu_links(request, counts),
        "menu_photo": None,
    }
    ctx.update(extra)
    return ctx


# --------------------------------------------------------------------------
# Admin authentication
# --------------------------------------------------------------------------


def get_current_admin(
    request: Request, db: Session = Depends(get_db)
) -> AdminUser | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    session = decode_access_token(token)
    if session is None:
        return None
    user_id, stamp = session
    user = db.get(AdminUser, user_id)
    if user is None or not user.is_active:
        return None
    if not session_matches(stamp, user.password_hash):
        return None
    return user


def require_admin(admin: AdminUser | None = Depends(get_current_admin)) -> AdminUser:
    """API guard — returns 401 rather than redirecting."""
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign in to continue."
        )
    return admin


def require_admin_page(request: Request, db: Session = Depends(get_db)) -> AdminUser:
    """Page guard — bounces to the sign-in screen, preserving the target."""
    admin = get_current_admin(request, db)
    if admin is None:
        nxt = request.url.path
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            detail="redirect",
            headers={"Location": f"/admin/login?next={nxt}"},
        )
    return admin
