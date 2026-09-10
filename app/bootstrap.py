"""Ensure a first admin account exists.

Safe to run on every deploy: it creates an account only when the table is
empty, and never touches photographs or series (unlike `app.seed`, which
would resurrect content you had deliberately deleted).

    python -m app.bootstrap

Reads ADMIN_EMAIL and ADMIN_PASSWORD from the environment. If either is
missing, or an admin already exists, it exits 0 without doing anything —
so it can sit in a build command permanently.
"""
from __future__ import annotations

import sys

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AdminUser
from app.security import hash_password

MIN_PASSWORD_LENGTH = 10


def main() -> int:
    with SessionLocal() as db:
        existing = db.scalar(select(AdminUser))
        if existing is not None:
            print(f"bootstrap: admin already exists ({existing.email}); nothing to do")
            return 0

        email = (settings.admin_email or "").strip()
        password = settings.admin_password or ""

        if not email or not password:
            print(
                "bootstrap: no admin yet, and ADMIN_EMAIL/ADMIN_PASSWORD are not both "
                "set — skipping. Set them and redeploy to create the first account.",
                file=sys.stderr,
            )
            return 0

        if len(password) < MIN_PASSWORD_LENGTH:
            print(
                f"bootstrap: ADMIN_PASSWORD is shorter than {MIN_PASSWORD_LENGTH} "
                "characters — refusing to create the account.",
                file=sys.stderr,
            )
            return 1

        db.add(AdminUser(email=email, password_hash=hash_password(password)))
        db.commit()
        print(f"bootstrap: created admin {email}")
        print("bootstrap: now clear ADMIN_PASSWORD from the environment.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
