"""The copy has to hold everything, and never overwrite another."""
from __future__ import annotations

import sqlite3

import pytest

from app.config import settings
from app.models import Category
from app.services import images
from scripts import backup
from tests.conftest import add_photo, add_series


def test_backup_holds_every_row_and_overwrites_nothing(db, admin, tmp_path):
    album = add_series(db, "Hills", Category.nature)
    add_photo(db, "Ridge", Category.nature, album.id)
    target = tmp_path / "copy.db"
    counts = backup.copy(settings.database_url, target)
    assert (counts["series"], counts["photos"], counts["admin_users"]) == (1, 1, 1)
    assert sqlite3.connect(target).execute("select title from photos").fetchall() == [("Ridge",)]
    with pytest.raises(FileExistsError):
        backup.copy(settings.database_url, target)


def test_admin_thumbnails_come_from_the_photo_store(auth_client, db):
    album = add_series(db, "Hills", Category.nature)
    photo = add_photo(db, "Ridge", Category.nature, album.id)
    for page in ("/admin/photos", "/admin/series"):
        assert images.src_for(photo.filename, photo.width, 320) in auth_client.get(page).text


def test_an_edited_stylesheet_shows_without_a_restart(tmp_path, monkeypatch):
    from app import deps

    (tmp_path / "static").mkdir()
    sheet = tmp_path / "static" / "x.css"
    monkeypatch.setattr(deps, "BASE_DIR", tmp_path)
    monkeypatch.setattr(deps, "_STAMPS", {})
    sheet.write_text("a{}")
    before = deps.asset("x.css")
    sheet.write_text("b{}")
    assert deps.asset("x.css") != before
