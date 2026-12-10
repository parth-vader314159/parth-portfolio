# Parth Sharma Photography

A working portfolio site built from the Claude Design canvas
*Photography Portfolio v2* — automobile, wildlife, street and abstract work,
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
| Tests | pytest + httpx | 62 tests |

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

Three free accounts, none of which expire or ask for a card, and nothing of
value stored on
Render. That split is forced: Render gives a web service away but takes the
durable parts back — a free web service has no persistent disk and rebuilds
its filesystem on every deploy, and a free Render Postgres is **deleted 30
days** after it is created.

| What | Where | Free allowance |
| --- | --- | --- |
| The app | [Render](https://render.com) | sleeps after 15 min idle, ~1 min to wake |
| The database | [Neon](https://neon.com) Postgres | 1 GB, no expiry |
| The photographs | [Backblaze B2](https://www.backblaze.com/cloud-storage) | 10 GB, no expiry |

None of the three asks for a card. Cloudflare R2 is the obvious choice for
the bucket and is deliberately *not* used here: it makes you put a card on
the account before it will enable R2 at all, free tier or not.

`render.yaml` is a Blueprint describing the web service only. The database
and the bucket are created by hand, once, and pasted into its environment.

### 1. The database — Neon

1. [neon.com](https://neon.com) → new project, region closest to you.
2. Copy the connection string. Take the **pooled** host — it has `-pooler`
   in the hostname — and keep the `?sslmode=require` on the end.

`postgres://…` is what providers hand out and SQLAlchemy 2.0 rejects it;
`app/config.py` rewrites it to `postgresql+psycopg://…` on the way in, so
paste it as-is.

### 2. The photographs — Backblaze B2

1. [backblaze.com](https://www.backblaze.com/cloud-storage) → sign up for
   **B2 Cloud Storage**. Email and password only; no card.
2. **Buckets → Create a Bucket.** The name is global across all of
   Backblaze, so make it specific. Set **Files in Bucket** to **Public** —
   `<img src>` points straight at the bucket, so it has to be readable
   without credentials. That is `S3_BUCKET`.
3. The bucket list shows an **Endpoint** like `s3.us-east-005.backblazeb2.com`.
   `S3_ENDPOINT_URL` is that with `https://` in front, and `S3_REGION` is the
   region inside it — `us-east-005` here. B2 signs with the real region, so
   unlike R2 it cannot be left as `auto`.
4. **Application Keys → Add a New Application Key.** Restrict it to this one
   bucket, access **Read and Write**. `keyID` is `S3_ACCESS_KEY_ID` and
   `applicationKey` is `S3_SECRET_ACCESS_KEY` — the secret is shown once, so
   copy it now.
5. For `S3_PUBLIC_BASE_URL`, upload any file through the B2 web UI, click it,
   and copy the **Friendly URL** it shows you, minus the filename on the end.
   Take it from the UI rather than assembling it by hand — B2 hands out more
   than one public hostname shape and only the UI knows which is yours.

### 3. The app — Render

1. Render dashboard → **New → Blueprint** → pick this repo → **Apply**.
2. It will stop and ask for the variables marked `sync: false`. Fill in
   `DATABASE_URL` from step 1 and the five `S3_*` values from step 2.
3. The first build runs `alembic upgrade head`, creating the schema, then
   `python -m app.bootstrap`, which does nothing yet.
4. To create your admin login: service → **Environment** → set `ADMIN_EMAIL`
   and `ADMIN_PASSWORD` (10+ characters) → **Save**, which redeploys. The
   build log prints `bootstrap: created admin …`.
5. **Delete `ADMIN_PASSWORD`** from the environment. `app.bootstrap` is
   idempotent, so later deploys leave the account alone.
6. Sign in at `https://<your-service>.onrender.com/admin` and upload your
   photographs.

### What the free tier actually costs you

The service sleeps after 15 minutes without traffic, and the first request
afterwards waits roughly a minute for it to wake. Photographs are served
from the bucket's own hostname rather than through the app, so once a page is
open its images load at full speed regardless.

Neon's compute also suspends after 5 minutes idle, but it resumes in
milliseconds — you will not notice it.

### After attaching a custom domain

Update `BASE_URL` to the real origin (e.g. `https://parthsharma.photo`).
Canonical URLs, OG tags and `sitemap.xml` are built from it, so leaving the
`onrender.com` default will point search engines and link previews at the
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

- **Enquiries are stored, not emailed.** The admin lists them and offers a
  `mailto:` reply. Wiring SMTP or a transactional provider needs credentials
  you'd have to supply.
- **The seeded plates are placeholders,** not photographs.
- **Rate limiting is per-process and in-memory** (sign-in attempts) or
  database-backed per IP (enquiries). Behind multiple workers the sign-in
  throttle is per worker; move it to Redis if that matters.
- **The archive's no-JS "Load more"** re-renders from the top rather than
  appending, capped at 60 per request. With JS it appends properly.
- **Counts differ from the mockup** (33 frames, not 425) because they are
  computed from real rows rather than hardcoded.
