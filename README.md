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

## Deploying to Render

`render.yaml` is a Blueprint that creates the web service and a Postgres
database together.

### One-time setup

1. Push this repo to GitHub.
2. Render dashboard → **New → Blueprint** → pick the repo → **Apply**.
   This creates `parth-portfolio` (web) and `parth-portfolio-db` (Postgres),
   wires `DATABASE_URL`, and generates `SECRET_KEY`.
3. The first build runs `alembic upgrade head`, so the schema is created
   automatically. It also runs `python -m app.bootstrap`, which does nothing
   yet because no admin credentials are set.
4. To create your admin login: service → **Environment** → set
   `ADMIN_EMAIL` and `ADMIN_PASSWORD` (10+ characters) → **Save**, which
   triggers a redeploy. The build log will print `bootstrap: created admin …`.
5. **Delete `ADMIN_PASSWORD`** from the environment. `app.bootstrap` is
   idempotent, so later deploys leave the account alone.
6. Sign in at `https://<your-service>.onrender.com/admin` and upload your work.

### After attaching a custom domain

Update `BASE_URL` to the real origin (e.g. `https://parthsharma.photo`).
Canonical URLs, OG tags and `sitemap.xml` are built from it, so leaving the
`onrender.com` default will point search engines and link previews at the
wrong host.

### Uploads and the free tier — read this

Render's filesystem is ephemeral. `render.yaml` declares a 5 GB **disk**
mounted at `/app/media` so photographs survive deploys.

- **Disks are a paid feature** and pin the service to a single instance.
- **On the free tier, delete the `disk:` block.** The site runs fine, but
  every photograph uploaded through `/admin` is lost on the next deploy,
  restart, or spin-down.
- To scale beyond one instance, move media to S3 or Cloudflare R2 and adapt
  `app/services/images.py` — it is the only module that touches the
  filesystem, so that is the one place to change.

Also note the free tier **spins down after inactivity**; the first request
afterwards takes ~30–60 seconds.

### Postgres URL format

Render hands out `postgres://…`, which SQLAlchemy 2.0 rejects. `app/config.py`
rewrites it to `postgresql+psycopg://…` automatically — you can paste the
connection string as-is.

### Seeding placeholder content in production

Not recommended: `python -m app.seed` would add 33 synthetic plates to your
live site. Upload real photographs through `/admin` instead. If you do want
the five series scaffolded without images, run `python -m app.seed --no-photos`
from the Render Shell (paid plans only).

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
