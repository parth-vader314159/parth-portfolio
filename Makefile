.PHONY: install dev seed test migrate migration build lint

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

migration:
	./.venv/bin/alembic revision --autogenerate -m "$(m)"

build:
	docker build -t parth-portfolio .
