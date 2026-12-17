# 0002: Delta gold tables and a DuckDB serving file, not Postgres, dbt and Airflow

**Status:** accepted

## Context
The project had one week. The development session had no Docker daemon, so a Postgres, dbt and
Airflow stack could have been written but not run or tested there. The data is small (1.5M price rows).

## Options
1. Postgres + dbt + Airflow (the classic stack).
2. Delta Lake for silver and gold, DuckDB as the serving store, GitHub Actions for scheduling.

## Decision
Option 2. Every stage runs and is tested in the session and in CI; the same commands work on a
laptop. Spark and Delta still do the heavy lifting (parse, dedupe, windows, MERGE-ready tables).

## Consequences
- Fewer moving parts, everything testable, nothing that cannot be verified is claimed.
- No dbt lineage graph, no Airflow UI, no retries-per-task. Failure handling is exit codes plus the
  alert text.
- Swapping the serving store or adding an orchestrator later means wrapping the existing scripts.
