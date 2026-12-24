"""Regression tests for the December hardening pass.

Each test pins a bug that shipped, so a later change cannot quietly bring it
back: the doubled og:image host, the album chips showing the category name,
and the in-memory login throttle.
"""
from __future__ import annotations

import re

import pytest

from app.deps import absolute_url
from app.models import Category, LoginAttempt
from tests.conftest import (
    ADMIN_EMAIL,
    add_photo,
    add_series,
    make_image_bytes,
)


# --------------------------------------------------------------------------
# og:image must be a single, absolute URL
# --------------------------------------------------------------------------


def _og_image(body: str) -> str | None:
    m = re.search(r'property="og:image" content="([^"]*)"', body)
    return m.group(1) if m else None


def test_absolute_url_leaves_an_absolute_media_url_alone():
    cloud = "https://res.cloudinary.com/demo/image/upload/derived/x-full.webp"
    assert absolute_url(cloud) == cloud  # no second host glued on the front


def test_absolute_url_prefixes_a_local_media_path():
    assert absolute_url("/media/derived/x-full.webp").endswith(
        "/media/derived/x-full.webp"
    )
    assert absolute_url("/media/derived/x-full.webp").startswith("http")


@pytest.mark.parametrize("builder", ["home", "photo", "series"])
def test_og_image_is_one_well_formed_url(client, db, builder):
    series = add_series(db, "Harbour Light", Category.architecture, 2025)
    photo = add_photo(db, "Jetty", Category.architecture, series.id, is_featured=True)

    if builder == "home":
        body = client.get("/").text
    elif builder == "photo":
        body = client.get(f"/photo/{photo.slug}").text
    else:
        body = client.get(f"/series/{series.slug}").text

    url = _og_image(body)
    assert url, f"{builder} page has no og:image"
    # The bug was "https://site...https://res..." — exactly one scheme, and it
    # does not start with the site host immediately followed by another http.
    assert url.count("https://") + url.count("http://") == 1, url
    assert "vercel.apphttp" not in url and "://http" not in url


# --------------------------------------------------------------------------
# Album chips name the album, not its category
# --------------------------------------------------------------------------


def test_series_chips_show_album_titles(client, db):
    a = add_series(db, "Monsoon", Category.architecture, 2025, position=1)
    b = add_series(db, "Dry Season", Category.architecture, 2026, position=2)
    add_photo(db, "Puddle", Category.architecture, a.id)
    add_photo(db, "Dust", Category.architecture, b.id)

    body = client.get(f"/series/{a.slug}").text
    row = re.search(r'class="u-chiprow".*?</div>', body, re.S)
    assert row, "sibling chip row not rendered"
    chips = row.group(0)
    # Both album names appear; the category name does not stand in for them.
    assert "Monsoon" in chips and "Dry Season" in chips
    assert "Street" not in chips


# --------------------------------------------------------------------------
# Login throttle lives in the database, so it survives a cold start
# --------------------------------------------------------------------------


def test_failed_logins_are_recorded_in_the_database(client, admin, db):
    for _ in range(3):
        client.post(
            "/admin/login",
            data={"email": ADMIN_EMAIL, "password": "wrong", "next": "/admin"},
            follow_redirects=False,
        )
    assert db.query(LoginAttempt).count() == 3


def test_throttle_blocks_after_the_limit_and_persists(client, admin, db):
    for _ in range(8):
        client.post(
            "/admin/login",
            data={"email": ADMIN_EMAIL, "password": "wrong", "next": "/admin"},
            follow_redirects=False,
        )
    # The ninth is refused with 429 — and the count that did it is in the database,
    # not a per-process dict that a serverless restart would wipe.
    blocked = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": "wrong", "next": "/admin"},
        follow_redirects=False,
    )
    assert blocked.status_code == 429
    assert db.query(LoginAttempt).count() >= 8


def test_a_successful_login_clears_the_failures(client, admin, db):
    from tests.conftest import ADMIN_PASSWORD

    for _ in range(3):
        client.post(
            "/admin/login",
            data={"email": ADMIN_EMAIL, "password": "wrong", "next": "/admin"},
            follow_redirects=False,
        )
    ok = client.post(
        "/admin/login",
        data={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "next": "/admin"},
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert db.query(LoginAttempt).count() == 0


def test_delete_survives_a_storage_failure(auth_client, db, monkeypatch):
    """A photo delete must still succeed if Cloudinary cannot be reached."""
    from app.routers import admin as admin_router

    series = add_series(db, "Tideline", Category.architecture, 2025)
    photo = add_photo(db, "Groyne", Category.architecture, series.id)

    def boom(_filename):
        raise RuntimeError("cloudinary unreachable")

    monkeypatch.setattr(admin_router.images, "delete_image", boom)
    photo_id = photo.id
    resp = auth_client.post(
        f"/admin/photos/{photo_id}/delete", follow_redirects=False
    )
    # The row is gone from the site even though the file cleanup raised.
    assert resp.status_code == 303
    db.expire_all()  # the request committed in its own session
    assert db.get(type(photo), photo_id) is None
