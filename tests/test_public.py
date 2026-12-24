"""Public pages and the JSON API."""
from __future__ import annotations

import re

import pytest

from app.models import Category, Inquiry, InquiryStatus
from tests.conftest import add_photo, add_series


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path", ["/", "/archive", "/series", "/about", "/contact", "/healthz", "/robots.txt", "/sitemap.xml"]
)
def test_every_route_renders(client, content, path):
    assert client.get(path).status_code == 200


def test_pages_render_with_no_content_at_all(client):
    """Empty states must not 500 — a fresh install has nothing in it."""
    for path in ["/", "/archive", "/series", "/about", "/contact"]:
        response = client.get(path)
        assert response.status_code == 200, path


def test_home_shows_computed_counts_not_the_mockup_numbers(client, content):
    body = client.get("/").text
    # The stats band counts up from the database: three published frames in
    # the fixture, not the canvas's 425.
    #
    # Checked as the attribute rather than as a bare "425" anywhere in the
    # page. Static URLs carry an mtime for cache-busting, and a Unix
    # timestamp holding those three digits is roughly a one-in-fourteen
    # event — a substring search failed this test at random, on a page that
    # was perfectly correct, several times a year.
    assert 'data-count="3"' in body
    assert 'data-count="425"' not in body


def test_archive_filters_by_category(client, content):
    # Scoped to the grid: the v4 menu overlay previews the newest frame on
    # every page, so a bare substring check would match that instead.
    grid = _archive_grid(client.get("/archive?category=automobile").text)
    assert "Apex" in grid
    assert "Wingbeat" not in grid


def _archive_grid(body: str) -> str:
    """Just the picture tiles, without the surrounding shell.

    Anchored between the grid's id and the footer that always follows it —
    the grid is a div of divs, so there is no closing tag to match on.
    """
    match = re.search(r'id="archive-grid".*?class="foot-bar"', body, re.S)
    assert match, "archive grid not found in response"
    return match.group(0)


def test_archive_ignores_unknown_category(client, content):
    response = client.get("/archive?category=nonsense", follow_redirects=False)
    assert response.status_code == 302


def test_unpublished_photo_is_not_public(client, content):
    draft = content["photos"][3]
    assert client.get(f"/photo/{draft.slug}").status_code == 404
    assert "Draft Frame" not in client.get("/archive").text


def test_unpublished_series_is_not_public(client, db):
    hidden = add_series(db, "Hidden Work", Category.concert, is_published=False)
    assert client.get(f"/series/{hidden.slug}").status_code == 404


def test_series_detail_renders(client, content):
    response = client.get(f"/series/{content['auto'].slug}")
    assert response.status_code == 200
    assert "Speed Demons" in response.text


def test_photo_detail_renders(client, content):
    response = client.get(f"/photo/{content['photos'][0].slug}")
    assert response.status_code == 200
    assert "Apex" in response.text


def test_missing_pages_return_styled_404(client):
    response = client.get("/series/does-not-exist")
    assert response.status_code == 404
    assert "That frame isn&#39;t here" in response.text


def test_security_headers_present(client):
    headers = client.get("/").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Security-Policy" in headers


# --------------------------------------------------------------------------
# JSON API
# --------------------------------------------------------------------------


def test_api_photos_pagination(client, db):
    for i in range(8):
        add_photo(db, f"Frame {i}", Category.architecture, position=i)

    first = client.get("/api/photos?limit=5").json()
    assert first["total"] == 8
    assert len(first["items"]) == 5
    assert first["has_more"] is True

    second = client.get("/api/photos?limit=5&offset=5").json()
    assert len(second["items"]) == 3
    assert second["has_more"] is False

    ids = {i["id"] for i in first["items"]} | {i["id"] for i in second["items"]}
    assert len(ids) == 8, "pages must not overlap"


def test_api_photos_excludes_drafts(client, content):
    titles = {i["title"] for i in client.get("/api/photos?limit=60").json()["items"]}
    assert "Draft Frame" not in titles


def test_api_photo_includes_srcset_and_full(client, content):
    item = client.get("/api/photos?limit=1").json()["items"][0]
    assert item["src"].startswith("/media/derived/")
    assert "w" in item["srcset"]
    assert item["full"].endswith("-full.webp")


def test_api_search(client, db):
    add_photo(db, "Adalat Bazaar", Category.architecture, location="Patiala")
    add_photo(db, "Pit Wall", Category.automobile, location="Delhi")
    assert client.get("/api/photos?q=adalat").json()["total"] == 1
    assert client.get("/api/photos?q=delhi").json()["total"] == 1
    assert client.get("/api/photos?q=zzz").json()["total"] == 0


def test_api_rejects_bad_limit(client):
    assert client.get("/api/photos?limit=999").status_code == 422
    assert client.get("/api/photos?offset=-1").status_code == 422


def test_api_categories_counts(client, content):
    payload = client.get("/api/categories").json()
    counts = {c["value"]: c["count"] for c in payload["categories"]}
    assert counts["automobile"] == 2
    assert counts["nature"] == 1
    assert counts["architecture"] == 0  # the only architecture frame is a draft
    assert payload["all"] == 3


def test_api_stats_counts_replied_inquiries_as_commissions(client, db, content):
    db.add(
        Inquiry(
            name="A", email="a@b.co", shoot_type="portrait",
            brief="x" * 20, status=InquiryStatus.replied,
        )
    )
    db.commit()
    stats = client.get("/api/stats").json()
    assert stats["frames_online"] == 3
    assert stats["commissions"] == 1
    assert stats["ongoing_series"] == 2


def test_photo_exposure_reaches_the_viewer(client, db, content):
    """The v4 viewer shows an Exposure reading; it comes off the photograph."""
    photo = add_photo(db, "Late Braking", Category.automobile, position=90)
    photo.exposure = "1/1000 · f/2.8"
    db.commit()

    grid = _archive_grid(client.get("/archive").text)
    assert 'data-exposure="1/1000 · f/2.8"' in grid

    item = next(
        p for p in client.get("/api/photos").json()["items"] if p["title"] == "Late Braking"
    )
    assert item["exposure"] == "1/1000 · f/2.8"
    assert item["subject"] == "Automobile"


def test_menu_overlay_is_on_every_page(client, content):
    """The overlay is the only navigation below 900px, so it must always render."""
    for path in ["/", "/archive", "/series", "/about", "/contact"]:
        body = client.get(path).text
        assert 'class="menu"' in body, path
        assert 'id="menu-open"' in body, path
