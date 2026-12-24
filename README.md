# Parth Sharma Photography

A working portfolio site built from the Claude Design canvas
*Photography Portfolio v2* — automobile, architecture, nature, portrait and concert work,
a filterable archive, series pages, and commission enquiries.

The design is the source of truth. `app/static/css/ds.css` is the design
system vendored verbatim from the design project; `app/static/css/site.css`
promotes the canvas's dark token override and its per-artboard inline styles
into named classes. Rules carry the artboard id they came from (`2a`–`2g`).

---

## Stack

| Layer | Choice | Why |
|---|---|---|
| Web | FastAPI + Uvicorn | Async, typed, one app serves pages and the JSON API |
| Templates | Jinja2, server-rendered | Keeps the design's HTML/CSS intact — no React rewrite |
| Client | Vanilla JS, progressive enhancement | Every feature works with JS disabled |
| ORM | SQLAlchemy 2.0 (typed `Mapped[]`) | — |
| Database | SQLite by default, Postgres via `DATABASE_URL` | Zero setup locally |
| Migrations | Alembic (batch mode, so SQLite can ALTER) | — |
| Images | Pillow | Responsive WebP derivatives generated on upload |
| Auth | Argon2 + JWT in an httpOnly cookie | No token is exposed to page JS |
| Tests | pytest + httpx | 158 tests |

---

## Run it locally

```bash
make install
```

```bash
cp .env.example .env
```

Generate a secret and put it in `.env` as `SECRET_KEY`:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Create the schema, seed the five series and an admin account:

```bash
make seed
```

`make seed` prompts for an admin password (or reads `ADMIN_PASSWORD` from
`.env`). Then:

```bash
make dev
```

- Site — http://127.0.0.1:8000
- Admin — http://127.0.0.1:8000/admin
- API docs — http://127.0.0.1:8000/api/docs *(disabled when `ENVIRONMENT=production`)*

### Seeded content

The design's `image-slot` placeholders have no photographs behind them, so
the seed generates 33 **clearly synthetic** abstract plates in the site
palette across the five series from artboard 2d. They exist so every layout
renders with real data flowing through it — replace them from `/admin`.

Re-seed from scratch at any time:

```bash
make reseed
```

---

## Environment variables

Everything lives in `.env` (see `.env.example`). No secret is hardcoded.

| Variable | Default | Notes |
|---|---|---|
| `SECRET_KEY` | insecure dev value | **Required in production** — the app refuses to boot with the default when `ENVIRONMENT=production` |
| `ENVIRONMENT` | `development` | `production` hides API docs and enables HSTS |
| `DEBUG` | `true` | Log verbosity |
| `BASE_URL` | `http://127.0.0.1:8000` | Used for canonical URLs, OG tags, sitemap |
| `DATABASE_URL` | `sqlite:///./portfolio.db` | `postgresql+psycopg://…` for Postgres |
| `COOKIE_SECURE` | `false` | **Set `true` when serving over HTTPS** |
| `ACCESS_TOKEN_TTL_MINUTES` | `720` | Admin session lifetime |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | — | Read only by `python -m app.seed` |
| `MAX_UPLOAD_BYTES` | `26214400` (25MB) | Per-file upload cap |
| `CONTACT_EMAIL`, `CONTACT_PHONE`, `CONTACT_INSTAGRAM`, `CONTACT_STUDIO` | from the design | Rendered on Contact |
| `BOOKINGS_OPEN` | `true` | Drives the "Bookings open" tag and the hero "New" badge |
| `YEARS_SHOOTING` | `5` | The one About stat that cannot be derived from data |

---

## Database

SQLite needs no setup. The schema is created by `make seed`; thereafter use
Alembic:

```bash
make migrate
```

After changing a model:

```bash
make migration m="add lens metadata"
```

### Switching to Postgres

