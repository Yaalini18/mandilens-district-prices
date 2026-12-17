.PHONY: setup test sample backfill pipeline app api
setup:      ## Python 3.12 env (light); add `uv sync --extra spark` for Spark stages
	uv sync
test:       ## lint + unit tests + no-raw-data check
	uv run ruff check . && uv run pytest -q && uv run python scripts/check_repo_hygiene.py
sample:     ## regenerate the synthetic sample (not real data)
	uv run python scripts/make_sample.py
backfill:   ## download real data from CEDA into data/bronze (about 3 hours; resumable)
	uv run python scripts/backfill.py --state-id 33
pipeline:   ## run bronze -> silver -> gold -> checks on the synthetic sample
	uv run python scripts/run_pipeline.py --bronze sample/bronze --work /tmp/mandilens-lake \
	  --as-of 2025-10-30 --accept bronze_failed_series
app:        ## dashboard on the synthetic sample (needs: uv sync --extra app)
	uv run streamlit run app/streamlit_app.py
api:        ## JSON API on the synthetic sample; docs at http://localhost:8000/docs
	uv run uvicorn --factory mandi.api.app:app_from_env
