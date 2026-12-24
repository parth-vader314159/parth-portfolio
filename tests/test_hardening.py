"""Admin sessions, cross-site requests and uploads that fail part-way."""
from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.config import settings
from app.models import Category, Photo
from app.services import images
from app.set_password import set_password
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, make_image_bytes

ROOT = Path(__file__).resolve().parent.parent


def _stored() -> set[str]:
    return {p.name for p in settings.media_dir.rglob("*") if p.is_file()}


def _upload(client, **data):
    return client.post(
        "/admin/photos",
        data={"title": "Pier", "category": "architecture", **data},
        files={"upload": ("a.jpg", make_image_bytes(), "image/jpeg")},
        follow_redirects=False,
    )


@pytest.mark.parametrize("path", ["/admin/login", "/admin/logout", "/admin/photos"])
@pytest.mark.parametrize(
    "headers", [{"origin": "https://evil.example"}, {"origin": "null"}, {"sec-fetch-site": "cross-site"}]
)
def test_other_sites_cannot_post_to_the_admin(auth_client, path, headers):
    assert auth_client.post(path, headers=headers, follow_redirects=False).status_code == 403


def test_our_own_origin_can(client, admin):
    response = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        headers={"origin": "http://testserver"},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_admin_pages_are_never_stored(auth_client):
    assert auth_client.get("/admin").headers["cache-control"] == "no-store"
    assert auth_client.get("/admin/login").headers["cache-control"] == "no-store"


def test_changing_the_password_signs_everyone_out(auth_client, admin, db):
    assert auth_client.get("/admin", follow_redirects=False).status_code == 200
    with pytest.raises(ValueError):
        set_password(db, admin, "short")
    set_password(db, admin, "a-brand-new-passphrase")
    assert auth_client.get("/admin", follow_redirects=False).status_code == 303


def test_an_upload_that_fails_part_way_leaves_nothing(auth_client, db, monkeypatch):
    before = _stored()
    store = images.get_storage()
    real, calls = store.put, []

    def flaky(key, data):
        calls.append(key)
        if len(calls) == 3:
            raise RuntimeError("store went away")
        real(key, data)

    monkeypatch.setattr(store, "put", flaky)
    response = _upload(auth_client)
    assert response.status_code == 303 and "error=" in response.headers["location"]
    assert len(calls) == 3
    assert _stored() == before
    assert db.scalar(select(func.count()).select_from(Photo)) == 0


def test_a_row_that_will_not_save_leaves_nothing(auth_client, monkeypatch):
    from sqlalchemy.orm import Session

    before = _stored()

    def no(self):
        raise RuntimeError("database went away")

    monkeypatch.setattr(Session, "commit", no)
    response = _upload(auth_client)
    assert response.status_code == 303 and "error=" in response.headers["location"]
    assert _stored() == before


def test_an_album_that_no_longer_exists_is_ignored(auth_client, db):
    assert _upload(auth_client, series_id="999").status_code == 303
    assert db.scalar(select(Photo)).series_id is None


def test_only_photo_formats_are_opened():
    for fmt in ("GIF", "TIFF", "BMP"):
        buf = io.BytesIO()
        Image.new("RGB", (400, 400)).save(buf, fmt)
        with pytest.raises(images.ImageError):
            images.store_image(buf.getvalue(), "x.jpg")


def test_a_phone_mpo_is_still_a_photograph():
    buf = io.BytesIO()
    frame = Image.new("RGB", (400, 300), "navy")
    frame.save(buf, "MPO", save_all=True, append_images=[frame])
    assert images.store_image(buf.getvalue(), "phone.jpg").width == 400


def test_a_truncated_photo_is_refused():
    data = make_image_bytes()
    with pytest.raises(images.ImageError):
        images.store_image(data[: len(data) // 2], "x.jpg")


def test_notices_survive_awkward_titles(auth_client):
    response = _upload(auth_client, title="Salt & Smoke #2")
    page = auth_client.get(response.headers["location"]).text
    assert "Added “Salt &amp; Smoke #2”" in page


def test_the_thank_you_page_keeps_a_plus_in_the_address(client):
    response = client.post(
        "/contact",
        data={"name": "Asha", "email": "asha+site@example.com", "brief": "A car, at dusk, please."},
    )
    assert "asha+site@example.com" in response.text


def test_the_script_never_assumes_an_observer():
    """Servo has no IntersectionObserver; assuming one blanked the whole site."""
    js = (ROOT / "app/static/js/site.js").read_text()
    for name in ("IntersectionObserver", "ResizeObserver"):
        assert js.count(f"new {name}(") <= js.count(f'"{name}" in window')
