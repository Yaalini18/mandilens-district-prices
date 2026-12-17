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


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    sql: str  # the SQL that actually ran (guard-approved, with its LIMIT)


class QueryEngine:
    """Runs guard-approved SQL on a read-only connection with file/network access switched off."""

    def __init__(self, db_path: Path, timeout_s: float = QUERY_TIMEOUT_S):
        self.timeout_s = timeout_s
        self.con = duckdb.connect(str(db_path), read_only=True)
        self.con.execute("SET enable_external_access = false")
        self.con.execute("SET max_memory = '2GB'")
        self.con.execute("SET threads = 2")

    def run(self, sql: str, max_rows: int = MAX_ROWS) -> QueryResult:
        """Raises UnsafeSQL (refused) or duckdb.Error (failed to run, incl. timeout)."""
        safe = validate(sql, max_rows)
        timer = threading.Timer(self.timeout_s, self.con.interrupt)
        timer.start()
        try:
            cur = self.con.execute(safe)
            cols = [d[0] for d in cur.description]
            return QueryResult(cols, cur.fetchall(), safe)
        finally:
            timer.cancel()

    def distinct(self, table: str, column: str) -> list[str]:
        """Names for the prompt (districts, crops). Only approved tables, fixed columns."""
        if table not in ALLOWED_TABLES:
            raise ValueError(table)
        rows = self.con.execute(
            f"SELECT DISTINCT {column} FROM {table} WHERE {column} IS NOT NULL ORDER BY 1").fetchall()
        return [r[0] for r in rows]

    def close(self) -> None:
        self.con.close()
