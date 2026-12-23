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

The app is a real server, so the admin area is online too, and there is no
"publish" step.

## Adding photographs, from now on

**Upload from your own machine, not from the live admin.** Vercel refuses any
upload over 4.5 MB, and most photographs are bigger than that. Your local copy
uses the same database and photo store, so what you add there is live at once.

1. Run `make dev` and open **http://localhost:8000/admin**.
2. Sign in, then upload, arrange, publish or delete.
3. For whole folders at once: `make import FOLDER=path DRY=1` to preview, then
   again without `DRY=1`. Each folder becomes an album.

Editing text, publishing, reordering and reading enquiries all work on the live
admin too: **https://parth-portfolio-xi-six.vercel.app/admin**. Public pages are
kept at Vercel's edge for a minute, so an edit can take that long, and one
refresh, to show.

## The admin login

After eight wrong passwords from one address the form refuses for fifteen
minutes. The count is kept in the database, so it holds across Vercel's
short-lived instances.

**Forgotten the password, or want a new one?** There is no reset email. Run:

```bash
make password
```

It asks for the new password without showing it, changes it on the live
database, and signs every device out.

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

**`/admin` says too many attempts** — wait fifteen minutes, or run
`make password`, which also clears the count.

**A deploy fails on Vercel** — open the deployment's build log in the Vercel
dashboard; a missing environment variable is the usual cause.
