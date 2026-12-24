"""Copy the whole database into one file on this computer: `make backup`.

    python -m scripts.backup              # backups/site-<date>-<time>.db
    python -m scripts.backup sandbox.db   # somewhere else

It only reads from the database that .env points at. The copy is SQLite, with
the tables exactly as they stand there, so it can be opened by any SQLite
viewer or by the site itself (see `make sandbox`). It holds enquiries and the
admin's password hash: keep it off GitHub, as .gitignore does.

Photographs are not in it. They are on Cloudinary, and in your own folders.
"""
from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import MetaData, create_engine, select

from app.config import PROJECT_ROOT, settings


def copy(source: str, target: Path) -> dict[str, int]:
    """Every table and row in `source`, into a new SQLite file."""
    if target.exists():
        raise FileExistsError(f"{target} is already there; nothing was written.")
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_name(target.name + ".part")
    unfinished.unlink(missing_ok=True)

    tables = MetaData()
    counts = {}
    old, new = create_engine(source), create_engine(f"sqlite:///{unfinished}")
    with old.connect() as reading, new.begin() as writing:
        # Read off the database, not the models: they may already be ahead.
        tables.reflect(reading)
        for table in tables.tables.values():
            for column in table.columns:
                column.server_default = None  # Postgres's own, unknown to SQLite
        tables.create_all(writing)
        for table in tables.sorted_tables:
            rows = [dict(r._mapping) for r in reading.execute(select(table))]
            if rows:
                writing.execute(table.insert(), rows)
            counts[table.name] = len(rows)
    old.dispose()
    new.dispose()
    unfinished.rename(target)
    return counts


def main() -> int:
    name = f"backups/site-{datetime.now():%Y-%m-%d-%H%M%S}.db"
    target = PROJECT_ROOT / (sys.argv[1] if len(sys.argv) > 1 else name)
    try:
        counts = copy(settings.database_url, target)
    except FileExistsError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Saved {target.relative_to(PROJECT_ROOT) if target.is_relative_to(PROJECT_ROOT) else target}")
    for table, n in sorted(counts.items()):
        print(f"  {n:>5}  {table}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
