"""The album flythrough on the home page."""

from app.models import Category
from app.schemas import SeriesOut
from app.services import gallery


def album(n, category, thumbs=True):
    out = SeriesOut(id=n, slug=f"a{n}", title=f"A{n}", category=category, year=2026)
    out.thumbs = [object()] if thumbs else []
    return out


def test_genres_take_turns_and_empty_albums_sit_out():
    albums = [album(i, Category.automobile) for i in range(4)]
    albums += [album(9, Category.nature), album(10, Category.architecture, thumbs=False)]
    assert [a.id for a in gallery.flight(albums)] == [0, 9, 1, 2, 3]


def test_it_is_kept_to_a_length():
    albums = [album(i, Category.concert) for i in range(30)]
    assert len(gallery.flight(albums, limit=14)) == 14
    assert gallery.flight([]) == []
