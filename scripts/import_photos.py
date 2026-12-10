"""Import folders of photographs as albums, reading what the files already know.

Uploading a few hundred frames one at a time through a web form is nobody's
idea of an evening. Arrange them on disk instead and run this: the folders
become the albums, and the camera's own metadata fills in the exposure and
the date, which is information that was in the file all along.

    photos/
      Automobile/                 <- a category: one of the site's five
        Speed Demons/             <- an album, created if it does not exist
          IMG_1847.jpg
          IMG_1852.jpg
        loose-frame.jpg           <- no album, still in Automobile
      Street/
        Adalat Bazaar, 6am/
          ...

    python -m scripts.import_photos photos --dry-run   # see the plan
    python -m scripts.import_photos photos            # do it

Captions are the one thing a camera cannot supply, and they are what a
screen reader reads aloud. Put a text file beside a photograph with the same
name — IMG_1847.txt — and its contents become the caption. A `location.txt`
in a folder gives every photograph in it the same location.

Running it twice is safe: anything already imported under the same title is
left alone.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Category, Photo, Series
from app.services import gallery, images

SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

# What a camera calls a file before anyone names it.
GENERIC = re.compile(r"^(img|dsc|dscn|dscf|pxl|gopr|p|photo)[\s_-]*\d+$", re.I)


@dataclass
class Candidate:
    path: Path
    category: Category
    series_name: str | None
    title: str
    caption: str | None
    location: str | None
    exposure: str | None
    captured_at: datetime | None


def clean_title(path: Path, album: str | None, index: int) -> str:
    """A title from the filename, or an honest stand-in when it has none."""
    stem = path.stem.strip()
    if GENERIC.match(stem.replace(" ", "")):
        return f"{album} {index}" if album else f"{path.parent.name} {index}"
    words = re.sub(r"[_-]+", " ", stem)
    words = re.sub(r"\s+", " ", words).strip()
    return words[:1].upper() + words[1:] if words else f"Frame {index}"


def _number(value) -> float | None:
    """EXIF rationals arrive as IFDRational, as a bare number, or as a
    (numerator, denominator) pair depending on the camera and the Pillow
    version. Take all three rather than guess at one."""
    if value is None:
        return None
    try:
        if isinstance(value, tuple) and len(value) == 2:
            num, den = value
            return float(num) / float(den) if den else None
        return float(value)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def read_exif(path: Path) -> tuple[str | None, datetime | None]:
    """The exposure line and the moment, as the camera recorded them."""
    try:
        with Image.open(path) as img:
            ifd = img.getexif().get_ifd(ExifTags.IFD.Exif)
    except Exception:
        return None, None

    parts: list[str] = []
    shutter = _number(ifd.get(ExifTags.Base.ExposureTime))
    if shutter:
        parts.append(f"1/{round(1 / shutter)}" if shutter < 1 else f"{shutter:g}s")
    aperture = _number(ifd.get(ExifTags.Base.FNumber))
    if aperture:
        parts.append(f"f/{aperture:g}")
    iso = _number(ifd.get(ExifTags.Base.ISOSpeedRatings))
    if iso:
        parts.append(f"ISO {int(iso)}")

    taken = None
    raw = ifd.get(ExifTags.Base.DateTimeOriginal)
    if raw:
        try:
            taken = datetime.strptime(str(raw), "%Y:%m:%d %H:%M:%S")
        except ValueError:
            taken = None

    return (" · ".join(parts) or None), taken


def collect(root: Path) -> list[Candidate]:
    """Walk the tree and work out what each file is going to become."""
    found: list[Candidate] = []
    valid = {c.value: c for c in Category}

    for cat_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        key = cat_dir.name.strip().lower()
        if key not in valid:
            print(
                f"  skipping {cat_dir.name}/ — not a category "
                f"({', '.join(sorted(valid))})",
                file=sys.stderr,
            )
            continue
        category = valid[key]

        groups: list[tuple[str | None, Path]] = [(None, cat_dir)]
        groups += [(d.name, d) for d in sorted(p for p in cat_dir.iterdir() if p.is_dir())]

        for album, folder in groups:
            shared = folder / "location.txt"
            location = shared.read_text().strip() if shared.is_file() else None

            files = sorted(
                p for p in folder.iterdir()
                if p.is_file() and p.suffix.lower() in SUFFIXES
            )
            for index, path in enumerate(files, start=1):
                sidecar = path.with_suffix(".txt")
                exposure, taken = read_exif(path)
                found.append(Candidate(
                    path=path,
                    category=category,
                    series_name=album,
                    title=clean_title(path, album, index),
                    caption=sidecar.read_text().strip() if sidecar.is_file() else None,
                    location=location,
                    exposure=exposure,
                    captured_at=taken,
                ))
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="show the plan, change nothing")
    ap.add_argument("--draft", action="store_true", help="import unpublished")
    ap.add_argument("--feature", type=int, default=0, metavar="N",
                    help="feature the first N of each album on the home page")
    args = ap.parse_args()

    root = args.folder.expanduser().resolve()
    if not root.is_dir():
        print(f"{root} is not a folder", file=sys.stderr)
        return 1

    items = collect(root)
    if not items:
        print("nothing to import — are the photographs inside a category folder?")
        return 1

    albums = sorted({c.series_name for c in items if c.series_name})
    print(f"{len(items)} photographs, {len(albums)} albums")
    no_caption = sum(1 for c in items if not c.caption)

    if args.dry_run:
        for c in items:
            where = f"{c.category.value}/{c.series_name or '—'}"
            print(f"  {where:38} {c.title:34} {c.exposure or 'no exif'}")
        print(f"\n{no_caption} of {len(items)} have no caption (alt text).")
        return 0

    added = skipped = 0
    with SessionLocal() as db:
        series_ids: dict[tuple[str, Category], int] = {}

        for c in items:
            # Albums are made on first sight, dated by the frames inside them.
            key = (c.series_name, c.category) if c.series_name else None
            if key and key not in series_ids:
                existing = db.scalar(select(Series).where(Series.title == c.series_name))
                if existing is None:
                    year = (c.captured_at or datetime.now()).year
                    existing = Series(
                        slug=gallery.unique_slug(db, Series, c.series_name),
                        title=c.series_name,
                        category=c.category,
                        year=year,
                        is_published=not args.draft,
                        position=len(series_ids) + 1,
                    )
                    db.add(existing)
                    db.flush()
                    print(f"  album: {c.series_name} ({year})")
                series_ids[key] = existing.id

            if db.scalar(select(Photo).where(Photo.title == c.title)) is not None:
                skipped += 1
                continue

            try:
                stored = images.store_image(c.path.read_bytes(), c.path.name)
            except images.ImageError as exc:
                print(f"  !! {c.path.name}: {exc}", file=sys.stderr)
                continue

            position = (db.scalar(select(func.max(Photo.position))) or 0) + 1
            db.add(Photo(
                slug=gallery.unique_slug(db, Photo, c.title),
                title=c.title,
                category=c.category,
                series_id=series_ids.get(key) if key else None,
                caption=c.caption,
                location=c.location,
                exposure=c.exposure,
                filename=stored.filename,
                width=stored.width,
                height=stored.height,
                placeholder_color=stored.placeholder_color,
                is_published=not args.draft,
                is_featured=bool(args.feature) and position <= args.feature,
                position=position,
                captured_at=c.captured_at,
            ))
            db.commit()
            added += 1
            print(f"  [{added}/{len(items)}] {c.title}")

    print(f"\nadded {added}, skipped {skipped} already present")
    if no_caption:
        print(f"{no_caption} have no caption — add alt text from /admin, or with .txt sidecars.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
