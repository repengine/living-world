export PYTHONPATH := src
P := .venv/bin/python
PORT ?= 8643
TESTS ?= tests/test_governance.py
.PHONY: setup play check-agents lint typecheck focus test build playtest ci reference checkpoint soak replay
setup:
	uv sync --locked --python 3.12
	npm --prefix web ci --no-audit --no-fund
build:
	npm --prefix web run build
play:
	$(P) -m uvicorn living_world.browser.server:create --factory --host 127.0.0.1 --port $(PORT)
check-agents:
	$(P) scripts/check.py
lint:
	$(P) -m ruff check src scripts tests
	$(P) -m ruff format --check src scripts tests
typecheck:
	$(P) -m mypy src scripts tests
	npm --prefix web run check
focus:
	$(P) -m pytest -q $(TESTS)
test:
	$(P) -m pytest -q --cov=src/living_world --cov=check --cov=community_branches --cov=community_audit \
		--cov=community_grain --cov=community_losses --cov=community_observations --cov=community_trials \
		--cov-report=term-missing --cov-fail-under=90
	@echo "Consolidated runtime coverage (%)"
	$(P) -m coverage report --include='src/living_world/*/*,src/living_world/mechanics.py' \
		--omit='src/living_world/societies/*' --format=total --precision=2 --fail-under=90
playtest: build
	npm --prefix web test
replay:
	$(P) scripts/replay.py $(ARGS)
soak:
	$(P) scripts/soak.py
ci: check-agents lint typecheck test playtest

# Keep the old browser and Store exercises available during transfer.
reference: build soak
	npm --prefix web run test:reference
checkpoint: ci reference

.PHONY: society
society:
	@$(P) -m living_world.societies $(ARGS)

.PHONY: living
living:
	@$(P) -m living_world.societies.living $(ARGS)

.PHONY: region
region:
	@$(P) -m living_world.societies.region $(ARGS)

.PHONY: life
life:
	@$(P) -m living_world.societies.life $(ARGS)

.PHONY: community
community:
	@$(P) -m living_world.research $(ARGS)
