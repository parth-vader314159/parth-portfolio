"""What the home page chooses to show."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from app.models import Category
from app.services import gallery
from tests.conftest import add_photo, add_series


def day(n):
    return datetime(2026, 11, n, tzinfo=timezone.utc)


def test_recent_means_taken_recently_not_uploaded_recently(db):
    add_photo(db, "Newest", Category.concert, captured_at=day(20))
    add_photo(db, "Oldest", Category.nature, captured_at=day(1))
    add_photo(db, "Undated", Category.nature)
    add_photo(db, "Middle", Category.nature, captured_at=day(10))
    assert [p.title for p in gallery.recent_photos(db, 4)] == ["Newest", "Middle", "Oldest", "Undated"]


def test_the_flight_carries_only_the_main_albums(client, db):
    for i, category in enumerate((Category.automobile, Category.nature, Category.concert)):
        for n in range(2):
            album = add_series(db, f"{category.label} {n}", category, position=i)
            add_photo(db, f"{category.label} photo {n}", category, album.id)
    links = re.findall(r'class="fly-card[^"]*" href="([^"]+)"', client.get("/").text)
    assert [link.rsplit("/albums/")[-1] for link in links] == ["automobile", "nature", "concert"]


def test_last_tab_is_contact_us(client):
    bar = client.get("/").text.split('class="u-tabbar"')[1].split("</nav>")[0]
    assert "Contact us" in bar and "Menu" not in bar


def test_about_me_shows_one_picture_from_each_main_album(client, db):
    for category in Category:
        album = add_series(db, f"{category.label} set", category)
        add_photo(db, f"{category.label} photo", category, album.id)
    page = client.get("/about").text
    assert re.findall(r'class="ab-pic [^"]*" href="[^"]*/albums/([^"]+)"', page) == [c.value for c in Category]
    assert "Top 100 finalist" in page and "Wallmag Photography Awards 2026" in page
    assert "Commissions" not in page  # nothing to count yet
    bar = page.split('class="u-tabbar"')[1]
    assert "About me" in bar and "Collections" not in bar


def test_about_me_with_nothing_uploaded(client):
    assert client.get("/about").status_code == 200


def test_the_gallery_opens_straight_into_the_flight(client, content):
    page = client.get("/").text
    assert page.count("Essential albums") == 1  # the page's own list, and no copy inside the phone
