# CareLoop developer commands. See README.md.
SHELL := /bin/bash
BACKEND := cd backend &&
UV := uv run --project backend
BACKEND_PORT ?= 8000
FRONTEND_PORT ?= 3000
export NEXT_PUBLIC_API_URL ?= http://localhost:$(BACKEND_PORT)

.PHONY: setup dev backend frontend seed test eval lint phi-scan e2e screenshots writeup

setup:
	$(BACKEND) uv sync
	cd frontend && npm install && npx playwright install chromium
	git config core.hooksPath .githooks

dev:
	@trap 'kill 0' EXIT; \
	$(MAKE) backend & \
	$(MAKE) frontend & \
	wait

backend:
	$(BACKEND) uv run uvicorn app.main:app --reload --port $(BACKEND_PORT)

frontend:
	cd frontend && npm run dev -- --port $(FRONTEND_PORT)

seed:
	$(BACKEND) LLM_MODE=mock uv run python ../scripts/seed.py

test:
	$(BACKEND) LLM_MODE=mock uv run pytest -q

eval:
	$(UV) python evals/run_eval.py

lint:
	$(BACKEND) uv run ruff check . ../evals ../scripts
	cd frontend && npm run lint

phi-scan:
	$(UV) python scripts/phi_scan.py

e2e:
	cd frontend && npx playwright test e2e/demo_flow.spec.ts

screenshots:
	cd frontend && npx playwright test e2e/screenshots.spec.ts

# Render BACKLOG.md into the writeup, then compile it. Uses pdflatex if installed, else tectonic.
writeup:
	python3 scripts/build_backlog.py
	cd docs/writeups && if command -v pdflatex >/dev/null; then pdflatex -interaction=nonstopmode alpha_release.tex >/dev/null && pdflatex -interaction=nonstopmode alpha_release.tex >/dev/null; else tectonic -X compile alpha_release.tex; fi
