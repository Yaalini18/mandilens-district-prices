.PHONY: setup test data backfill
setup:      ## Python 3.12 env (light); add `uv sync --extra spark` for Spark stages
	uv sync
test:       ## lint + unit tests
	uv run ruff check . && uv run pytest -q
data:       ## download the published bronze snapshot (seconds, checksum-verified)
	uv run python scripts/fetch_bronze.py --state-id 33
backfill:   ## re-fetch everything from CEDA (about 3 hours; resumable)
	uv run python scripts/backfill.py --state-id 33
