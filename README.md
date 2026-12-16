# MandiLens: district-level mandi price pipeline

Data pipeline, analysis and forecasting for daily agricultural prices across India.

**Status:** work in progress. Currently done: project skeleton, pinned environment
(Python 3.12, PySpark 3.5 + Delta Lake), and a rate-limited API client.

## Problem
Farmers, vendors and buyers cannot easily see how the price of the same crop differs
across regions and changes over time.

## Data source
CEDA Agri-Market Data (Ashoka University), built on data from the Directorate of Marketing &
Inspection (DMI), Ministry of Agriculture and Farmers Welfare, Government of India.
Source: https://agmarknet.ceda.ashoka.edu.in

Findings so far (see `docs/data-source-notes.md`):
- Granularity is **district level, daily**: min, max and modal price, plus arrival quantity (tonnes).
  It is not market (mandi) level.
- 36 states, 640 districts, 453 commodity entries.
- The site's latest date is **30 Oct 2025**, so the data is a historical snapshot, not a live feed.
- The API speed varies a lot by time of day. The client is therefore gentle, patient and resumable.

## Pipeline so far

| Layer | What it holds | Code |
|---|---|---|
| Bronze | Raw API responses, exactly as downloaded (private) | `scripts/backfill.py` |
| Silver | One typed, de-duplicated, consistently named row per day, with problems flagged | `scripts/build_silver.py` |

Try it on the synthetic sample (needs Java 17 and `uv sync --extra spark`):

```bash
uv run python scripts/build_silver.py --bronze sample/bronze --out /tmp/silver
```

Silver rules: ids come from the series key; the newest fetched copy of a day wins; district and
crop names collapse to the most common spelling per id; prices far from their own rolling median
(5x), non-positive prices and modal prices outside min/max are *flagged*, never deleted. Tables are
Delta, partitioned by year.

## Data and reproducibility
The raw data is **not** in this repository (see `DATA_NOTICE.md` and
`docs/decisions/0001-raw-data-stays-private.md`). Everything else is:
```bash
make sample      # regenerate the synthetic sample in sample/bronze (same format as real data)
make backfill    # download the real Tamil Nadu history from CEDA yourself (~3 h, resumable)
make test        # lint + tests + a check that no raw data is tracked
```
Every pipeline stage runs on `sample/bronze`, so you can try it without the real data.

## Setup
```bash
uv sync                    # Python 3.12 env: ingestion, tests (light)
uv sync --extra spark      # adds PySpark + Delta Lake (heavy, needed from the cleaning stage)
uv run pytest    # tests
```

## Layout
```
src/mandi/ingest/   API client (this is where ingestion lives)
scripts/            one-off tools (coverage probe)
docs/               notes and decisions
```