```bash
pip install "psycopg[binary]"
```

Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/portfolio`, then
`make migrate`. No application code changes.

### Schema

- **series** — the "Bodies of work" contents table (2d): title, category, year, summary, ordering
- **photos** — category, optional series, caption/alt, location, stored filename, intrinsic size, average colour, published/featured flags, ordering
- **inquiries** — contact submissions with a `new → read → replied → archived` status
- **admin_users** — email + Argon2 hash

---

## Tests

```bash
make test
```

Covers every route, archive filtering and pagination boundaries, draft
visibility, contact validation (both the JSON and no-JS paths), the honeypot,
rate limiting, auth (including open-redirect and tampered cookies), and the
full photo/series/enquiry CRUD including derivative cleanup on delete.

---

## Production build

```bash
make build
docker run -p 8000:8000 --env-file .env -v $(pwd)/media:/app/media parth-portfolio
```

Without Docker:

```bash
./.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4
```

Before going live:

1. `ENVIRONMENT=production` and a real `SECRET_KEY`
2. `COOKIE_SECURE=true` and terminate TLS at a reverse proxy
3. `BASE_URL=https://yourdomain`
4. `make migrate`
5. Persist `media/` — uploads and derivatives live there, not in the database
6. Let the proxy serve `/static` and `/media` directly

---

## Deploying (free)

> **This site is live on Vercel**, with the database on Neon and the
> photographs on Cloudinary — the step-by-step walkthrough is in
> [DEPLOY.md](DEPLOY.md). None of the three asks for a card.

Three free accounts, none of which expire or ask for a card. The database and
the photographs live off the app on purpose: a free serverless host has no
persistent disk and rebuilds its filesystem on every deploy, so anything
written beside the code is gone on the next ship.

