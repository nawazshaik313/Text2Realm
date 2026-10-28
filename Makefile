# Daily commands. Run from the project folder.
PY ?= .venv/bin/python
ALEMBIC = $(PY) -m alembic -c backend/alembic.ini

.PHONY: help install migrate api worker dev test health docker-up docker-down

help:
	@echo "make install    install the web app's Python packages into .venv"
	@echo "make migrate    create/upgrade the database"
	@echo "make dev        start API (port 8000) + worker; Ctrl+C stops both"
	@echo "make test       run the tests"
	@echo "make health     check Ollama, model, FFmpeg, Kokoro, database"
	@echo "make docker-up  same stack in Docker (Ollama stays on the Mac)"

install:
	$(PY) -m pip install -r backend/requirements.txt
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example")

migrate:
	$(ALEMBIC) upgrade head

api:
	$(PY) -m uvicorn backend.app.main:app --reload --reload-dir backend --port 8000

worker:
	$(PY) -m backend.worker

dev: migrate
	@echo "API http://localhost:8000/docs  |  health http://localhost:8000/health"
	@$(MAKE) -j2 --no-print-directory api worker

test:
	$(PY) -m pytest

health:
	@curl -fsS http://localhost:8000/health | $(PY) -m json.tool

docker-up:
	docker compose up --build

docker-down:
	docker compose down
