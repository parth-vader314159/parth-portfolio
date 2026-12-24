"""The migrations have to end up at the same tables the models describe."""
from __future__ import annotations

import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, text

from app.config import PROJECT_ROOT
from scripts import deploy_migrate


def alembic(url, *args):
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=PROJECT_ROOT,
        env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True,
    )


def test_a_model_change_without_a_migration_is_caught(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    assert alembic(url, "upgrade", "head").returncode == 0
    check = alembic(url, "check")
    assert check.returncode == 0, check.stdout + check.stderr


def test_moto_expo_is_merged_and_can_be_split_again(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    assert alembic(url, "upgrade", "b7d3f1a90c25").returncode == 0
    engine = create_engine(url)
    with engine.begin() as c:
        for i, (slug, title) in enumerate([("moto-expo", "Moto Expo"), ("moto-expo-arrivals", "Moto Expo Arrivals")], 1):
            c.execute(text("INSERT INTO series (id,slug,title,category,year,position,is_published,created_at,updated_at)"
                           " VALUES (:i,:s,:t,'automobile',2026,:i,1,'2026-01-01','2026-01-01')"), {"i": i, "s": slug, "t": title})
            for n in (1, 2):
                c.execute(text("INSERT INTO photos (slug,title,category,series_id,filename,width,height,placeholder_color,"
                               "is_published,is_featured,position,created_at,updated_at) VALUES (:s,:t,'automobile',:i,'f',1,1,"
                               "'#000',1,0,:p,'2026-01-01','2026-01-01')"),
                          {"s": f"{slug}-{n}", "t": f"{title} {n}", "i": i, "p": i * 10 + n})

    def albums():
        with engine.connect() as c:
            return [tuple(r) for r in c.execute(text(
                "SELECT s.slug, p.title FROM photos p JOIN series s ON s.id = p.series_id ORDER BY p.position"))]

    before = albums()
    assert alembic(url, "upgrade", "head").returncode == 0
    assert albums() == [("moto-expo", f"Moto Expo {n}") for n in (1, 2, 3, 4)]
    assert alembic(url, "downgrade", "b7d3f1a90c25").returncode == 0
    assert albums() == before


def test_the_old_album_address_still_lands(client, db):
    response = client.get("/series/moto-expo-arrivals", follow_redirects=False)
    assert response.status_code == 301 and response.headers["location"].endswith("/series/moto-expo")


@pytest.mark.parametrize("env,code", [(None, 0), ("preview", 0), ("production", 1)])
def test_only_a_production_deploy_touches_the_database(monkeypatch, env, code):
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    if env:
        monkeypatch.setenv("VERCEL_ENV", env)
    monkeypatch.setattr(deploy_migrate.command, "upgrade", lambda *a: pytest.fail("migrated"))
    # The suite runs on SQLite, which a real deploy must refuse to accept.
    assert deploy_migrate.main() == code
