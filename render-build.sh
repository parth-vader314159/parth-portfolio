#!/usr/bin/env bash
# Render build step. Runs on every deploy; every line below is idempotent.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

# Bring the schema up to date. A no-op when already current.
alembic upgrade head

# Create the first admin account if the table is empty and ADMIN_EMAIL /
# ADMIN_PASSWORD are set. Does nothing once an admin exists.
python -m app.bootstrap
