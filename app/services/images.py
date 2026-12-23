"""Image ingest: validate an upload, store the original, derive responsive sizes.

The design leans on large photographic plates, so every stored photo gets a
set of width-constrained WebP derivatives plus an average colour that the
templates paint behind the plate while the file decodes.
"""
from __future__ import annotations

import io
import logging
import secrets
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings
from app.services.storage import get_storage

logger = logging.getLogger(__name__)

# Widths cover the plate sizes the design actually uses: 58px series thumbs,
# 120px recent strip, quarter-width archive cells, up to the 1280px full bleed.
DERIVATIVE_WIDTHS = (320, 640, 1024, 1600, 2400)
FULL_WIDTH = 2400
# Handed to Pillow as the only decoders it may try. It knows dozens, and most
# of its security fixes are in the ones nobody shoots in. A phone's MPO (a JPEG
# with extra frames) comes in through the JPEG one.
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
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


def _original_key(stem: str, suffix: str) -> str:
    return f"originals/{stem}{suffix}"


def _derived_key(stem: str, label: str) -> str:
    return f"derived/{stem}-{label}.webp"


def _webp_bytes(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "WEBP", quality=quality, method=5)
    return buf.getvalue()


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

    try:
        img = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
        img.verify()  # cheap structural check; consumes the handle
        img = Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS)
        img.load()  # a truncated file passes verify() and fails here
    except UnidentifiedImageError as exc:
        raise ImageError("Upload a JPEG, PNG or WebP.") from exc
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageError("That file is damaged or too large to open.") from exc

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

    try:
        _store_all(stem, suffix, data, img)
    except Exception as exc:
        # Some sizes may already be up. Take them down again rather than leave
        # files behind that nothing will ever point at.
        logger.exception("Storing %s failed part-way", stem)
        discard_image(stem)
        raise ImageError("The photo store did not accept that file. Try again.") from exc

    return StoredImage(
        filename=stem,
        width=width,
        height=height,
        placeholder_color=_average_color(img),
    )


def _store_all(stem: str, suffix: str, data: bytes, img: Image.Image) -> None:
    width = img.width
    storage = get_storage()
    storage.put(_original_key(stem, suffix), data)

    for target in DERIVATIVE_WIDTHS:
        if target > width and target != DERIVATIVE_WIDTHS[0]:
            # Never upscale, but always emit the smallest size so srcset works.
            continue
        derivative = img.copy()
        derivative.thumbnail((target, target * 4), Image.Resampling.LANCZOS)
        storage.put(_derived_key(stem, str(target)), _webp_bytes(derivative, 82))

    full = img.copy()
    full.thumbnail((FULL_WIDTH, FULL_WIDTH * 4), Image.Resampling.LANCZOS)
    storage.put(_derived_key(stem, "full"), _webp_bytes(full, 88))


def available_widths(image_width: int) -> list[int]:
    widths = [w for w in DERIVATIVE_WIDTHS if w <= image_width]
    return widths or [DERIVATIVE_WIDTHS[0]]


def src_for(filename: str, image_width: int, target: int = 1024) -> str:
    """The plain `src`: the largest derivative up to `target` that exists.

    A photograph narrower than `target` never had one made, so asking for it
    by name would be a broken link anywhere `srcset` is not used.
    """
    widths = available_widths(image_width)
    width = max((w for w in widths if w <= target), default=widths[0])
    return get_storage().url(_derived_key(filename, str(width)))


def full_src_for(filename: str) -> str:
    return get_storage().url(_derived_key(filename, "full"))


def srcset_for(filename: str, image_width: int) -> str:
    storage = get_storage()
    return ", ".join(
        f"{storage.url(_derived_key(filename, str(w)))} {w}w"
        for w in available_widths(image_width)
    )


def delete_image(filename: str) -> None:
    """Remove an original and every derivative. Missing files are ignored."""
    storage = get_storage()
    storage.delete_prefix(f"originals/{filename}.")
    storage.delete_prefix(f"derived/{filename}-")


def discard_image(filename: str) -> bool:
    """delete_image for clean-up paths: log a store that is down, never raise."""
    try:
        delete_image(filename)
        return True
    except Exception:
        logger.exception("Files for %s could not be removed", filename)
        return False
