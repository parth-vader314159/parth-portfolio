# Putting the site online — step by step

Assumes you have never deployed anything. Follow it in order. Nothing here
costs money and none of it asks for a card.

You need three free services, because no single free service does all three
jobs:

| | What it does | Why not something else |
|---|---|---|
| **Cloudinary** | holds your photographs | Render's disk is wiped on every deploy |
| **Neon** | holds the database (titles, series, enquiries) | Render's own free database is **deleted after 30 days** |
| **Render** | runs the website itself | — |

Total time: about 15 minutes, most of it waiting for the first build.

---

## Before you start: open a blank note

You will collect **six values** and paste them all into Render in one go.
Open a blank note (TextEdit, Notes, anything) and keep it beside you.

Four of the six are secrets. **Delete the note when you are finished.**

---

## Step 1 — Cloudinary: get three values

Cloudinary stores the photo files and serves them fast.

1. Go to **https://console.cloudinary.com/app/home/dashboard**
   (sign in if asked).
2. Find **Cloud name** on this page. It is a short identifier for your
   account. Copy it into your note as:
   ```
   CLOUDINARY_CLOUD_NAME = (what you copied)
   ```
3. Now go to **https://console.cloudinary.com/app/settings/api-keys**
   This is the **Settings → API Keys** page.
4. You will see an **API Key** and an **API Secret**. The secret is hidden
   until you click to reveal or copy it. Copy both into your note:
   ```
   CLOUDINARY_API_KEY    = (the API Key)
   CLOUDINARY_API_SECRET = (the API Secret)
   ```

> If the API Keys page is empty, click **Generate New API Key** → in the
> **Create API Key** dialog click **Create**, then copy the new key and secret.

That is Cloudinary done. There is no bucket to make and nothing to set to
public — the app handles all of that.

---

## Step 2 — Neon: get one value

Neon is the database.

1. Go to **https://console.neon.tech** and sign in.
2. If you have no project yet, create one. Accept every default — the
   region and names do not matter. If it asks for a Postgres version, take
   the newest.
3. In the Neon console's top navigation, click the **Connect** button.
   A window opens titled **Connect to your branch**.
4. Make sure the **Connection pooling** toggle is **ON**. It is on by
   default. You can tell it worked because the address contains `-pooler`.
   This matters: the free plan allows very few direct connections.
5. Copy the whole connection string. It looks like this:
   ```
   postgresql://alex:AbC123dEf@ep-cool-darkness-a1b2c3d4-pooler.us-east-2.aws.neon.tech/dbname?sslmode=require&channel_binding=require
   ```
   Paste it into your note as:
   ```
   DATABASE_URL = (the whole string, starting with postgresql://)
   ```

Copy it **exactly**, including the `?sslmode=require...` part on the end.
It contains your database password, which is why this is one of the secrets.

---

## Step 3 — decide your admin login

This is how you will sign in to upload photos. You choose it now; it is not
from any website.

Add to your note:
```
ADMIN_EMAIL    = your email address
ADMIN_PASSWORD = a password you choose
```

**The password must be at least 10 characters.** Shorter and the build will
refuse to create your account. Do not reuse a password from another site.

---

## Step 4 — Render: deploy

Render runs the site. It reads a file called `render.yaml` in the repository,
which already contains all the settings — you only supply the six values.

1. Go to **https://dashboard.render.com** and sign in.
2. Click **New**, then choose **Blueprint**.
3. Render needs to read your GitHub repository. If this is your first time it
   will ask you to connect your GitHub account — approve it. You can limit
   it to just the `parth-portfolio` repository.
4. Find **parth-portfolio** in the list and click **Connect** next to it.
5. A form appears. Give the blueprint any name you like, and leave
   **Branch** as `main` and **Blueprint Path** as `render.yaml`.
6. Render now shows the six values it needs. Paste each one from your note:

   | Field | From |
   |---|---|
   | `DATABASE_URL` | Step 2 |
   | `CLOUDINARY_CLOUD_NAME` | Step 1 |
   | `CLOUDINARY_API_KEY` | Step 1 |
   | `CLOUDINARY_API_SECRET` | Step 1 |
   | `ADMIN_EMAIL` | Step 3 |
   | `ADMIN_PASSWORD` | Step 3 |

   Leave anything beginning with `S3_` **empty**. Those are for an
   alternative storage provider the site is not using.

7. Click **Deploy Blueprint**.

Everything else — the secret signing key, your contact details, secure
cookies — is already set in `render.yaml`. You do not need to touch it.

---

## Step 5 — wait, then check

The first build takes about **3 to 5 minutes**. It installs the code, builds
the database tables, and creates your admin account.

Watch it on the **Deploys** page of your new service. When it finishes you
will see a URL like:

```
https://parth-portfolio.onrender.com
```

Open it. You should see the phone, and scrolling should unlock it into your
gallery.

**If the name was taken** and Render gave you a different URL, tell me and I
will update one setting (`BASE_URL`) — it is used for search-engine links.

---

## Step 6 — remove the admin password

Your account now exists in the database, so Render no longer needs the
password sitting in its settings.

1. Open your service → click **Environment** in the left pane.
2. Under **Environment Variables**, click **Edit** if it is shown.
3. Delete the `ADMIN_PASSWORD` row.
4. Save with **Save only** — no need to rebuild.

Then delete your note.

---

## Step 7 — upload your photographs

1. Go to `https://your-site.onrender.com/admin/login`
2. Sign in with the email and password from Step 3.
3. Upload your photos and arrange them into series.

Each upload is resized into several sizes and sent to Cloudinary. The
originals stay there too, so nothing is lost on a redeploy.

---

## Things that are normal, not broken

**The site takes about a minute to load the first time each day.** Render
shuts a free service down after 15 minutes with no visitors and starts it
again on the next request. Your photographs are *not* affected — they come
straight from Cloudinary's network, so once a page opens its images are
instant. The free plan gives 750 hours a month, and sleeping time does not
count.

**Do not create a Render Postgres database.** Render offers one free, but it
is deleted 30 days after creation. That is the whole reason Neon is in this
guide.

---

## If something goes wrong

Open the **Deploys** page and click the failed deploy to read the log, or the
**Logs** page for errors once it is running. Then send me what it says.

Likely causes, in order:

- **`ADMIN_PASSWORD` is shorter than 10 characters** — the log says exactly
  this. Change it and redeploy.
- **The `DATABASE_URL` is wrong or truncated** — copy it again from Neon,
  whole, including everything after the `?`.
- **Images do not appear after uploading** — one of the three Cloudinary
  values is wrong. The secret is the easiest to copy incompletely.
