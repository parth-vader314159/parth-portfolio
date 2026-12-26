"""The Outside album becomes Natural Light

Revision ID: e5a9c1d70b38
Revises: d2b6f4c7e915

Its numbered pictures are renamed with it. The old addresses are redirected in
app/routers/pages.py. On a database without the album this does nothing.
"""
import sqlalchemy as sa
from alembic import op

revision = "e5a9c1d70b38"
down_revision = "d2b6f4c7e915"
branch_labels = None
depends_on = None

OLD, NEW = ("outside", "Outside"), ("natural-light", "Natural Light")

series = sa.table("series", *(sa.column(c) for c in ("id", "slug", "title")))
photos = sa.table("photos", *(sa.column(c) for c in ("id", "slug", "title", "series_id")))


def _rename(before, after) -> None:
    db = op.get_bind()
    ids = {
        slug: db.scalar(sa.select(series.c.id).where(series.c.slug == slug))
        for slug in (before[0], after[0])
    }
    album = ids[before[0]]
    if album is None or ids[after[0]] is not None:
        return
    db.execute(series.update().where(series.c.id == album).values(slug=after[0], title=after[1]))

    taken = set(db.scalars(sa.select(photos.c.slug)))
    for photo in db.execute(sa.select(photos).where(photos.c.series_id == album)).mappings().all():
        values = {}
        # Only the numbered stand-ins. A title someone wrote stays as written.
        number = photo["title"].removeprefix(before[1] + " ")
        if number != photo["title"] and number.isdigit():
            values["title"] = f"{after[1]} {number}"
        number = photo["slug"].removeprefix(before[0] + "-")
        slug = f"{after[0]}-{number}"
        if number != photo["slug"] and number.isdigit() and slug not in taken:
            values["slug"] = slug
        if values:
            db.execute(photos.update().where(photos.c.id == photo["id"]).values(**values))


def upgrade() -> None:
    _rename(OLD, NEW)


def downgrade() -> None:
    _rename(NEW, OLD)