| What | Where | Free allowance |
| --- | --- | --- |
| The app | [Vercel](https://vercel.com) (Hobby) | serverless, no sleep; pinned to the `sin1` region next to Neon |
| The database | [Neon](https://neon.com) Postgres | 1 GB, no expiry (`ap-southeast-1`, Singapore) |
| The photographs | [Cloudinary](https://cloudinary.com) | 25 credits/month — 1 credit = 1 GB stored or 1 GB served |

None of the three asks for a card, which is the whole reason the photographs
are on Cloudinary rather than in an S3 bucket. Both obvious bucket choices
were tried and rejected: **Cloudflare R2** and **Backblaze B2** each demand a
card before they will switch on, free allowance or not. The app still speaks
S3 if you ever want a bucket — set the `S3_*` variables instead and it will
use them.

`render.yaml` is a leftover Blueprint for running the app on Render instead;
the live site does not use it.

### 1. The database — Neon

1. [neon.com](https://neon.com) → new project, region closest to you.
2. Copy the connection string. Take the **pooled** host — it has `-pooler`
   in the hostname — and keep the `?sslmode=require` on the end.

`postgres://…` is what providers hand out and SQLAlchemy 2.0 rejects it;
`app/config.py` rewrites it to `postgresql+psycopg://…` on the way in, so
paste it as-is.

### 2. The photographs — Cloudinary

1. [cloudinary.com](https://cloudinary.com) → sign up. Email, Google or
   GitHub; no card.
2. The dashboard opens on **Programmable Media → Dashboard**. It shows a
   **Cloud name**, an **API key** and an **API secret** (click to reveal).
   Those are the three variables, and that is the whole setup — there is no
   bucket to create and nothing to make public.

The app has already resized and re-encoded every image with Pillow before it
uploads, and it never asks Cloudinary for a transformation, so the credits go
on storage and bandwidth rather than on work already done.

### 3. The app — Vercel

1. [vercel.com](https://vercel.com) → sign in with GitHub → **Add New →
   Project** → import this repo. `vercel.json` already pins the function to
   `sin1` (next to Neon) and gives it 1 GB and a 60 s ceiling.
2. Under **Environment Variables**, paste `DATABASE_URL` from step 1, the
   three `CLOUDINARY_*` values from step 2, and set `ENVIRONMENT=production`,
   `DEBUG=false`, `COOKIE_SECURE=true`, `BASE_URL=https://<your-app>.vercel.app`
   and a real `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
   These are the same values as `vercel-env.txt`, which is gitignored.
3. **Deploy.**
4. **Schema and admin are not created by the Vercel build** — there is no
   build step that touches the database. Run both once from your machine,
   whose `.env` points `DATABASE_URL` at the same Neon database:

   ```bash
   alembic upgrade head          # creates/updates the tables on Neon
   ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a long passphrase' python -m app.bootstrap
   ```

   Later migrations are applied by the Vercel build on each push to `main`.
5. Upload photographs from a local run (`make dev`), which shares the database
   and photo store: Vercel refuses request bodies over 4.5 MB.
6. To change the password later: `make password`.

### What the free tier actually costs you

Vercel's Hobby functions do not sleep, so there is no wake-up delay; a cold
start is a second or two at most, and the edge cache (see below) answers most
visits without waking the function at all. Photographs are served from
Cloudinary's CDN rather than through the app, so once a page is open its
images load at full speed regardless.

Neon's compute suspends after 5 minutes idle, but it resumes in
milliseconds — you will not notice it.

Public pages are sent with `s-maxage=60, stale-while-revalidate`, so Vercel's
edge serves a cached copy and refreshes it in the background. The one cost is
that an edit in `/admin` can take about a minute, and one refresh, to appear.

### After attaching a custom domain

Update `BASE_URL` to the real origin (e.g. `https://parthsharma.photo`).
Canonical URLs, OG tags and `sitemap.xml` are built from it, so leaving the
`vercel.app` address will point search engines and link previews at the
wrong host.

### Where uploads go

`app/services/storage.py` is the only module that knows. Leave `S3_BUCKET`
empty and it writes under `MEDIA_DIR`, served by the app's own `/media`
mount — that is what local development and the tests use. Set `S3_BUCKET`
and the same calls go to the bucket instead, and the `/media` mount is not
registered at all.

### Seeding placeholder content in production

Not recommended: `python -m app.seed` would add 33 synthetic plates to your
live site. Upload real photographs through `/admin` instead.

---

## What each interaction does

| Element | Behaviour |
|---|---|
| Nav / tab bar / hamburger | Real routes; drawer closes on Esc, outside click, and at desktop width |
| Archive filter chips | Real links; JS swaps the grid in place and pushes history (Back works) |
| Load more | Real link; JS appends the next page and hides itself when exhausted |
| Any plate | Opens a lightbox (←/→, Esc, URL syncs for sharing); without JS it navigates to the photo page |
| Contact form | Per-field validation on blur and submit, honeypot, rate limiting, POST/redirect/GET fallback with errors preserved |
| About stats | Computed from the database — `commissions` counts enquiries marked *replied* |
| Admin | Upload with derivative generation, edit, reorder, publish/feature toggles, delete with file cleanup |

---

## Known limitations

- **Enquiries are stored, then emailed.** A notice goes to the owner and a
  confirmation to the sender, over Gmail with an app password (see
  [DEPLOY.md](DEPLOY.md)). With none set, or the mail server down, the enquiry
  is still saved and listed in `/admin`.
- **The 3D files are cut down.** `static/vendor/three/stage.min.js` is three.js
  r184 bundled (ES module, minified, tree-shaken) from only the names `site.js`
  uses as `THREE.*`, plus `GLTFLoader`; `scripts/slim_model.py` does the same for
  the phone. Using a new `THREE` name means bundling it again.
- **The seeded plates are placeholders,** not photographs.
- **Rate limiting is database-backed per IP** for both sign-in attempts
  (8 per 15 minutes) and enquiries (5 per hour), so the window holds across
  serverless instances and restarts. Argon2 hashing is the real brute-force
  cost; the throttle is defence in depth.
- **The archive's no-JS "Load more"** re-renders from the top rather than
  appending, capped at 60 per request. With JS it appends properly.
- **Counts differ from the mockup** (33 frames, not 425) because they are
  computed from real rows rather than hardcoded.
