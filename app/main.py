"""Application entry point."""
from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
import pathlib

from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from app.config import BASE_DIR, settings
from app.deps import base_context, templates
from app.routers import admin, api, auth, pages

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Starting %s (%s)", settings.app_name, settings.environment)
    yield
    logger.info("Shutting down")


app = FastAPI(
    title=settings.app_name,
    description="Portfolio site and commission enquiries.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if not settings.is_production else None,
)

# three.js is 2MB of JavaScript as it sits on disk and about a quarter of
# that over the wire, which is the difference between a phone showing the
# opening sequence and a phone showing nothing for several seconds. Text
# compresses; the .glb and the WebP derivatives are already packed, and the
# 500-byte floor keeps this off the small JSON the gallery polls.
app.add_middleware(GZipMiddleware, minimum_size=500)

class CachedStatic(StaticFiles):
    """Static files that a browser is allowed to keep.

    Starlette sends `max-age=0, must-revalidate` on everything, which means a
    reload asks the origin about every file it already has. On Vercel every one
    of those questions wakes the Python function, so a page of ~30 assets pays
    ~30 round trips — and the answer is almost always "unchanged". That is what
    made a reload feel like a cold start: it was one.

    Two shelf lives, because the URLs differ. Anything `asset()` builds carries
    the file's mtime in the query, so a new file is a new URL and the old one
    can be kept forever. The vendored three.js reaches its own `./three.core.js`
    by a relative path we cannot stamp, so those keep a day of freshness and a
    month of `stale-while-revalidate`: instant from cache, refreshed in the
    background, never more than a day behind.
    """

    IMMUTABLE = frozenset({"css", "js", "img", "fonts", "models"})
    # s-maxage is the one Vercel's edge reads: without it the CDN holds
    # nothing and every visitor, not just every reload, wakes the function.
    YEAR = "public, max-age=31536000, s-maxage=31536000, immutable"
    DAY = "public, max-age=86400, s-maxage=86400, stale-while-revalidate=2592000"

    def file_response(self, full_path, stat_result, scope, status_code=200):
        resp = super().file_response(full_path, stat_result, scope, status_code)
        # From the path on disk, not the one in the scope: a mount rewrites
        # that one, and which half you get has changed between Starlette
        # versions. The first folder under static/ is what decides.
        try:
            top = pathlib.PurePath(full_path).relative_to(self.directory).parts[0]
        except (ValueError, IndexError):
            top = ""
        resp.headers["Cache-Control"] = self.YEAR if top in self.IMMUTABLE else self.DAY
        return resp


app.mount("/static", CachedStatic(directory=str(BASE_DIR / "static")), name="static")
# Only when media is on the local disk. With a bucket configured the photos
# are served from its own hostname and this mount would never be hit.
if not settings.media_in_bucket:
    app.mount("/media", StaticFiles(directory=str(settings.media_dir)), name="media")

app.include_router(pages.router)
app.include_router(api.router)
app.include_router(auth.router)
app.include_router(admin.router)


# Public pages are the same for everyone, so the CDN may answer for the app:
# from its copy at once, refreshing it in the background when it is over a
# minute old. Browsers are still told to ask each time. The cost is that an
# edit in /admin can take a minute, and one visit, to appear.
EDGE_CACHE = "public, max-age=0, s-maxage=60, stale-while-revalidate=86400"
_EDGE_PAGES = re.compile(
    r"/|/(archive|series|about|contact)|/(series|photo)/[^/]+"
    r"|/api/(photos|series)(/[^/]+)?|/api/(categories|stats)"
)


def _edge_may_keep(request: Request, response: Response) -> bool:
    return (
        request.method in ("GET", "HEAD")
        and response.status_code == 200
        and _EDGE_PAGES.fullmatch(request.url.path) is not None
        # The thank-you page carries the sender's address in its query.
        and not (request.url.path == "/contact" and request.url.query)
        and "set-cookie" not in response.headers
    )


