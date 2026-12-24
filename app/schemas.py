"""Pydantic request/response models.

These are the single source of truth for validation; the HTML form posts and
the JSON API share them so the rules cannot drift apart.
"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import Category, InquiryStatus, ShootType

# --------------------------------------------------------------------------
# Photos
# --------------------------------------------------------------------------


class PhotoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    title: str
    category: Category
    caption: str | None = None
    location: str | None = None
    exposure: str | None = None
    width: int
    height: int
    placeholder_color: str
    series_id: int | None = None
    captured_at: datetime | None = None

    # Populated by the router so the client never builds media paths itself.
    src: str = ""
    srcset: str = ""
    full: str = ""
    # "Category · Location" strap, filled by the API for client-side rendering.
    meta: str = ""
    cover_for: str | None = None
    # Shown in the viewer's footer. Derived, not stored.
    subject: str = ""
    year: int | None = None
    series_title: str | None = None


class PhotoPage(BaseModel):
    """A slice of the archive, shaped for the "Showing N of M" footer."""

    items: list[PhotoOut]
    total: int
    offset: int
    limit: int
    has_more: bool


class PhotoCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Category
    series_id: int | None = None
    caption: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=160)
    is_published: bool = True
    is_featured: bool = False


class PhotoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: Category | None = None
    series_id: int | None = None
    caption: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=160)
    is_published: bool | None = None
    is_featured: bool | None = None
    position: int | None = None


# --------------------------------------------------------------------------
# Series
# --------------------------------------------------------------------------


class SeriesOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    title: str
    category: Category
    year: int
    summary: str | None = None
    category_note: str | None = None
    photo_count: int = 0
    # The cover, when the album has a published photograph.
    thumbs: list[PhotoOut] = Field(default_factory=list)


class SeriesDetail(SeriesOut):
    photos: list[PhotoOut] = Field(default_factory=list)


class SeriesCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    category: Category
    year: int = Field(ge=1900, le=2200)
    summary: str | None = Field(default=None, max_length=2000)
    category_note: str | None = Field(default=None, max_length=80)
    is_published: bool = True


class SeriesUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: Category | None = None
    year: int | None = Field(default=None, ge=1900, le=2200)
    summary: str | None = Field(default=None, max_length=2000)
    category_note: str | None = Field(default=None, max_length=80)
    is_published: bool | None = None
    position: int | None = None


# --------------------------------------------------------------------------
# Inquiries — the Contact form in artboard 2f
# --------------------------------------------------------------------------


class InquiryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    shoot_type: ShootType = ShootType.automotive
    brief: str = Field(min_length=10, max_length=5000)
    # Honeypot: a real browser leaves this empty because it is visually hidden.
    website: str = Field(default="", max_length=200)

    @field_validator("name", "brief")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        if not v:
            raise ValueError("Please enter your name.")
        return v


class InquiryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    shoot_type: ShootType
    brief: str
    status: InquiryStatus
    created_at: datetime


class InquiryStatusUpdate(BaseModel):
    status: InquiryStatus


# --------------------------------------------------------------------------
# Stats — the four figures on About (artboard 2e)
# --------------------------------------------------------------------------


class SiteStats(BaseModel):
    frames_online: int
    years_shooting: int
    commissions: int
    ongoing_series: int


# --------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class AdminUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    last_login_at: datetime | None = None
