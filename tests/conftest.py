"""Test fixtures: an isolated SQLite file, media dir and seeded content."""
from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import pytest
from PIL import Image

# Point the app at throwaway storage before anything imports settings.
_TMP = Path(tempfile.mkdtemp(prefix="ps-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["MEDIA_DIR"] = str(_TMP / "media")
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ENVIRONMENT"] = "test"
# Force the local disk, whatever the developer's .env says. Without this the
# suite uploads its fixtures to whatever real bucket happens to be configured
# — slow, billable, and it leaves test images in an account someone is using
# for actual work.
os.environ["CLOUDINARY_CLOUD_NAME"] = ""
os.environ["CLOUDINARY_API_KEY"] = ""
os.environ["CLOUDINARY_API_SECRET"] = ""
os.environ["S3_BUCKET"] = ""
# Nor may a test run email anybody.
os.environ["MAIL_USERNAME"] = ""
os.environ["MAIL_PASSWORD"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import AdminUser, Category, Photo, Series  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services import gallery, images  # noqa: E402

ADMIN_EMAIL = "admin@example.test"
ADMIN_PASSWORD = "correct-horse-battery"


def make_image_bytes(width: int = 900, height: int = 600, color=(40, 50, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "JPEG", quality=80)
    return buf.getvalue()


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables(_schema):
    """Every test starts from an empty database."""
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(db) -> AdminUser:
    user = AdminUser(email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PASSWORD))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def auth_client(client, admin):
    """A client with a valid admin session cookie."""
    response = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "next": "/admin"},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text
    return client


def add_photo(db, title: str, category: Category, series_id=None, **kwargs) -> Photo:
    stored = images.store_image(make_image_bytes(), "t.jpg")
    photo = Photo(
        slug=gallery.unique_slug(db, Photo, title),
        title=title,
        category=category,
        series_id=series_id,
        filename=stored.filename,
        width=stored.width,
        height=stored.height,
        placeholder_color=stored.placeholder_color,
        is_published=kwargs.pop("is_published", True),
        is_featured=kwargs.pop("is_featured", False),
        position=kwargs.pop("position", 0),
        **kwargs,
    )
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return photo


def add_series(db, title: str, category: Category, year: int = 2025, **kwargs) -> Series:
    series = Series(
        slug=gallery.unique_slug(db, Series, title),
        title=title,
        category=category,
        year=year,
        is_published=kwargs.pop("is_published", True),
        position=kwargs.pop("position", 0),
        **kwargs,
    )
    db.add(series)
    db.commit()
    db.refresh(series)
    return series


@pytest.fixture
def content(db):
    """A small but representative set of published content."""
    auto = add_series(db, "Speed Demons", Category.automobile, 2026, position=1)
    wild = add_series(db, "Before the Rains", Category.nature, 2025, position=2)

    photos = [
        add_photo(db, "Apex", Category.automobile, auto.id, position=1, is_featured=True),
        add_photo(db, "Pit Wall", Category.automobile, auto.id, position=2),
        add_photo(db, "Wingbeat", Category.nature, wild.id, position=3),
        add_photo(db, "Draft Frame", Category.architecture, None, position=4, is_published=False),
    ]
    return {"auto": auto, "wild": wild, "photos": photos}
