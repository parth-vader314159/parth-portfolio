"""Image ingest: validate an upload, store the original, derive responsive sizes.

The design leans on large photographic plates, so every stored photo gets a
set of width-constrained WebP derivatives plus an average colour that the
templates paint behind the plate while the file decodes.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

# Widths cover the plate sizes the design actually uses: 58px series thumbs,
# 120px recent strip, quarter-width archive cells, up to the 1280px full bleed.
DERIVATIVE_WIDTHS = (320, 640, 1024, 1600, 2400)
FULL_WIDTH = 2400
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}
MAX_PIXELS = 80_000_000  # guards against decompression bombs

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class ImageError(ValueError):
    """Raised when an upload is not a usable photograph."""


@dataclass(frozen=True)
class StoredImage:
    filename: str
    width: int
    height: int
    placeholder_color: str


def _originals_dir() -> Path:
    return settings.media_dir / "originals"


def _derived_dir() -> Path:
    return settings.media_dir / "derived"


def _average_color(img: Image.Image) -> str:
    small = img.convert("RGB").resize((1, 1), Image.Resampling.LANCZOS)
    r, g, b = small.getpixel((0, 0))
    # Darken slightly: the plate sits on a near-black ground and a bright
    # placeholder flashes distractingly before the photo arrives.
    r, g, b = (int(c * 0.62) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def store_image(data: bytes, original_name: str) -> StoredImage:
    """Validate, persist and derive. Returns the metadata to save on Photo."""
    if not data:
        raise ImageError("The uploaded file was empty.")
    if len(data) > settings.max_upload_bytes:
        limit_mb = settings.max_upload_bytes // (1024 * 1024)
        raise ImageError(f"That file is larger than the {limit_mb}MB limit.")

    import io

    try:
        img = Image.open(io.BytesIO(data))
        img.verify()  # cheap structural check; consumes the handle
        img = Image.open(io.BytesIO(data))
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageError("That file is not a readable image.") from exc

    if img.format not in ALLOWED_FORMATS:
        raise ImageError("Upload a JPEG, PNG or WebP.")

    # Honour EXIF orientation so portrait frames are not stored on their side.
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    width, height = img.size
    if width < 200 or height < 200:
        raise ImageError("That image is too small to show as a plate.")

    stem = f"{secrets.token_hex(12)}"
    suffix = Path(original_name).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"

    _originals_dir().joinpath(f"{stem}{suffix}").write_bytes(data)

    for target in DERIVATIVE_WIDTHS:
        if target > width and target != DERIVATIVE_WIDTHS[0]:
            # Never upscale, but always emit the smallest size so srcset works.
            continue
        derivative = img.copy()
        derivative.thumbnail((target, target * 4), Image.Resampling.LANCZOS)
        derivative.convert("RGB").save(
            _derived_dir() / f"{stem}-{target}.webp", "WEBP", quality=82, method=5
        )

    full = img.copy()
    full.thumbnail((FULL_WIDTH, FULL_WIDTH * 4), Image.Resampling.LANCZOS)
    full.convert("RGB").save(
        _derived_dir() / f"{stem}-full.webp", "WEBP", quality=88, method=5
    )

    return StoredImage(
        filename=stem,
        width=width,
        height=height,
        placeholder_color=_average_color(img),
    )


def available_widths(image_width: int) -> list[int]:
    widths = [w for w in DERIVATIVE_WIDTHS if w <= image_width]
    return widths or [DERIVATIVE_WIDTHS[0]]


def src_for(filename: str, width: int = 1024) -> str:
    return f"/media/derived/{filename}-{width}.webp"


def full_src_for(filename: str) -> str:
    return f"/media/derived/{filename}-full.webp"


def srcset_for(filename: str, image_width: int) -> str:
    return ", ".join(
        f"/media/derived/{filename}-{w}.webp {w}w" for w in available_widths(image_width)
    )


def delete_image(filename: str) -> None:
    """Remove an original and every derivative. Missing files are ignored."""
    for path in _originals_dir().glob(f"{filename}.*"):
        path.unlink(missing_ok=True)
    for path in _derived_dir().glob(f"{filename}-*.webp"):
        path.unlink(missing_ok=True)
