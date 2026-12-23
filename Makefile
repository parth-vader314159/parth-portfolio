.PHONY: password install dev seed test migrate migration build lint

install:
	python3.13 -m venv .venv && ./.venv/bin/pip install -r requirements-dev.txt

dev:
	./.venv/bin/uvicorn app.main:app --reload --port 8000

seed:
	./.venv/bin/python -m app.seed

reseed:
	./.venv/bin/python -m app.seed --reset

test:
	./.venv/bin/python -m pytest -q

migrate:
	./.venv/bin/alembic upgrade head

# Change the admin password on whatever database .env points at.
password:
	./.venv/bin/python -m app.set_password

migration:
	./.venv/bin/alembic revision --autogenerate -m "$(m)"

build:
	docker build -t parth-portfolio .

# Render the public site to ./dist as plain files.
static:
	BASE_URL=$${BASE_URL:-https://parth-vader314159.github.io} .venv/bin/python -m scripts.build_static

# Render it and push it live to GitHub Pages.
publish:
	./scripts/publish.sh

# Import folders of photographs as albums. FOLDER=path, add DRY=1 to preview.
import:
	.venv/bin/python -m scripts.import_photos $(FOLDER) $(if $(DRY),--dry-run,)
