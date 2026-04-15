SHELL := /bin/bash

# Prefer Python 3.10+ for Google client libraries (3.9 triggers google.api_core deprecation warnings).
PYTHON ?= $(shell command -v python3.13 2>/dev/null || command -v python3.12 2>/dev/null || command -v python3.11 2>/dev/null || command -v python3.10 2>/dev/null || command -v python3 2>/dev/null)

.PHONY: setup run check-health upload process test-api

setup:
	@if command -v uv >/dev/null 2>&1; then \
	  echo "Using uv (see .python-version)"; \
	  uv python install --quiet; \
	  uv venv --python-preference only-managed .venv; \
	  uv pip install -r requirements.txt; \
	else \
	  echo "Creating venv with: $(PYTHON)"; \
	  "$(PYTHON)" -m venv .venv; \
	  source .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt; \
	fi
	@if [ ! -f .env.local ]; then cp .env.example .env.local; fi
	@echo "Setup complete. Update .env.local before running."

run:
	source .venv/bin/activate && set -a && source .env.local && set +a && uvicorn main:app --reload

check-health:
	curl -s http://127.0.0.1:8000/health

upload:
	@if [ -z "$(FILE)" ]; then echo "Usage: make upload FILE=/absolute/path/to/receipt.jpg"; exit 1; fi
	curl -s -X POST -F "file=@$(FILE)" http://127.0.0.1:8000/upload

process:
	@if [ -z "$(FILE_ID)" ]; then echo "Usage: make process FILE_ID=<uuid> FIELDS='[\"date\",\"total\",\"items\"]'"; exit 1; fi
	@FIELDS_JSON=$${FIELDS:-'["date","total","items"]'}; \
	curl -s -X POST http://127.0.0.1:8000/process \
	  -H "Content-Type: application/json" \
	  -d "{\"file_id\":\"$(FILE_ID)\",\"required_fields\":$${FIELDS_JSON}}"

test-api:
	@echo "Health:"
	@curl -s http://127.0.0.1:8000/health && echo
	@echo "Unknown file_id should return 404:"
	@curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8000/process \
	  -H "Content-Type: application/json" \
	  -d '{"file_id":"missing-id","required_fields":["date"]}'
