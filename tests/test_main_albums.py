"""The five main albums, and the albums filed inside them."""

from sqlalchemy import text

from app.models import Category
from tests.conftest import add_photo, add_series


def shelves(db):
    a = add_series(db, "Pit Lane", Category.automobile, position=1)
    b = add_series(db, "Bikes", Category.automobile, position=2)
    c = add_series(db, "Herons", Category.nature, position=3)
    add_series(db, "Bare Walls", Category.architecture, position=4)
    for s in (a, b, c):
        add_photo(db, f"{s.title} 1", s.category, s.id)
    return a, b, c


def test_there_are_five_in_order():
    assert [c.label for c in Category] == [
        "Automobile", "Architecture", "Nature", "Portrait", "Concert"]


def test_the_albums_page_and_home_show_main_albums_only(client, db):
    shelves(db)
    page = client.get("/series").text
    assert "/albums/automobile" in page and "/albums/nature" in page
    assert "/series/pit-lane" not in page
    assert "/albums/architecture" not in page  # nothing in it to show
    assert "2 albums" in page and "1 album<" in page
    assert "/albums/automobile" in client.get("/").text


def test_a_main_album_holds_its_own_albums(client, db):
    shelves(db)
    page = client.get("/albums/automobile").text
    assert "/series/pit-lane" in page and "/series/bikes" in page
    assert "/series/herons" not in page
    assert client.get("/albums/portrait").status_code == 404
    assert client.get("/albums/nonsense").status_code == 404


def test_an_album_leads_back_to_and_stays_within_its_main_album(client, db):
    shelves(db)
    page = client.get("/series/pit-lane").text
    assert "/albums/automobile" in page and "/series/bikes" in page
    assert "/series/herons" not in page


def test_former_names_still_lead_somewhere(client, db):
    shelves(db)
    for old, new in (("/albums/wildlife", "/albums/nature"),
                     ("/archive?category=wildlife", "/archive?category=nature")):
        r = client.get(old, follow_redirects=False)
        assert r.status_code == 301 and r.headers["location"].endswith(new)


def test_rows_the_migration_has_not_reached_still_read(client, db):
    *_, c = shelves(db)
    db.execute(text("UPDATE series SET category='wildlife' WHERE id=:i"), {"i": c.id})
    db.execute(text("UPDATE photos SET category='abstract' WHERE series_id=:i"), {"i": c.id})
    db.commit()
    db.expire_all()
    assert "Herons" in client.get("/albums/nature").text
    counts = {x["value"]: x["count"] for x in client.get("/api/categories").json()["categories"]}
    assert counts["nature"] == 1


def test_the_sitemap_lists_them(client, db):
    shelves(db)
    xml = client.get("/sitemap.xml").text
    assert "/albums/automobile</loc>" in xml and "/albums/architecture<" not in xml
