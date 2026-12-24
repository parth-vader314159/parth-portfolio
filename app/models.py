"""ORM models.

The schema mirrors what the design actually shows: a set of series (the
"Bodies of work" contents table), photographs that belong to a category and
optionally to a series, and commission enquiries submitted from Contact.
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Category(str, enum.Enum):
    """The five main albums. Every other album sits inside one of them.

    The order here is the order they are shown in. Stored as text rather than
    a database enum, so one can be added without an ALTER TYPE on a live
    Postgres.
    """

    automobile = "automobile"
    architecture = "architecture"
    nature = "nature"
    portrait = "portrait"
    concert = "concert"

    @property
    def label(self) -> str:
        return self.value.capitalize()

    @property
    def short_label(self) -> str:
        """Abbreviated form used by the mobile filter bar in artboard 2g."""
        return {"automobile": "Auto", "architecture": "Arch"}.get(self.value, self.label)

    @classmethod
    def find(cls, value: str) -> Category | None:
        """The main album by name, including the names it used to go by."""
        try:
            return cls(FORMER_CATEGORIES.get(value, value))
        except ValueError:
            return None


# Where the genres that were folded away went. Keeps old links working, and
# lets this code read rows the data migration has not reached yet.
FORMER_CATEGORIES = {"wildlife": "nature", "abstract": "nature", "street": "architecture"}


class CategoryColumn(TypeDecorator):
    """A Category kept as text, reading former names as their successors."""

    impl = String(20)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else Category(value).value

    def process_result_value(self, value, dialect):
        return None if value is None else Category(FORMER_CATEGORIES.get(value, value))


class ShootType(str, enum.Enum):
    """Options offered by the "Type of shoot" segmented control on Contact."""

    automotive = "automotive"
    wildlife = "wildlife"
    portrait = "portrait"
    other = "other"

    @property
    def label(self) -> str:
        return self.value.capitalize()


class InquiryStatus(str, enum.Enum):
    new = "new"
    read = "read"
    replied = "replied"
    archived = "archived"


class Series(Base):
    __tablename__ = "series"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[Category] = mapped_column(CategoryColumn, index=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    # The one-line note under the series heading in artboard 2d.
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    # Free-text label overriding the category chip, e.g. "Portrait · commissioned".
    category_note: Mapped[str | None] = mapped_column(String(80), default=None)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    photos: Mapped[list[Photo]] = relationship(
        back_populates="series",
        order_by="Photo.position",
        cascade="save-update, merge",
    )

    @property
    def photo_count(self) -> int:
        return sum(1 for p in self.photos if p.is_published)

    @property
    def cover(self) -> Photo | None:
        """The photograph chosen in the admin, or the first one."""
        published = [p for p in self.photos if p.is_published]
        chosen = [p for p in published if p.cover_for]
        return next(iter(chosen or published), None)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Series {self.slug!r}>"


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (
        Index("ix_photos_category_published", "category", "is_published"),
        Index("ix_photos_feed", "is_published", "captured_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(140), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[Category] = mapped_column(CategoryColumn, index=True)
    series_id: Mapped[int | None] = mapped_column(
        ForeignKey("series.id", ondelete="SET NULL"), default=None, index=True
    )
    caption: Mapped[str | None] = mapped_column(Text, default=None)
    location: Mapped[str | None] = mapped_column(String(160), default=None)
    # Shutter/aperture strap, shown by the viewer and the series plate note.
    exposure: Mapped[str | None] = mapped_column(String(40), default=None)

    # Stored media. `filename` keys both the original and its derivatives.
    filename: Mapped[str] = mapped_column(String(255))
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    # Average colour, used as the plate background before the image decodes.
    placeholder_color: Mapped[str] = mapped_column(String(9), default="#111111")

    is_published: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    # "album": the cover of its own album. "main": of its main album as well.
    cover_for: Mapped[str | None] = mapped_column(String(10), default=None)
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )

    series: Mapped[Series | None] = relationship(back_populates="photos")

    @property
    def aspect_ratio(self) -> float:
        return (self.width / self.height) if self.width and self.height else 1.5

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Photo {self.slug!r}>"


class Inquiry(Base):
    __tablename__ = "inquiries"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), index=True)
    shoot_type: Mapped[ShootType] = mapped_column(
        Enum(ShootType, native_enum=False, length=20), index=True
    )
    brief: Mapped[str] = mapped_column(Text)
    status: Mapped[InquiryStatus] = mapped_column(
        Enum(InquiryStatus, native_enum=False, length=20),
        default=InquiryStatus.new,
        index=True,
    )
    source_ip: Mapped[str | None] = mapped_column(String(64), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Inquiry {self.email!r} {self.status.value}>"


class AdminUser(Base):
    __tablename__ = "admin_users"
    __table_args__ = (UniqueConstraint("email", name="uq_admin_users_email"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<AdminUser {self.email!r}>"


class LoginAttempt(Base):
    """One failed admin sign-in, kept so the throttle survives a cold start.

    The limiter used to live in a module-level dict. On a serverless host that
    dict is per-instance and is wiped whenever the function is recycled, so the
    count an attacker had run up could reset under them at any moment — the
    protection was real only on a long-lived process. Writing each failure to
    the database makes the window shared across every instance and every
    restart. Rows are pruned as they age out of the window.
    """

    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_ip: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, index=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<LoginAttempt {self.source_ip} {self.created_at:%H:%M:%S}>"
