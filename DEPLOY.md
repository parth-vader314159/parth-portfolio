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

Push to `main` on GitHub and Vercel redeploys automatically.

**Database changes go with it.** Alembic keeps the tables in step with the
code: each change is a small numbered file in `alembic/versions/`, and the
database remembers the last one it has had.

1. Change `app/models.py`.
2. `make migration m="what changed"` writes the file. Read it through.
3. Push. The Vercel build applies it before visitors reach the new code
   (`scripts/deploy_migrate.py`, called from `vercel.json`). If it fails, the
   build stops and the site that is already up stays up.

Forgetting step 2 fails a test. `make migrate` applies them by hand if you ever
need to; your `.env` points at the live database, so that is live too.

**Creating the first admin** is still done once, with `python -m app.bootstrap`,
as above.

## Email about enquiries

When somebody uses the contact form you get an email, and they get a
confirmation. It is sent from your own Gmail, which is free and needs no card.
Until it is set up, enquiries are still saved and shown in `/admin`.

1. Turn on 2-Step Verification for the Google account, if it is off.
2. Make an app password at **https://myaccount.google.com/apppasswords**. It is
   sixteen letters, and works only for this.
3. In Vercel: **Settings → Environment Variables**, add for Production:
   - `MAIL_USERNAME`: the Gmail address
   - `MAIL_PASSWORD`: the sixteen letters
   - `NOTIFY_EMAIL`: only if notices should go somewhere other than
     `CONTACT_EMAIL`
4. Redeploy (Deployments → ⋯ → Redeploy), so the new values are picked up.

Replying to a notice replies to the person who wrote. An address is sent at
most two confirmations a day, and mail stops after 150 enquiries in a day, so
the form cannot be used to pester anyone. Changing the Google account's
password cancels app passwords: make a new one and repeat step 3.

Environment variables live in the Vercel project settings (and, for local
runs, in `.env`). The template with every variable explained is
`.env.example`; the production values are in `vercel-env.txt`. **Both `.env`
and `vercel-env.txt` are gitignored and must never be committed** — they hold
the database URL, the Cloudinary secret and the session key.

## A warning about local runs

Your local `.env` points `DATABASE_URL` at the **live** Neon database and sets
the live Cloudinary account. So `make dev` on your machine shows, and edits,
the real site's data — deleting a photo locally deletes it from the live site.
To experiment safely, run `make sandbox`: the same site on port 8002, with a
private copy of the data and no key to the photo store or the mailbox.

`make backup` saves the live database to `backups/`.

## If something goes wrong

**A photograph does not appear** — check it is published, not a draft, in the
admin, and give the edge cache a minute.

**`/admin` says too many attempts** — wait fifteen minutes, or run
`make password`, which also clears the count.

**A deploy fails on Vercel** — open the deployment's build log in the Vercel
dashboard; a missing environment variable is the usual cause.
