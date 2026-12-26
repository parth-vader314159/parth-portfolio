"""Render the whole public site to a folder of files.

Why this exists: every free host that still runs a server in 2026 wants a
card on file. Serving files is still given away. So the site is rendered once,
here, and published as plain documents — which also means it never sleeps and
never waits on a cold start.

Nothing about the app changes. The same FastAPI routes and the same templates
produce the pages; this just asks for each one and writes down the answer.
What needed a server at request time — the gallery's paging API and the
enquiry form — is handled by STATIC_BUILD, which swaps the first for a
published JSON document and the second for the visitor's mail client.

    python -m scripts.build_static            # writes ./dist

The admin area is deliberately absent: it stays on your machine, where you
upload photographs as you do now, and this script publishes the result.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

# Must be set before the app's settings are read.
os.environ["STATIC_BUILD"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.services.gallery import PhotoSort  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
ORIGIN = settings.base_url.rstrip("/")


def write(path: Path, body: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode, data = ("wb", body) if isinstance(body, bytes) else ("w", body)
    with open(path, mode) as fh:
        fh.write(data)


def localise(html: str) -> str:
    """Turn this site's own absolute links into root-relative ones.

    `url_for` builds absolute URLs from the request, which would nail every
    link, script, stylesheet and picture to whatever host did the rendering —
    a published page that quietly fetches three.js from a laptop that is no
    longer running. So the origin is stripped wherever it appears, including
    inside the `data-` attributes the stage reads its module URLs from.

    The canonical link is then put back, because that one is meant to be
    absolute: it is how a search engine is told which address is the real
    one, and a relative value there says nothing.
    """
    html = html.replace(f"{ORIGIN}/", "/")
    return re.sub(
        r'(<link rel="canonical" href=")/',
        lambda m: m.group(1) + ORIGIN + "/",
        html,
    )


# The API caps a page, so the catalogue is gathered a page at a time.
PAGE = 60


def fetch_all(client, extra: str = "") -> list[dict]:
    """Every photograph the API will give, paged through to the end."""
    items: list[dict] = []
    offset = 0
    while True:
        page = client.get(f"/api/photos?offset={offset}&limit={PAGE}{extra}").json()
        items += page["items"]
        if not page.get("has_more") or not page["items"]:
            return items
        offset += len(page["items"])


def main() -> int:
    if DIST.exists():
        shutil.rmtree(DIST)

    client = TestClient(app, base_url=ORIGIN)
    pages: list[str] = ["/", "/about", "/archive", "/contact", "/series"]

    # Ask the app what exists rather than reading the database twice over.
    series = client.get("/api/series").json()
    series = series.get("items", series) if isinstance(series, dict) else series
    pages += [f"/series/{s['slug']}" for s in series]

    pages += [f"/albums/{c}" for c in dict.fromkeys(s["category"] for s in series if s["photo_count"])]

    photos = fetch_all(client)
    pages += [f"/photo/{p['slug']}" for p in photos]

    # --- the pages -------------------------------------------------------
    for route in pages:
        response = client.get(route)
        if response.status_code != 200:
            print(f"  !! {route} returned {response.status_code}", file=sys.stderr)
            return 1
        target = DIST / "index.html" if route == "/" else DIST / route.lstrip("/") / "index.html"
        write(target, localise(response.text))
    print(f"  {len(pages)} pages")

    # --- what the gallery pages through ----------------------------------
    categories = [c["value"] for c in client.get("/api/categories").json()["categories"]]
    write(DIST / "data" / "photos-all.json", json.dumps({"items": photos}, separators=(",", ":")))
    for slug in categories:
        items = fetch_all(client, f"&category={slug}")
        write(DIST / "data" / f"photos-{slug}.json", json.dumps({"items": items}, separators=(",", ":")))
    # The other ways to sort, each as the order of the ids.
    orders = {
        sort.value: [p["id"] for p in client.get(f"/api/photos?show=all&sort={sort.value}").json()["items"]]
        for sort in PhotoSort
    }
    write(DIST / "data" / "orders.json", json.dumps(orders, separators=(",", ":")))
    print(f"  {len(categories) + 2} catalogue files")

    # --- the files the app served itself ---------------------------------
    for route, name in (("/robots.txt", "robots.txt"), ("/sitemap.xml", "sitemap.xml")):
        write(DIST / name, client.get(route).text)

    shutil.copytree(ROOT / "app" / "static", DIST / "static")

    # The photographs themselves, when they are not already on Cloudinary.
    # Published this way the site is self-contained and needs no storage
    # account at all — which, on a host that only serves files, is one less
    # thing that can start asking for a card. GitHub Pages allows a
    # repository of about 1 GB, so this holds for a long while.
    if not settings.media_in_bucket and settings.media_dir.is_dir():
        shutil.copytree(settings.media_dir, DIST / "media")
        weight = sum(f.stat().st_size for f in (DIST / "media").rglob("*") if f.is_file())
        print(f"  photographs bundled: {weight / 1_048_576:.1f} MB")
        if weight > 700 * 1_048_576:
            print("  !! approaching GitHub Pages' ~1 GB limit — move to Cloudinary", file=sys.stderr)
    else:
        print("  photographs served from Cloudinary")

    # A 404 the host will serve, and the marker that stops GitHub Pages
    # running the output through Jekyll, which would eat anything beginning
    # with an underscore.
    write(DIST / "404.html", localise(client.get("/does-not-exist").text))
    write(DIST / ".nojekyll", "")

    total = sum(f.stat().st_size for f in DIST.rglob("*") if f.is_file())
    print(f"  {sum(1 for f in DIST.rglob('*') if f.is_file())} files, {total / 1_048_576:.1f} MB -> {DIST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
