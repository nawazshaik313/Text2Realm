# Daily commands. Run from the project folder.
PY ?= .venv/bin/python
ALEMBIC = $(PY) -m alembic -c backend/alembic.ini

.PHONY: help install migrate api worker web dev test lint format health docker-up docker-down

help:
	@echo "make install    Python packages into .venv + frontend packages; creates .env files"
	@echo "make dev        database migrations, then API :8000 + worker + website :3000 (Ctrl+C stops all)"
	@echo "make test       backend tests (pytest) + frontend type check"
	@echo "make lint       ruff + black --check (backend), eslint + prettier --check (frontend)"
	@echo "make format     black + ruff --fix + prettier --write"
	@echo "make health     check Ollama, model, FFmpeg, Kokoro, database"
	@echo "make docker-up  the same stack in Docker (Ollama stays on the Mac)"

install:
	$(PY) -m pip install -r backend/requirements.txt -r backend/requirements-dev.txt
	cd frontend && npm ci
	@test -f .env || (cp .env.example .env && echo "created .env from .env.example")
	@test -f frontend/.env.local || (cp frontend/.env.example frontend/.env.local && echo "created frontend/.env.local")

migrate:
	$(ALEMBIC) upgrade head

api:
	$(PY) -m uvicorn backend.app.main:app --reload --reload-dir backend --port 8000

worker:
	$(PY) -m backend.worker

web:
	cd frontend && npm run dev -- --port 3000

dev: migrate
	@echo "Website http://localhost:3000  |  API http://localhost:8000/docs  |  health http://localhost:8000/health"
	@$(MAKE) -j3 --no-print-directory api worker web

test:
	$(PY) -m pytest
	cd frontend && npm run -s typecheck

lint:
	$(PY) -m ruff check backend
	$(PY) -m black --check backend
	cd frontend && npm run -s lint && npm run -s format:check

format:
	$(PY) -m black backend
	$(PY) -m ruff check backend --fix
	cd frontend && npm run -s format

health:
	@curl -fsS http://localhost:8000/health | $(PY) -m json.tool

docker-up:
	docker compose up --build

docker-down:
	docker compose down
