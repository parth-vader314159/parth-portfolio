"""Commission enquiries — the Contact form's write path.

Shared by the HTML POST and the JSON API so validation, spam handling and
throttling behave identically no matter how the brief arrives.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Inquiry
from app.schemas import InquiryCreate

logger = logging.getLogger(__name__)

# One IP may send this many briefs per window before being asked to wait.
RATE_LIMIT_MAX = 5
RATE_LIMIT_WINDOW = timedelta(hours=1)


class InquiryRateLimited(Exception):
    """Raised when an address has sent too many briefs too quickly."""


def _too_many(db: Session, source_ip: str | None) -> bool:
    if not source_ip:
        return False
    since = datetime.now(timezone.utc) - RATE_LIMIT_WINDOW
    recent = db.scalar(
        select(func.count())
        .select_from(Inquiry)
        .where(Inquiry.source_ip == source_ip, Inquiry.created_at >= since)
    ) or 0
    return recent >= RATE_LIMIT_MAX


def create_inquiry(
    db: Session, payload: InquiryCreate, source_ip: str | None = None
) -> Inquiry:
    """Persist a brief. Honeypot hits are accepted and silently dropped."""
    if payload.website:
        # A bot filled the hidden field. Return an unsaved row so the caller
        # renders success and the sender learns nothing.
        logger.info("Dropped honeypot inquiry from %s", source_ip)
        return Inquiry(
            name=payload.name,
            email=str(payload.email),
            shoot_type=payload.shoot_type,
            brief=payload.brief,
        )

    if _too_many(db, source_ip):
        raise InquiryRateLimited

    inquiry = Inquiry(
        name=payload.name,
        email=str(payload.email),
        shoot_type=payload.shoot_type,
        brief=payload.brief,
        source_ip=source_ip,
    )
    db.add(inquiry)
    db.commit()
    db.refresh(inquiry)
    logger.info("Inquiry %s stored from %s", inquiry.id, payload.email)
    return inquiry
