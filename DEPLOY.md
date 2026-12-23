# Putting the site online — step by step

The site is already live at **https://parth-portfolio-xi-six.vercel.app**.
This is how it is put online and how you add photographs to it. Nothing here
costs money or asks for a card.

## How it is hosted

Three free services, each doing the one thing it gives away:

| Piece | Service | What it holds |
| --- | --- | --- |
| The app (pages + admin) | **Vercel** (Hobby) | the FastAPI server, run on demand |
| The database | **Neon** Postgres | albums, photos, enquiries, admin login |
| The photographs | **Cloudinary** | the image files and their CDN |

The app is a real server, so — unlike the old GitHub Pages idea — the admin
area is online too. You add photographs through it from any browser; there is
no "publish" step and nothing to run on your own machine for day-to-day use.

## Adding photographs, from now on

1. Go to **https://parth-portfolio-xi-six.vercel.app/admin** and sign in.
2. Upload, arrange, publish/feature, or delete — exactly as before.
3. The change is live within about a minute. (Public pages are cached at
   Vercel's edge for a minute for speed, so a just-made edit can take one
   refresh to show.)

Uploads go straight to Cloudinary and the row is written to Neon, so the
change is permanent the moment the upload succeeds.

## The admin login

The admin is protected by an Argon2-hashed password and a signed, httpOnly
session cookie. After eight wrong passwords from one address the form refuses
for fifteen minutes (that count is kept in Neon, so it holds even though Vercel
runs the app as short-lived serverless instances).

If you ever forget the password, there is no email reset — set a new one by
running the bootstrap against the live database from your machine, whose
`.env` already points at Neon:

```bash
ADMIN_EMAIL=you@example.com ADMIN_PASSWORD='a long new passphrase' python -m app.bootstrap
```

Bootstrap only creates the account when none exists; to change an existing
password, update the `admin_users` row (or delete it first, then run the
command above).

## Changing the code

Push to `main` on GitHub and Vercel redeploys automatically. Two things the
Vercel build does **not** do, because it never touches the database:

- **Database migrations.** After adding an Alembic migration, apply it to
  Neon yourself: `alembic upgrade head` (your `.env` points at Neon). This is
  how the `login_attempts` table was added.
- **Creating the first admin.** Done once with `python -m app.bootstrap`, as
  above.

Environment variables live in the Vercel project settings (and, for local
runs, in `.env`). The template with every variable explained is
`.env.example`; the production values are in `vercel-env.txt`. **Both `.env`
and `vercel-env.txt` are gitignored and must never be committed** — they hold
the database URL, the Cloudinary secret and the session key.

## A warning about local runs

Your local `.env` points `DATABASE_URL` at the **live** Neon database and sets
the live Cloudinary account. So `make dev` on your machine shows, and edits,
the real site's data — deleting a photo locally deletes it from the live site.
To experiment safely, point `DATABASE_URL` at a local SQLite file
(`sqlite:///./portfolio.db`) and clear the `CLOUDINARY_*` variables first.

## If something goes wrong

**A photograph does not appear** — check it is published, not a draft, in the
admin, and give the edge cache a minute.

**`/admin` says too many attempts** — wait fifteen minutes, or clear the
`login_attempts` rows for your IP in Neon.

**A deploy fails on Vercel** — open the deployment's build log in the Vercel
dashboard; a missing environment variable is the usual cause.
