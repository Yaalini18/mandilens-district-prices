"""Serving database (DuckDB, built from the gold Delta tables) and a locked-down query runner."""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import duckdb

from mandi.ai.sqlguard import ALLOWED_TABLES, MAX_ROWS, validate

QUERY_TIMEOUT_S = 10.0


def build_serving_db(gold_dir: Path, db_path: Path) -> dict[str, int]:
    """Copy each gold Delta table into one DuckDB file. Reads Delta directly, no Spark needed."""
    from deltalake import DeltaTable

    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    counts = {}
    for table in sorted(ALLOWED_TABLES):
        arrow = DeltaTable(str(gold_dir / table)).to_pyarrow_dataset().to_table()
        con.register("incoming", arrow)
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM incoming").fetchall()
        con.unregister("incoming")
        counts[table] = con.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]
    con.close()
    return counts


# Stable row order so a re-export of the same data gives the same CSV files.
EXPORT_ORDER = {
    "fact_daily": "level, commodity_id, district_id NULLS FIRST, date",
    "agg_weekly": "level, commodity_id, district_id NULLS FIRST, week",
    "agg_monthly": "level, commodity_id, district_id NULLS FIRST, month",
    "dim_district": "district_id",
    "dim_commodity": "commodity_id",
}


def export_csv(db_path: Path, out_dir: Path) -> None:
    """Write every serving table as a CSV (used to commit the small synthetic sample)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    for table, order in EXPORT_ORDER.items():
        target = out_dir / f"{table}.csv"
        con.execute(f"COPY (SELECT * FROM {table} ORDER BY {order}) TO '{target}' "
                    "(FORMAT csv, HEADER)").fetchall()
    con.close()


def build_serving_db_from_csv(csv_dir: Path, db_path: Path) -> dict[str, int]:
    """Build the serving database from CSV files, so the app starts without Spark."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.unlink(missing_ok=True)
    con = duckdb.connect(str(db_path))
    counts = {}
    for table in EXPORT_ORDER:
        source = csv_dir / f"{table}.csv"
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv('{source}', header = true)"
                    ).fetchall()
        counts[table] = con.execute(f"SELECT count(*) FROM {table}").fetchall()[0][0]
    con.close()
    return counts


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    sql: str  # the SQL that actually ran (guard-approved, with its LIMIT)


class QueryEngine:
    """Runs guard-approved SQL on a read-only connection with file/network access switched off."""

    def __init__(self, db_path: Path, timeout_s: float = QUERY_TIMEOUT_S):
        self.timeout_s = timeout_s
        self._lock = threading.Lock()  # one DuckDB connection must not run two queries at once
        self.con = duckdb.connect(str(db_path), read_only=True)
        self.con.execute("SET enable_external_access = false")
        self.con.execute("SET max_memory = '2GB'")
        self.con.execute("SET threads = 2")

    def run(self, sql: str, max_rows: int = MAX_ROWS, params: list | None = None) -> QueryResult:
        """Raises UnsafeSQL (refused) or duckdb.Error (failed to run, incl. timeout).

        `params` fill `?` placeholders, so values are never pasted into the SQL text.
        """
        safe = validate(sql, max_rows)
        with self._lock:
            timer = threading.Timer(self.timeout_s, self.con.interrupt)
            timer.start()
            try:
                cur = self.con.execute(safe, params or [])
                cols = [d[0] for d in cur.description]
                return QueryResult(cols, cur.fetchall(), safe)
            finally:
                timer.cancel()

    def distinct(self, table: str, column: str) -> list[str]:
        """Names for the prompt (districts, crops). Only approved tables, fixed columns."""
        if table not in ALLOWED_TABLES:
            raise ValueError(table)
        with self._lock:
            rows = self.con.execute(
                f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1"
            ).fetchall()
        return [r[0] for r in rows]

    def close(self) -> None:
        self.con.close()
