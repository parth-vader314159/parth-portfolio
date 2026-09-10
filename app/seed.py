"""Seed the database.

Series metadata is taken verbatim from the Claude Design canvas. The canvas
has no real photographs behind its `image-slot` placeholders, so this script
generates clearly-synthetic placeholder plates in the site palette. They exist
so every layout renders with real data flowing through it; replace them from
/admin as actual frames are ready.

    python -m app.seed              # create tables, seed if empty
    python -m app.seed --reset      # drop everything first
    python -m app.seed --no-photos  # series and admin only
"""
from __future__ import annotations

import argparse
import getpass
import io
import math
import random
import sys
import zlib
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw
from sqlalchemy import func, select

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.models import AdminUser, Category, Photo, Series
from app.security import hash_password
from app.services import gallery, images

# --- series, straight from artboard 2d ------------------------------------
SERIES_SEED = [
    {
        "title": "Speed Demons",
        "category": Category.automobile,
        "year": 2026,
        "summary": "Paddock light, brake dust, and the half-second before the apex.",
        "frames": 8,
    },
    {
        "title": "The Greens, The Yellows and everything in between",
        "category": Category.wildlife,
        "year": 2025,
        "summary": "Long waits in the hide, mostly for nothing, occasionally for this.",
        "frames": 7,
    },
    {
        "title": "Adalat Bazaar, 6am",
        "category": Category.street,
        "year": 2024,
        "summary": "The hour the market belongs to the people who set it up.",
        "frames": 7,
    },
    {
        "title": "Panel & Shadow",
        "category": Category.abstract,
        "year": 2023,
        "summary": "Everything recognisable taken out of the frame.",
        "frames": 6,
    },
    {
        "title": "Faces standing out",
        "category": Category.portrait,
        "year": 2022,
        "summary": "Commissioned portraits, shot the way I shoot everything else.",
        "category_note": "Portrait · commissioned",
        "frames": 5,
    },
]

FRAME_TITLES = {
    Category.automobile: [
        "Apex, Late Braking", "Pit Wall", "Tyre Smoke, Turn 4", "Grid Walk",
        "Cold Start", "Rear Quarter", "Under the Lights", "Parc Fermé",
    ],
    Category.wildlife: [
        "Before the Rains", "Sambar, Half Light", "The Waiting Hide", "Wingbeat",
        "Waterhole, 5:40am", "Undergrowth", "Eyes in the Grass",
    ],
    Category.street: [
        "Adalat Bazaar", "Chai, First Round", "Shutters Up", "Cycle Repair",
        "Crossing, Monsoon", "The Flower Seller", "Sunday Queue",
    ],
    Category.abstract: [
        "Panel & Shadow", "Fold", "Reflected Stack", "Three Verticals",
        "Interference", "Negative Space",
    ],
    Category.portrait: [
        "Studio, One Light", "Against the Wall", "Hands First",
        "Half Turn", "The Long Look",
    ],
}

LOCATIONS = [
    "Patiala, Punjab", "Buddh International Circuit", "Thapar, Patiala",
    "Delhi NCR", "Chandigarh", "Ranthambore", "Adalat Bazaar, Patiala",
]

# Palette drawn from the design tokens.
PALETTE = [
    (19, 25, 54), (28, 28, 27), (110, 124, 137),
    (78, 0, 0), (63, 74, 117), (154, 167, 179), (20, 20, 19),
]

RATIOS = [(3, 2), (4, 3), (3, 4), (2, 3), (1, 1), (16, 9)]


