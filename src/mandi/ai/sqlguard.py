"""Make model-written SQL safe to run: one read-only SELECT over the approved tables, with a LIMIT.

Defence in depth: this guard parses the SQL; the engine also opens the database read-only and
switches off DuckDB's file and network access (see engine.py).
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = frozenset({"fact_daily", "agg_weekly", "agg_monthly", "dim_district",
                            "dim_commodity"})
MAX_ROWS = 200
# Table functions and utilities that reach outside the database
BLOCKED_FUNCTIONS = frozenset({
    "glob", "query", "query_table", "sniff_csv", "parquet_scan", "csv_scan", "json_scan",
    "parquet_metadata", "parquet_schema", "duckdb_settings", "duckdb_extensions", "current_setting",
    "getenv", "which_secret",
})


class UnsafeSQL(ValueError):
    """The SQL was refused; the message says why (it is shown to the model for a retry)."""


def _function_name(node: exp.Expression) -> str:
    if isinstance(node, exp.Anonymous):
        return str(node.name).lower()
    return type(node).__name__.lower()


def validate(sql: str, max_rows: int = MAX_ROWS) -> str:
    """Return the SQL to run (with a LIMIT), or raise UnsafeSQL."""
    try:
        statements = sqlglot.parse(sql.strip().rstrip(";"), read="duckdb")
    except sqlglot.errors.ParseError as err:
        raise UnsafeSQL(f"cannot parse the SQL: {str(err)[:200]}") from err
    if len(statements) != 1 or statements[0] is None:
        raise UnsafeSQL("send exactly one SQL statement")
    tree = statements[0]
    if not isinstance(tree, exp.Select | exp.Union):
        raise UnsafeSQL("only SELECT queries are allowed")

    ctes = {c.alias.lower() for c in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            raise UnsafeSQL("table functions are not allowed")
        if table.args.get("db") or table.args.get("catalog"):
            raise UnsafeSQL("use plain table names without a schema or file path")
        name = table.name.lower()
        if name not in ALLOWED_TABLES and name not in ctes:
            raise UnsafeSQL(f"unknown table {table.name!r}; use only: "
                            + ", ".join(sorted(ALLOWED_TABLES)))
    for node in tree.find_all(exp.Func):
        if _function_name(node) in BLOCKED_FUNCTIONS or _function_name(node).startswith("read_"):
            raise UnsafeSQL(f"function {_function_name(node)!r} is not allowed")

    limit = tree.args.get("limit")
    wanted = limit.expression.this if limit is not None and limit.expression is not None else None
    if wanted is None or not str(wanted).isdigit() or int(wanted) > max_rows:
        tree = tree.limit(max_rows, copy=True)
    return tree.sql(dialect="duckdb")
