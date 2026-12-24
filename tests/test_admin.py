"""Admin authentication and CRUD."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.models import Category, Inquiry, InquiryStatus, Photo, Series
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, add_photo, add_series, make_image_bytes

ADMIN_PAGES = ["/admin", "/admin/photos", "/admin/series", "/admin/inquiries"]


# --- auth ------------------------------------------------------------------


@pytest.mark.parametrize("path", ADMIN_PAGES)
def test_admin_pages_require_sign_in(client, path):
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].startswith("/admin/login")


def test_sign_in_sets_httponly_cookie(client, admin):
    response = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "next": "/admin"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    cookie = response.headers["set-cookie"]
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()


def test_wrong_password_rejected(client, admin):
    response = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": "wrong", "next": "/admin"},
    )
    assert response.status_code == 401
    assert "don&#39;t match" in response.text


def test_unknown_email_gives_same_message(client, admin):
    response = client.post(
        "/admin/login", data={"email": "nobody@example.test", "password": "x", "next": "/admin"}
    )
    assert response.status_code == 401
    assert "don&#39;t match" in response.text


def test_open_redirect_is_refused(client, admin):
    response = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "next": "https://evil.example"},
        follow_redirects=False,
    )
    assert response.headers["location"] == "/admin"


def test_sign_out_clears_the_session(auth_client):
    auth_client.post("/admin/logout", follow_redirects=False)
    assert auth_client.get("/admin", follow_redirects=False).status_code == 303


def test_tampered_cookie_is_rejected(client, admin):
    client.cookies.set("ps_admin", "not-a-real-token")
    assert client.get("/admin", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("path", ADMIN_PAGES)
def test_admin_pages_render_when_signed_in(auth_client, path):
    assert auth_client.get(path).status_code == 200


# --- photo CRUD ------------------------------------------------------------


def test_upload_creates_photo_and_derivatives(auth_client, db):
    response = auth_client.post(
        "/admin/photos",
        data={
            "title": "Apex, Late Braking",
            "category": "automobile",
            "caption": "Turn four.",
            "location": "BIC",
            "is_published": "1",
        },
        files={"upload": ("frame.jpg", make_image_bytes(1200, 800), "image/jpeg")},
        follow_redirects=False,
    )
    assert response.status_code == 303

    photo = db.scalar(select(Photo).where(Photo.title == "Apex, Late Braking"))
    assert photo is not None
    assert photo.slug == "apex-late-braking"
    assert photo.width == 1200 and photo.height == 800
    assert photo.placeholder_color.startswith("#")

    from app.config import settings
    derived = settings.media_dir / "derived"
    assert (derived / f"{photo.filename}-320.webp").exists()
    assert (derived / f"{photo.filename}-1024.webp").exists()
    assert (derived / f"{photo.filename}-full.webp").exists()


def test_upload_rejects_non_image(auth_client, db):
    auth_client.post(
        "/admin/photos",
        data={"title": "Bad", "category": "architecture"},
        files={"upload": ("notes.txt", b"this is not an image", "text/plain")},
        follow_redirects=False,
    )
    assert db.scalar(select(Photo).where(Photo.title == "Bad")) is None


def test_upload_requires_sign_in(client, db):
    response = client.post(
        "/admin/photos",
        data={"title": "Sneaky", "category": "architecture"},
        files={"upload": ("f.jpg", make_image_bytes(), "image/jpeg")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert db.scalar(select(Photo).where(Photo.title == "Sneaky")) is None


def test_update_photo_fields(auth_client, db):
    photo = add_photo(db, "Old Title", Category.architecture)
    auth_client.post(
        f"/admin/photos/{photo.id}",
        data={
            "title": "New Title",
            "category": "concert",
            "caption": "Reworked.",
            "location": "Patiala",
            "position": "7",
        },
        follow_redirects=False,
    )
    db.refresh(photo)
    assert photo.title == "New Title"
    assert photo.slug == "new-title"
    assert photo.category == Category.concert
    assert photo.position == 7
    # An unchecked checkbox posts nothing, so the photo is unpublished.
    assert photo.is_published is False


def test_admin_writes_the_exposure_strap(auth_client, db):
    """The viewer's Exposure cell is only ever filled from the admin form."""
    photo = add_photo(db, "Exposure Round Trip", Category.automobile)
    fields = {"title": photo.title, "category": "automobile", "is_published": "on"}

    auth_client.post(
        f"/admin/photos/{photo.id}",
        data={**fields, "exposure": "1/1000 · f/2.8"},
        follow_redirects=False,
    )
    db.refresh(photo)
    assert photo.exposure == "1/1000 · f/2.8"

    # The form is rendered with the saved value, so an edit starts from it.
    assert 'value="1/1000 · f/2.8"' in auth_client.get("/admin/photos").text

    # Clearing the field stores NULL rather than an empty string, so the
    # viewer can tell "no exposure recorded" from "recorded as blank".
    auth_client.post(
        f"/admin/photos/{photo.id}",
        data={**fields, "exposure": "   "},
        follow_redirects=False,
    )
    db.refresh(photo)
    assert photo.exposure is None


