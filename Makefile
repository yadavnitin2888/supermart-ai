# On Windows without make, make.cmd has the same targets: .\make demo
PY := $(if $(filter Windows_NT,$(OS)),.venv/Scripts/python,.venv/bin/python)

.PHONY: db-up db-reset build-vectors backend frontend test eval all demo demo-reset

db-up:
	docker compose up -d --wait

db-reset: db-up
	cd backend && $(PY) ../db/seed.py --reset

build-vectors:
	cd backend && $(PY) -m app.ai.router.build_vectors
	cd backend && $(PY) -m app.ai.agents.db_agent.build_example_vectors

backend:
	cd backend && $(PY) -m uvicorn app.main:app --reload --port 8010

frontend:
	cd frontend && npm run dev

test:
	cd backend && $(PY) -m ruff check --config pyproject.toml . ../db && $(PY) -m pytest -q
	cd frontend && npm run lint && npm run build

eval:
	cd backend && $(PY) -m evals.run_eval
	cd backend && $(PY) -m pytest -q evals/test_billing_then_ask.py

all:
	$(MAKE) db-reset
	$(MAKE) build-vectors
	$(MAKE) test
	$(MAKE) eval

demo: db-up build-vectors demo-reset
	@echo "Now run 'make backend' and 'make frontend' in two terminals and open http://127.0.0.1:5183"

# Seeds with the real date as today. The running app can stay open.
demo-reset:
	cd backend && $(PY) ../db/seed.py --reset --demo
