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

## Data and reproducibility
Raw data snapshots are published as GitHub Release assets (see `DATA_NOTICE.md` for source and
terms). You do not need to re-download for hours:
```bash
make data        # fetch the published snapshot, checksum-verified (seconds)
make backfill    # or rebuild from CEDA yourself (about 3 hours, resumable)
```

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