def test_delete_photo_removes_files(auth_client, db):
    from app.config import settings

    photo = add_photo(db, "Doomed", Category.architecture)
    filename = photo.filename
    assert (settings.media_dir / "derived" / f"{filename}-320.webp").exists()

    auth_client.post(f"/admin/photos/{photo.id}/delete", follow_redirects=False)

    assert db.scalar(select(Photo).where(Photo.title == "Doomed")) is None
    assert not (settings.media_dir / "derived" / f"{filename}-320.webp").exists()


def test_delete_missing_photo_404s(auth_client):
    assert auth_client.post("/admin/photos/9999/delete", follow_redirects=False).status_code == 404


# --- series CRUD -----------------------------------------------------------


def test_create_series(auth_client, db):
    auth_client.post(
        "/admin/series",
        data={
            "title": "Adalat Bazaar, 6am",
            "category": "architecture",
            "year": "2024",
            "summary": "The hour the market belongs to the people who set it up.",
            "is_published": "1",
        },
        follow_redirects=False,
    )
    series = db.scalar(select(Series).where(Series.title == "Adalat Bazaar, 6am"))
    assert series is not None
    assert series.slug == "adalat-bazaar-6am"
    assert series.year == 2024


def test_deleting_series_keeps_its_photographs(auth_client, db):
    series = add_series(db, "Temporary", Category.nature)
    photo = add_photo(db, "Kept Frame", Category.nature, series.id)

    auth_client.post(f"/admin/series/{series.id}/delete", follow_redirects=False)

    db.expire_all()
    assert db.scalar(select(Series).where(Series.title == "Temporary")) is None
    survivor = db.scalar(select(Photo).where(Photo.title == "Kept Frame"))
    assert survivor is not None
    assert survivor.series_id is None


def test_duplicate_titles_get_distinct_slugs(auth_client, db):
    for _ in range(2):
        auth_client.post(
            "/admin/series",
            data={"title": "Same Name", "category": "architecture", "year": "2024", "is_published": "1"},
            follow_redirects=False,
        )
    slugs = sorted(db.scalars(select(Series.slug).where(Series.title == "Same Name")).all())
    assert slugs == ["same-name", "same-name-2"]


# --- inquiries -------------------------------------------------------------


def test_change_inquiry_status(auth_client, db):
    inquiry = Inquiry(name="R", email="r@e.co", shoot_type="portrait", brief="x" * 20)
    db.add(inquiry)
    db.commit()
    db.refresh(inquiry)

    auth_client.post(
        f"/admin/inquiries/{inquiry.id}/status",
        data={"new_status": "replied"},
        follow_redirects=False,
    )
    db.refresh(inquiry)
    assert inquiry.status == InquiryStatus.replied


def test_delete_inquiry(auth_client, db):
    inquiry = Inquiry(name="R", email="r@e.co", shoot_type="other", brief="x" * 20)
    db.add(inquiry)
    db.commit()
    inquiry_id = inquiry.id

    auth_client.post(f"/admin/inquiries/{inquiry_id}/delete", follow_redirects=False)
    db.expire_all()
    assert db.get(Inquiry, inquiry_id) is None
