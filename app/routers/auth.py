"""Admin sign-in and sign-out.

The session is a signed JWT in an httpOnly, SameSite=Lax cookie — no token
is ever handed to page JavaScript.
"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import base_context, get_current_admin, templates
from app.models import AdminUser, LoginAttempt
from app.security import (
    COOKIE_NAME,
    create_access_token,
    hash_password,
    needs_rehash,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])

# A real hash of a random string. Verifying against it when the account does
# not exist costs the same as a genuine check, so response time never reveals
# which addresses are registered.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(32))

# Failed sign-ins per address before the form starts refusing, and the window
# they are counted over.
_MAX_ATTEMPTS = 8
_WINDOW = timedelta(minutes=15)


def _safe_next(raw: str | None) -> str:
    """Only ever redirect to a path inside /admin — never to another host."""
    if not raw or not raw.startswith("/admin") or raw.startswith("//"):
        return "/admin"
    return raw


def _throttled(db: Session, ip: str | None) -> bool:
    if not ip:
        return False
    since = datetime.now(timezone.utc) - _WINDOW
    recent = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.source_ip == ip, LoginAttempt.created_at >= since)
    ) or 0
    return recent >= _MAX_ATTEMPTS


def _record_failure(db: Session, ip: str | None) -> None:
    if not ip:
        return
    # Drop this address's rows that have aged out before adding the new one, so
    # the table cannot grow without bound from one noisy source.
    cutoff = datetime.now(timezone.utc) - _WINDOW
    db.query(LoginAttempt).filter(
        LoginAttempt.source_ip == ip, LoginAttempt.created_at < cutoff
    ).delete(synchronize_session=False)
    db.add(LoginAttempt(source_ip=ip))
    db.commit()


def _clear_failures(db: Session, ip: str | None) -> None:
    if not ip:
        return
    db.query(LoginAttempt).filter(LoginAttempt.source_ip == ip).delete(
        synchronize_session=False
    )
    db.commit()


@router.get("/admin/login", response_class=HTMLResponse, name="admin_login")
def login_form(request: Request, next: str = "/admin", db: Session = Depends(get_db)):
    if get_current_admin(request, db) is not None:
        return RedirectResponse(_safe_next(next), status_code=302)
    return templates.TemplateResponse(
        request,
        "admin/login.html",
        base_context(request, "admin", next=_safe_next(next), error=None, email=""),
    )


@router.post("/admin/login", response_class=HTMLResponse, name="admin_login_submit")
def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    next: str = Form("/admin"),
    db: Session = Depends(get_db),
):
    ip = request.client.host if request.client else None
    target = _safe_next(next)

    def fail(message: str, status_code: int = 401):
        return templates.TemplateResponse(
            request,
            "admin/login.html",
            base_context(request, "admin", next=target, error=message, email=email),
            status_code=status_code,
        )

    if _throttled(db, ip):
        return fail("Too many attempts. Wait fifteen minutes and try again.", 429)

    user = db.scalar(select(AdminUser).where(func.lower(AdminUser.email) == email.strip().lower()))

    # Verify regardless of whether the account exists, so timing does not
    # reveal which addresses are registered.
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)

    if not user or not ok or not user.is_active:
        _record_failure(db, ip)
        logger.warning("Failed admin sign-in for %r from %s", email, ip)
        return fail("That email and password don't match.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    _clear_failures(db, ip)

    response = RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        COOKIE_NAME,
        create_access_token(user.id),
        max_age=settings.access_token_ttl_minutes * 60,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/admin/logout", name="admin_logout")
def logout() -> Response:
    response = RedirectResponse("/admin/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response
