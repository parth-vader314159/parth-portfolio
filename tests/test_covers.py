"""Choosing which photograph fronts an album."""
from __future__ import annotations

from app.models import Category
from app.routers.pages import _album_rows
from app.services import gallery
from tests.conftest import add_photo, add_series


def covers(db):
    db.expire_all()
    rows = _album_rows(db)
    return [r.thumbs[0].title for r in rows], gallery.main_albums(rows)[0]["thumbs"][0].title


def two_albums(db):
    out = []
    for i in range(2):
        album = add_series(db, f"Album {i}", Category.nature, position=i)
        out.append([add_photo(db, f"{i}{x}", Category.nature, album.id, position=n) for n, x in enumerate("ab")])
    return out


def test_first_photograph_is_the_cover_until_one_is_chosen(db):
    (_, b0), (_, b1) = two_albums(db)
    assert covers(db) == (["0a", "1a"], "0a")
    gallery.set_cover(db, b1, "main"); db.commit()
    assert covers(db) == (["0a", "1b"], "1b")
    gallery.set_cover(db, b0, "main"); db.commit()
    assert covers(db) == (["0b", "1b"], "0b")  # 1b still fronts its own album


def test_an_unpublished_cover_is_not_shown(db):
    (_, b0), _ = two_albums(db)
    gallery.set_cover(db, b0, "main")
    b0.is_published = False
    db.commit()
    assert covers(db) == (["0a", "1a"], "0a")


def test_admin_chooses_the_cover(auth_client, db):
    _, (_, b1) = two_albums(db)
    form = {"title": b1.title, "category": "nature", "series_id": str(b1.series_id), "is_published": "1", "cover_for": "main"}
    auth_client.post(f"/admin/photos/{b1.id}", data=form)
    assert covers(db) == (["0a", "1b"], "1b")
    assert "Of its album and main album" in auth_client.get("/admin/photos").text
