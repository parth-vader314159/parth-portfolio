"""Change the admin password: `python -m app.set_password`.

There is no reset email, so this is the way back in. It asks for the password
without showing it, and writes to whichever database DATABASE_URL names. Every
session opened with the old password stops working.
"""
from __future__ import annotations

import sys
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bootstrap import MIN_PASSWORD_LENGTH
from app.db import SessionLocal
from app.models import AdminUser, LoginAttempt
from app.security import hash_password


def set_password(db: Session, user: AdminUser, password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    user.password_hash = hash_password(password)
    # Someone locked out by their own guesses should not have to wait as well.
    db.query(LoginAttempt).delete(synchronize_session=False)
    db.commit()


def main() -> int:
    with SessionLocal() as db:
        users = db.scalars(select(AdminUser).order_by(AdminUser.id)).all()
        if not users:
            print("No admin account yet. Create one with app.bootstrap.", file=sys.stderr)
            return 1
        user = users[0]
        if len(users) > 1:
            wanted = input("Which admin email? ").strip().lower()
            user = next((u for u in users if u.email.lower() == wanted), None)
            if user is None:
                print("No admin with that email.", file=sys.stderr)
                return 1
        print(f"New password for {user.email}")
        first = getpass("Password: ")
        if first != getpass("Again: "):
            print("Those did not match. Nothing was changed.", file=sys.stderr)
            return 1
        try:
            set_password(db, user, first)
        except ValueError as exc:
            print(f"{exc} Nothing was changed.", file=sys.stderr)
            return 1
    print("Password changed. Every device has been signed out.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
