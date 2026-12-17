# MandiLens: a crop-price data pipeline for Tamil Nadu

[![CI](https://github.com/Yaalini18/mandilens-district-prices/actions/workflows/ci.yml/badge.svg)](https://github.com/Yaalini18/mandilens-district-prices/actions/workflows/ci.yml)

Downloads 25 years of district-level mandi (agricultural market) prices, cleans them with Spark and
Delta Lake, checks them daily, forecasts them, and lets you ask questions in plain English.
**The real data is private; everything else is here, plus a synthetic sample you can run in two
minutes.**

```bash
uv sync --extra app && make app        # dashboard on the synthetic sample (random numbers, not real prices)
```

## What it does, in numbers
All figures are from the private run on real data unless marked.

| | |
|---|---|
| Data | 1.53M price rows and 1.22M arrivals rows, 32 districts, 176 crops, 2001 to 30 Oct 2025 |
| Download | 12,528 API requests, 0 failed (resumable, rate-limited) |
| Pipeline (Spark + Delta) | bronze to gold to 13 quality checks in **65.6 s** on 4 cores (78.0 s before tuning) |
| Data repairs found by the checks | a 100x kg-to-quintal unit switch on 8 Jul 2024 (22,543 rows in 1,208 series repaired and marked); unit slips, swapped min/max |
| Forecast (4 weeks ahead, 84 series) | **5.50% error vs 5.65% for the naive baseline**: +2.7% skill, 95% CI +0.6% to +4.6% (modest, and not stable across years; see below) |
| "Ask your data" (free local model, no API cost) | **21/30 correct (70%, 95% CI 52% to 83%)** on a hand-written test, 7B model on real data |
| Tests | 140+, plus a daily scheduled run on the sample and CI on every push |

## Architecture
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
Details: [`docs/architecture.md`](docs/architecture.md). Why no Postgres, dbt or Airflow:
[`docs/decisions/0002`](docs/decisions/0002-delta-gold-duckdb-serving.md).

## The honest results
- **Forecast.** "Next month's price equals this week's price" is a very strong baseline. The model
  beats it by a small margin in the final test year, but did *not* in the earlier validation year
  and one of four test blocks was negative. The result was corrected from +3.5% to +2.7% after a
  bug fix; both are in the write-up. [`docs/results/forecast.md`](docs/results/forecast.md)
- **Ask your data.** A 7B model gets 70% of 30 questions right on the real data (1.5B gets 50%), but
  30 questions is a small test, so the confidence interval is wide. Every model-written query passes
  a SELECT-only guard and a read-only sandbox. [`docs/results/ai.md`](docs/results/ai.md)
- **Spark tuning.** 16% faster, mostly from parsing the JSON once instead of about seven times;
  shuffle partitions, memory and other ideas did not help and are listed.
  [`docs/results/spark-tuning.md`](docs/results/spark-tuning.md)
- **What the data is like.** Reporting jumped 8x in 2024, only 84 series are steady enough to
  forecast, and the source mixes units. Six figures and the full story:
  [`docs/results/data-analysis.md`](docs/results/data-analysis.md); counts:
  [`docs/results/eda.md`](docs/results/eda.md); notes: [`docs/data-source-notes.md`](docs/data-source-notes.md)
- **Mistakes and how they were caught:** [`docs/lessons-learned.md`](docs/lessons-learned.md)

## Try it
```bash
uv sync                          # light: ingestion + tests
uv sync --extra spark --extra ml --extra ai --extra app   # everything except the local LLM
make test                        # lint + tests + "no raw data tracked" check
make pipeline                    # bronze -> silver -> gold -> checks on the synthetic sample (needs Java 17)
make app                         # dashboard at http://localhost:8501
make api                         # JSON API; interactive docs at http://localhost:8000/docs
```
The live "Ask" tab needs a local model server (`uv sync --extra llm`, then see
[`docs/results/ai.md`](docs/results/ai.md)); without one it shows recorded answers.
Hosting and containers: [`docs/deploy.md`](docs/deploy.md).

To use real data, run `make backfill` yourself (about 3 hours, resumable) and point the scripts at
it; see `scripts/run_pipeline.py`, `scripts/build_serving_db.py` and `MANDI_DB` in the app.

## Data and privacy
The raw data is **not** in this repository: [`DATA_NOTICE.md`](DATA_NOTICE.md),
[`docs/decisions/0001`](docs/decisions/0001-raw-data-stays-private.md). A CI check fails if raw data,
Parquet files or anything over 2 MB is ever tracked. The synthetic sample (`sample/`) has defects
planted on purpose so every stage has something to find.

## Layout
```
src/mandi/ingest/     CEDA API client, resumable downloader, bronze manifest
src/mandi/transform/  silver and gold (Spark + Delta)
src/mandi/quality/    13 data-quality checks and alerts
src/mandi/forecast/   weekly features, baselines, walk-forward evaluation
src/mandi/eda/        exploratory analysis functions (price statistics stay private)
src/mandi/ai/         SQL guard, DuckDB engine, prompt, model client, scorer
src/mandi/api/        price service, FastAPI app, settings
app/                  Streamlit dashboard
scripts/              command-line entry points (pipeline, forecast, benchmark, export, ...)
eval/                 30 questions with gold SQL; per-question results on the sample
sample/               synthetic bronze and gold data
docs/                 architecture, decisions, results, lessons learned, data notes
tests/                unit and end-to-end tests
.github/workflows/    CI, daily sample run, manual download and probes
```

## Limitations
- One state (Tamil Nadu), district level, a snapshot ending 30 Oct 2025, not live.
- The forecast covers 84 long-history series and is trained on private data, so it is not served
  in the public app. The gain over the naive baseline is small.
- The AI feature is a small free model: fast enough for a demo, not for production, and sometimes
  wrong. The Streamlit Cloud deploy and the Docker image were written but not run in the
  development environment.
- Orchestration is GitHub Actions plus exit codes, not Airflow.

## About this project
A learning and portfolio project, independent of CEDA, Ashoka University and the Government of India.
It was built with the help of an AI coding assistant (Claude Code); the commit history records this.
