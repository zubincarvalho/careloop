# CareLoop developer commands. See README.md.
SHELL := /bin/bash
BACKEND := cd backend &&
UV := uv run --project backend
BACKEND_PORT ?= 8010
FRONTEND_PORT ?= 3010
SOAP_PORT ?= 8020
# The soapnote service lives in a separate repo; CareLoop only talks to it over HTTP.
SOAPNOTE_DIR ?= $(HOME)/soapnotegenerator
export NEXT_PUBLIC_API_URL ?= http://localhost:$(BACKEND_PORT)
export FRONTEND_URL ?= http://localhost:$(FRONTEND_PORT)
export SOAPNOTE_URL ?= http://localhost:$(SOAP_PORT)

.PHONY: setup dev soapnote backend frontend health seed test eval eval-transcripts lint phi-scan \
	e2e e2e-visit screenshots writeup soap-record

setup:
	$(BACKEND) uv sync
	cd frontend && npm install && npx playwright install chromium
	git config core.hooksPath .githooks

# soapnote on :8020, API on :8010, app on :3010, then a /health check of each.
# If soapnote can't start, the API falls back to saved responses and says so in the trace.
dev:
	@trap 'kill 0' EXIT; \
	$(MAKE) soapnote & \
	SOAP_MODE=$${SOAP_MODE:-real} $(MAKE) backend & \
	$(MAKE) frontend & \
	$(MAKE) health; \
	wait

soapnote:
	@if [ -f "$(SOAPNOTE_DIR)/service/app.py" ]; then \
		cd "$(SOAPNOTE_DIR)" && $(MAKE) serve SERVICE_PORT=$(SOAP_PORT); \
	else echo "soapnote service not found at $(SOAPNOTE_DIR); using saved responses"; fi

# Waits up to 3 minutes; FLAN-T5 takes a while to load.
health:
	@for name in "soapnote http://localhost:$(SOAP_PORT)/health" \
		"api http://localhost:$(BACKEND_PORT)/health" "app http://localhost:$(FRONTEND_PORT)"; do \
		set -- $$name; ok=""; \
		for i in $$(seq 1 90); do \
			body=$$(curl -sf "$$2" 2>/dev/null) && { [ "$$1" != soapnote ] || echo "$$body" | grep -q '"ok":true'; } && { ok=1; break; }; sleep 2; \
		done; \
		if [ -n "$$ok" ]; then echo "health: $$1 ok at $$2"; else echo "health: $$1 NOT responding at $$2"; fi; \
	done; \
	echo "health: open http://localhost:$(FRONTEND_PORT)/visits/new"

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

# Visit agent on fixtures/transcripts/. LLM_MODE and SOAP_MODE from env, both default mock.
eval-transcripts:
	$(UV) python evals/run_transcript_eval.py

# Re-record fixtures/soap_responses/ from a running soapnote service.
soap-record:
	$(UV) python scripts/record_soap_responses.py

lint:
	$(BACKEND) uv run ruff check . ../evals ../scripts
	cd frontend && npm run lint

phi-scan:
	$(UV) python scripts/phi_scan.py

e2e:
	cd frontend && npx playwright test e2e/demo_flow.spec.ts

e2e-visit:
	cd frontend && npx playwright test e2e/visit_flow.spec.ts

screenshots:
	cd frontend && npx playwright test e2e/screenshots.spec.ts

# Render BACKLOG.md into the writeup, then compile it. Uses pdflatex if installed, else tectonic.
writeup:
	python3 scripts/build_backlog.py
	cd docs/writeups && if command -v pdflatex >/dev/null; then pdflatex -interaction=nonstopmode alpha_release.tex >/dev/null && pdflatex -interaction=nonstopmode alpha_release.tex >/dev/null; else tectonic -X compile alpha_release.tex; fi
