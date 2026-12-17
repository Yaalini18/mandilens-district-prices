# Architecture

```mermaid
flowchart LR
  A["CEDA Agmarknet API"] -->|"resumable downloader"| B[("Bronze: raw JSON + manifest (PRIVATE)")]
  B -->|"Spark: parse, type, de-duplicate, names, unit repair, flags"| C[("Silver: Delta")]
  C -->|"join prices and arrivals, aggregate"| D[("Gold: Delta")]
  C --> Q{{"13 quality checks"}}
  D --> Q
  Q -->|"on failure"| AL["Alert: console / Telegram"]
  D -->|"weekly export"| F["Forecast: LightGBM vs baselines"]
  D -->|"build_serving_db"| S[("DuckDB serving file")]
  S --> API["FastAPI"]
  S --> UI["Streamlit dashboard"]
  S --> ASK["Ask: local LLM, SQL guard, read-only DuckDB"]
```

## Layers

| Layer | Holds | Built by | Notes |
|---|---|---|---|
| Source | CEDA Agmarknet chart API (prices and arrivals per district, crop, day) | `src/mandi/ingest` | Snapshot ending 30 Oct 2025, district level |
| Bronze | Raw JSON lines + a manifest of every request | `scripts/backfill.py` | **Private.** Resumable, rate-limited, circuit breaker |
| Silver | One typed, de-duplicated, consistently named row per day, problems flagged | `src/mandi/transform/silver.py` | Delta, partitioned by year |
| Gold | Daily fact, weekly and monthly aggregates, two dimension tables | `src/mandi/transform/gold.py` | Delta |
| Checks | 13 data-quality checks, JSON report, alert text | `src/mandi/quality` | Non-zero exit on an error-level failure |
| Forecast | 4-week-ahead price forecast, walk-forward evaluation | `src/mandi/forecast` | Trained on private data only |
| Serving | One DuckDB file built from gold | `src/mandi/ai/engine.py` | Read-only at query time |
| App | Dashboard, JSON API, "ask your data" | `app/`, `src/mandi/api`, `src/mandi/ai` | Defaults to the synthetic sample |

## The public / private boundary
Public: all code, configuration, docs, a synthetic sample (`sample/bronze` and `sample/gold`),
aggregate results (counts, scores) and per-question results from the sample.
Private: the downloaded bronze data and everything derived from it (silver, gold, the serving
database, charts, per-question results on real data). A CI check fails if raw data, Parquet files or
anything over 2 MB is ever tracked, or if a file under `sample/` would be silently git-ignored.

## How a run flows
1. `scripts/run_pipeline.py` parses the bronze JSON once, builds silver prices and arrivals, builds
   gold, runs the checks and prints an alert if any failed. It writes `run_record.json` with timings
   and the failed check names, and compares row counts with the previous run.
2. `scripts/export_weekly.py` writes the weekly series for the forecaster; `scripts/run_forecast.py`
   runs the walk-forward evaluation.
3. `scripts/build_serving_db.py` copies gold into DuckDB for the app.
4. GitHub Actions runs steps 1 on the synthetic sample every day (`daily.yml`). With real data the
   same command is run locally.

## Security model of "ask your data"
The model writes SQL; it never sees prices. The SQL passes three gates: a sqlglot allow-list guard
(one SELECT, five approved tables, no functions that touch files), a read-only DuckDB connection
with file and network access switched off, and a memory cap plus 10 s timeout. The API adds a
per-client rate limit.

## What is orchestrated how
There is no Airflow. A scheduled GitHub Actions workflow and scripts with meaningful exit codes do
the job for a single pipeline (see `decisions/0002`). Moving to Airflow would mean wrapping the same
scripts in tasks.