# Photographs held off the app come from another origin, which the browser will
# refuse to draw unless the policy names it.
_IMG_SOURCES = ("'self'", "data:", "blob:", settings.media_source)


def _foreign_admin_post(request: Request) -> bool:
    """True when another site is trying to act in the admin.

    The session cookie is SameSite=Lax, which already keeps it off such a
    request; this does not rely on every browser getting that right. It covers
    sign-in and sign-out too, which need no cookie to be abused.
    """
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return False
    if not request.url.path.startswith("/admin"):
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return request.headers.get("sec-fetch-site") in ("cross-site", "same-site")
    ours = {request.headers.get("host"), urlsplit(settings.base_url).netloc}
    return urlsplit(origin).netloc not in ours


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if _foreign_admin_post(request):
        response = Response("That request came from another site.", status_code=403)
    else:
        response = await call_next(request)
    if request.url.path.startswith("/admin"):
        # Enquiries and drafts: not for a shared computer's Back button.
        response.headers["Cache-Control"] = "no-store"
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    # Fonts come from Google; everything else is same-origin. No inline JS is
    # used, but the templates do carry a handful of inline style attributes.
    # blob: is for the 3D model on the home page: GLTFLoader unpacks the GLB's
    # embedded textures into blob URLs and then fetches them back.
    #
    # wttr.in is the lock screen's temperature. It is the one origin the page
    # talks to that is not ours, it is reached only from the home page, and
    # the screen falls back to the drawn figure if it does not answer — so
    # this widens connect-src by exactly one host and nothing depends on it.
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; "
        f"img-src {' '.join(filter(None, _IMG_SOURCES))}; "
        "connect-src 'self' blob: https://wttr.in; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "script-src 'self'; "
        "object-src 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'self'; "
        "base-uri 'self'",
    )
    if _edge_may_keep(request, response):
        response.headers.setdefault("Cache-Control", EDGE_CACHE)
    if settings.is_production:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


def _wants_json(request: Request) -> bool:
    if request.url.path.startswith("/api"):
        return True
    return "application/json" in request.headers.get("accept", "")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    # require_admin_page signals a redirect by raising 303 with a Location.
    if exc.status_code == 303 and exc.headers and "Location" in exc.headers:
        return RedirectResponse(exc.headers["Location"], status_code=303)

    if _wants_json(request):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    heading, message = _error_copy(exc.status_code, str(exc.detail))
    return templates.TemplateResponse(
        request,
        "error.html",
        base_context(
            request, "error", status=exc.status_code, heading=heading, message=message
        ),
        status_code=exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if _wants_json(request):
        return JSONResponse({"detail": exc.errors()}, status_code=422)
    return templates.TemplateResponse(
        request,
        "error.html",
        base_context(
            request,
            "error",
            status=422,
            heading="That request didn't make sense",
            message="Something in the form or the link was malformed. Try again from the page it came from.",
        ),
        status_code=422,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s", request.url.path)
    if _wants_json(request):
        return JSONResponse({"detail": "Internal server error"}, status_code=500)
    return templates.TemplateResponse(
        request,
        "error.html",
        base_context(
            request,
            "error",
            status=500,
            heading="Something broke on my end",
            message="That's mine to fix, not yours. Try again in a moment.",
        ),
        status_code=500,
    )


def _error_copy(status_code: int, detail: str) -> tuple[str, str]:
    if status_code == 404:
        return (
            "That frame isn't here",
            "The page or photograph you're after has moved or never existed. "
            "The archive is the best place to pick the trail back up.",
        )
    if status_code == 403:
        return ("Not yours to open", "You don't have access to that page.")
    if status_code == 429:
        return ("Slow down a moment", detail or "Too many requests. Try again shortly.")
    return ("Something went wrong", detail or "An unexpected error occurred.")


@app.get("/healthz", include_in_schema=False)
def healthz() -> dict:
    return {"status": "ok"}
