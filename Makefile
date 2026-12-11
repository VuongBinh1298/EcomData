SHELL := /bin/bash
UV := $(HOME)/.local/bin/uv
NODE := export NVM_DIR="$(HOME)/.nvm"; . "$$NVM_DIR/nvm.sh";

.PHONY: up down backend frontend test dev logs psql reset

up:        ## start Postgres + Redis
	docker compose up -d --wait

down:
	docker compose down

backend:   ## API + scheduler (sync every SYNC_INTERVAL_MIN)
	cd backend && $(UV) run uvicorn app.main:app --host 0.0.0.0 --port 8000

frontend:
	cd frontend && $(NODE) npm run dev -- --host

dev: up    ## everything (Ctrl+C stops backend+frontend)
	trap 'kill 0' INT; $(MAKE) backend & $(MAKE) frontend & wait

test:
	cd backend && $(UV) run pytest -q

psql:
	docker compose exec db psql -U sales -d sales

reset:     ## wipe database (re-sync from scratch)
	docker compose down -v
