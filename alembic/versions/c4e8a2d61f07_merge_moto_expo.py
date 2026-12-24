"""Moto Expo Arrivals joins Moto Expo

Revision ID: c4e8a2d61f07
Revises: b7d3f1a90c25

The arrivals follow the pictures already there, numbered on from them, and the
emptied album goes. Photo addresses do not change; the old album's address is
redirected in app/routers/pages.py. On a database without the two albums this
does nothing.
"""
import sqlalchemy as sa
from alembic import op

revision = "c4e8a2d61f07"
down_revision = "b7d3f1a90c25"
branch_labels = None
depends_on = None

KEPT, FOLDED = "moto-expo", "moto-expo-arrivals"

series = sa.table(
    "series",
    *(sa.column(c) for c in ("id", "slug", "title", "category", "year", "position")),
    sa.column("is_published", sa.Boolean),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("updated_at", sa.DateTime(timezone=True)),
)
photos = sa.table("photos", *(sa.column(c) for c in ("id", "slug", "title", "series_id", "position")))


def _album(db, slug):
    return db.execute(sa.select(series).where(series.c.slug == slug)).mappings().first()


def _pictures(db, album_id):
    return db.execute(
        sa.select(photos).where(photos.c.series_id == album_id)
        .order_by(photos.c.position, photos.c.id)
    ).mappings().all()


def upgrade() -> None:
    db = op.get_bind()
    kept, folded = _album(db, KEPT), _album(db, FOLDED)
    if not kept or not folded:
        return
    here = _pictures(db, kept["id"])
    last = max((p["position"] for p in here), default=0)
    for n, photo in enumerate(_pictures(db, folded["id"]), start=1):
        values = {"series_id": kept["id"], "position": max(photo["position"], last + n)}
        # Only the numbered stand-ins. A title someone wrote stays as written.
        if photo["title"].startswith("Moto Expo Arrivals "):
            values["title"] = f"Moto Expo {len(here) + n}"
        db.execute(photos.update().where(photos.c.id == photo["id"]).values(**values))
    db.execute(series.delete().where(series.c.id == folded["id"]))


def downgrade() -> None:
    db = op.get_bind()
    kept = _album(db, KEPT)
    if not kept or _album(db, FOLDED):
        return
    moved = [p for p in _pictures(db, kept["id"]) if p["slug"].startswith(FOLDED + "-")]
    if not moved:
        return
    now = sa.func.current_timestamp()
    db.execute(series.insert().values(
        slug=FOLDED, title="Moto Expo Arrivals", category=kept["category"], year=kept["year"],
        position=kept["position"] + 1, is_published=True, created_at=now, updated_at=now,
    ))
    folded = _album(db, FOLDED)
    for photo in moved:
        number = photo["slug"].removeprefix(FOLDED + "-")
        db.execute(photos.update().where(photos.c.id == photo["id"]).values(
            series_id=folded["id"], title=f"Moto Expo Arrivals {number}",
        ))
