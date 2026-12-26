"""Showing every picture at once, and the orders they can be put in."""
from __future__ import annotations

import re
from datetime import datetime

import pytest

from app.models import Category
from app.services import gallery
from tests.conftest import add_photo


@pytest.fixture
def twenty(db):
    """Twenty pictures: two of nature, the rest of cars. The last has no date."""
    made = []
    for n in range(1, 21):
        photo = add_photo(db, f"Car {n}", Category.nature if n > 18 else Category.automobile, position=n)
        photo.captured_at = datetime(2026, 1, 21 - n) if n < 20 else None
        photo.placeholder_color = "#808080" if n % 2 else f"#{n * 8:02x}0000"
        made.append(photo)
    db.commit()
    return made


def titles(client, query):
    return [p["title"] for p in client.get(f"/api/photos?{query}").json()["items"]]


def tiles(client, query=""):
    return re.findall(r'data-lightbox\s+data-slug="[^"]*"\s+data-full="[^"]*"\s+data-title="([^"]*)"',
                      client.get(f"/archive{query}").text)


def test_everything_at_once(client, twenty):
    assert len(tiles(client)) == 13
    assert len(tiles(client, "?show=all")) == 20
    page = client.get("/api/photos?show=all&offset=13").json()
    assert len(page["items"]) == 7 and page["has_more"] is False


def test_orders(client, twenty):
    cars = [f"Car {n}" for n in range(1, 21)]
    assert titles(client, "show=all") == cars
    assert titles(client, "show=all&sort=name") == cars, "2 comes before 10"
    assert titles(client, "show=all&sort=newest") == cars
    # No date is not the oldest date.
    assert titles(client, "show=all&sort=oldest") == cars[18::-1] + ["Car 20"]
    colour = titles(client, "show=all&sort=colour")
    assert colour[:10] == cars[1::2] and set(colour[10:]) == set(cars[::2])


@pytest.mark.parametrize("sort", [s.value for s in gallery.PhotoSort])
def test_pages_join_up_without_gaps_or_repeats(client, twenty, sort):
    paged = sum((titles(client, f"sort={sort}&limit=6&offset={o}") for o in range(0, 20, 6)), [])
    assert paged == titles(client, f"show=all&sort={sort}")


def test_choices_are_kept_together(client, twenty):
    body = client.get("/archive?category=automobile&sort=oldest").text
    assert "Showing 13 of 18 in Automobile" in " ".join(body.split())
    assert "category=automobile&amp;sort=oldest&amp;offset=13" in body
    assert "category=nature&amp;sort=oldest" in body
    assert "category=automobile&amp;sort=oldest&amp;show=all" in body


def test_an_unknown_order_is_ignored_on_the_page_and_refused_by_the_api(client, twenty):
    assert tiles(client, "?sort=sideways") == tiles(client)
    assert client.get("/api/photos?sort=sideways").status_code == 422


def test_an_album_says_only_what_was_written_for_it(client, content, db):
    series = content["auto"]
    series.summary = None
    db.commit()
    body = client.get(f"/series/{series.slug}").text
    assert "constraint did more" not in body
    main = body.split('class="u-body"')[1].split("</main>")[0]
    assert "handheld" not in main
    series.summary = "Three nights in the rain."
    db.commit()
    assert "Three nights in the rain." in client.get(f"/series/{series.slug}").text


def test_outside_addresses_land_on_natural_light(client, db):
    add_photo(db, "Natural Light 4", Category.portrait, position=1)
    db.commit()
    album = client.get("/series/outside", follow_redirects=False)
    assert album.status_code == 301 and album.headers["location"].endswith("/series/natural-light")
    photo = client.get("/photo/outside-4", follow_redirects=False)
    assert photo.status_code == 301 and photo.headers["location"].endswith("/photo/natural-light-4")
    assert client.get("/photo/outside-99").status_code == 404
