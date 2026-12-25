export PYTHONPATH := src
P := .venv/bin/python
PORT ?= 8643
GOVERNANCE := tests/test_governance.py tests/test_ownership.py tests/test_duplication.py
ROUTES := tests/test_convergence.py tests/test_participation.py \
    tests/test_execution.py::test_an_unentered_history_and_resident_commands_use_the_same_execution
TESTS ?= $(GOVERNANCE) $(ROUTES)
.PHONY: duplication verify-commit install-hooks compliance setup play check-agents lint typecheck focus test build playtest ci reference checkpoint soak replay
setup:
	uv sync --locked --python 3.12
	npm --prefix web ci --no-audit --no-fund
build:
	npm --prefix web run build
play:
	$(P) -m uvicorn living_world.browser.server:create --factory --host 127.0.0.1 --port $(PORT)
check-agents:
	$(P) scripts/check.py
duplication: check-agents
	$(P) scripts/duplication.py
verify-commit: duplication
	@tests=$$($(P) scripts/duplication.py --tests) && \
		$(P) -m pytest -q --runxfail --tb=short tests/test_convergence.py $$tests
install-hooks:
	sh scripts/install-hooks
compliance:
	@status=0; $(P) scripts/check.py --strict || status=1; \
		$(P) scripts/duplication.py || status=1; \
		$(P) -m pytest -q --runxfail --tb=short $(ROUTES) || status=1; exit $$status
lint:
	$(P) -m ruff check src scripts tests
	$(P) -m ruff format --check src scripts tests
typecheck:
	$(P) -m mypy src scripts tests
	npm --prefix web run check
focus:
	$(P) -m pytest -q $(TESTS)
test:
	$(P) -m pytest -q --runxfail --cov=src/living_world --cov=check --cov=ownership --cov=review --cov=duplication \
		--cov=community_branches --cov=community_audit \
		--cov=community_grain --cov=community_losses --cov=community_observations --cov=community_trials \
		--cov-report=term-missing --cov-fail-under=90
	@echo "Consolidated runtime coverage (%)"
	@files=$$($(P) scripts/ownership.py --files) && test -n "$$files" && \
		$(P) -m coverage report --include="$$files" --format=total --precision=2 --fail-under=90
playtest: build
	npm --prefix web test
replay:
	$(P) scripts/replay.py $(ARGS)
soak:
	$(P) scripts/soak.py
ci: check-agents duplication lint typecheck test playtest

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
