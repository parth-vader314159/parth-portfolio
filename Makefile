.PHONY: password install dev seed reseed test migrate migration build static publish import backup sandbox sandbox-new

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

# Copy the live database into backups/. Reads only.
backup:
	.venv/bin/python -m scripts.backup

# The site on http://localhost:8002, working on a private copy of the live
# database. Nothing done there reaches the real site: it has no key to the
# photo store or the mailbox. New migrations are tried on the copy first.
SANDBOX = env DATABASE_URL=sqlite:///./sandbox.db CLOUDINARY_API_KEY=off CLOUDINARY_API_SECRET=off MAIL_USERNAME= MAIL_PASSWORD=
sandbox:
	@test -f sandbox.db || .venv/bin/python -m scripts.backup sandbox.db
	$(SANDBOX) .venv/bin/alembic upgrade head
	$(SANDBOX) .venv/bin/uvicorn app.main:app --reload --port 8002

# The same, starting again from a fresh copy.
sandbox-new:
	rm -f sandbox.db
	@$(MAKE) sandbox
