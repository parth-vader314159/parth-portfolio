# Putting the site online — step by step

Assumes you have never deployed anything. Nothing here costs money, and
nothing asks for a card. You need **no new accounts at all** — just the
GitHub one you already have.

## Why it works this way

Every free host that *runs a server* in 2026 wants a card on file. Render,
Cloudflare R2, Backblaze B2 and Hugging Face all asked for one. What is still
given away free is **serving files**.

So the site is rendered into files on your machine and published as files.
Visitors see exactly the same thing. You get two bonuses: it never sleeps —
no slow first visit — and it is served from a global CDN.

What changes for you: adding photographs becomes *run the site locally,
upload as usual, publish*. That is one extra command.

---

## One-time setup

### 1. Make the repository that holds the published site

GitHub serves a repository named exactly `<your-username>.github.io` at
`https://<your-username>.github.io`. That is the whole trick.

1. Go to **https://github.com/new**
2. **Repository name**: `parth-vader314159.github.io`
   — spelled exactly like that, matching your username.
3. Choose **Public**. (Pages needs public on a free account.)
4. Do **not** tick "Add a README".
5. Click **Create repository**.

That is it. Nothing to configure, no settings to change.

### 2. Publish

Back here, run:

```bash
make publish
```

It renders every page, copies your photographs in, and pushes the result.
The first run prints `(no published repository yet — creating the first
commit)`, which is expected.

### 3. Look at it

Give it a minute or two the first time, then open:

**https://parth-vader314159.github.io**

---

## Adding photographs, from now on

Three steps, and only the last one is new:

```bash
make dev
```

Open `http://localhost:8000/admin`, sign in, upload and arrange exactly as
you do now. Stop the server when you are done, then:

```bash
make publish
```

The live site matches within a minute. Deletions travel too — remove a
photograph locally and it disappears from the published site.

---

## What you do not need

- **No Render account.** It wanted a card.
- **No Neon database.** The database runs on your machine only.
- **No Cloudinary.** Your photographs ship with the site. They currently
  weigh 6.5 MB and GitHub allows about 1 GB, so there is room for roughly a
  hundred times what you have now. If you ever pass that, set the
  `CLOUDINARY_*` variables and the build will serve them from there instead,
  with no other change.

---

## Things worth knowing

**The enquiry form opens the visitor's email app.** With no server there is
nothing to receive a submission, so pressing Send fills in a message to you,
already addressed, with their name, email, shoot type and brief in the body.
They press send in their own mail app and it arrives as an ordinary email.
Your email, phone and Instagram are still shown on the page as before.

**Your admin area is not published.** It only ever runs on your machine,
which means nobody can reach it and there is no password to leak.

**Preview before you publish.** `make static` renders to `./dist` without
pushing anything, so you can look first.

---

## If something goes wrong

**`make publish` says permission denied** — GitHub is not letting you push.
Check the repository name matches your username exactly.

**The site shows a 404 for a minute or two** — normal on the first publish
while GitHub builds it. If it lasts more than five minutes, open the
repository's **Settings → Pages** and check it says the site is live.

**A photograph does not appear** — make sure it is published, not a draft, in
the admin area, then run `make publish` again.
