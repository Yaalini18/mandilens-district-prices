.PHONY: setup test sample backfill
setup:      ## Python 3.12 env (light); add `uv sync --extra spark` for Spark stages
	uv sync
test:       ## lint + unit tests + no-raw-data check
	uv run ruff check . && uv run pytest -q && uv run python scripts/check_repo_hygiene.py
sample:     ## regenerate the synthetic sample (not real data)
	uv run python scripts/make_sample.py
backfill:   ## download real data from CEDA into data/bronze (about 3 hours; resumable)
	uv run python scripts/backfill.py --state-id 33
