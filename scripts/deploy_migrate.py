"""Bring the live database up to date as part of a deploy.

Vercel runs this (see buildCommand in vercel.json) after installing the
libraries and before switching visitors to the new code. If a migration fails
the build fails with it, and the site that is already up stays up.

Preview builds are left alone: they may be given the same database address,
and trying out a branch must not change the real site's tables.
"""
from __future__ import annotations

import os
import sys

from alembic import command
from alembic.config import Config

from app.config import PROJECT_ROOT, settings


def main() -> int:
    if os.environ.get("VERCEL_ENV") != "production":
        print("Not a production deploy: the database is left as it is.")
        return 0
    if settings.database_url.startswith("sqlite"):
        # Migrating a scratch file would pass, and prove nothing.
        print("DATABASE_URL is not set for this build.", file=sys.stderr)
        return 1
    command.upgrade(Config(PROJECT_ROOT / "alembic.ini"), "head")
    print("The database is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