def _placeholder_image(seed: int, width: int, height: int) -> bytes:
    """A deterministic abstract plate — obviously not a photograph."""
    rng = random.Random(seed)
    base = rng.choice(PALETTE)
    img = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(img, "RGBA")

    # Soft diagonal wash so plates are not flat blocks of colour.
    for i in range(0, width + height, 6):
        shade = int(18 * math.sin(i / 90.0 + seed))
        draw.line([(i, 0), (0, i)], fill=(255, 255, 255, max(0, shade)), width=3)

    # A few bands and a single accent block, echoing the modernist grid.
    for _ in range(rng.randint(2, 4)):
        x0 = rng.randint(-width // 4, width)
        w = rng.randint(width // 12, width // 3)
        tone = rng.choice(PALETTE)
        draw.rectangle([x0, 0, x0 + w, height], fill=tone + (rng.randint(40, 110),))

    bx = rng.randint(0, max(1, width - width // 3))
    by = rng.randint(0, max(1, height - height // 3))
    draw.rectangle(
        [bx, by, bx + width // 3, by + height // 4],
        fill=rng.choice(PALETTE) + (rng.randint(90, 160),),
    )

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def seed_series(db) -> list[Series]:
    created = []
    for position, spec in enumerate(SERIES_SEED, start=1):
        existing = db.scalar(select(Series).where(Series.title == spec["title"]))
        if existing:
            created.append(existing)
            continue
        series = Series(
            slug=gallery.unique_slug(db, Series, spec["title"]),
            title=spec["title"],
            category=spec["category"],
            year=spec["year"],
            summary=spec["summary"],
            category_note=spec.get("category_note"),
            position=position,
            is_published=True,
        )
        db.add(series)
        created.append(series)
    db.commit()
    for s in created:
        db.refresh(s)
    return created


def seed_photos(db, series_rows: list[Series]) -> int:
    made = 0
    position = (db.scalar(select(func.max(Photo.position))) or 0)
    now = datetime.now(timezone.utc)

    for series, spec in zip(series_rows, SERIES_SEED):
        titles = FRAME_TITLES[spec["category"]]
        for i in range(spec["frames"]):
            title = titles[i % len(titles)]
            if i >= len(titles):
                title = f"{title} {i // len(titles) + 1}"

            if db.scalar(select(Photo.id).where(Photo.title == title)) is not None:
                continue

            # Deterministic per (series, title) so re-seeding is reproducible.
            seed_value = zlib.crc32(f"{series.slug}:{title}".encode()) % 10_000
            rng = random.Random(seed_value)
            rw, rh = rng.choice(RATIOS)
            long_edge = rng.choice([1400, 1600, 1800])
            if rw >= rh:
                width, height = long_edge, round(long_edge * rh / rw)
            else:
                width, height = round(long_edge * rw / rh), long_edge
            data = _placeholder_image(seed_value, width, height)

            stored = images.store_image(data, f"{series.slug}-{i}.jpg")
            position += 1
            db.add(
                Photo(
                    slug=gallery.unique_slug(db, Photo, title),
                    title=title,
                    category=spec["category"],
                    series_id=series.id,
                    caption=f"Placeholder plate for “{series.title}”. Replace from /admin.",
                    location=rng.choice(LOCATIONS),
                    filename=stored.filename,
                    width=stored.width,
                    height=stored.height,
                    placeholder_color=stored.placeholder_color,
                    is_published=True,
                    # One featured frame per series drives the home work index.
                    is_featured=(i == 0),
                    position=position,
                    captured_at=now - timedelta(days=rng.randint(1, 900)),
                )
            )
            made += 1
        db.commit()
    return made


def seed_admin(db, password: str | None) -> AdminUser | None:
    existing = db.scalar(select(AdminUser))
    if existing:
        print(f"  admin already exists: {existing.email}")
        return existing

    password = password or settings.admin_password
    if not password:
        if sys.stdin.isatty():
            password = getpass.getpass(f"  password for {settings.admin_email}: ")
        else:
            print(
                "  no admin created — set ADMIN_PASSWORD in .env, "
                "or run this from a terminal to be prompted."
            )
            return None

    if len(password) < 10:
        print("  admin not created — use a password of at least 10 characters.")
        return None

    user = AdminUser(email=settings.admin_email, password_hash=hash_password(password))
    db.add(user)
    db.commit()
    print(f"  admin created: {user.email}")
    return user


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the portfolio database.")
    parser.add_argument("--reset", action="store_true", help="drop all tables first")
    parser.add_argument("--no-photos", action="store_true", help="skip placeholder photographs")
    parser.add_argument("--admin-password", default=None, help="password for the admin account")
    args = parser.parse_args()

    if args.reset:
        print("Dropping all tables…")
        Base.metadata.drop_all(engine)

    print("Creating tables…")
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        print("Seeding series…")
        series_rows = seed_series(db)
        print(f"  {len(series_rows)} series")

        if args.no_photos:
            print("Skipping photographs (--no-photos).")
        else:
            print("Generating placeholder plates…")
            made = seed_photos(db, series_rows)
            print(f"  {made} photographs")

        print("Admin account…")
        seed_admin(db, args.admin_password)

        stats = gallery.site_stats(db)
        print(
            f"\nDone. {stats.frames_online} frames online across "
            f"{stats.ongoing_series} series."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
