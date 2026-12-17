"""End to end: the whole pipeline on the synthetic sample, via the command-line script."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")

ROOT = Path(__file__).resolve().parents[1]


def run(work, *extra):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--bronze",
         str(ROOT / "sample" / "bronze"), "--work", str(work), "--as-of", "2025-10-30", *extra],
        check=False, capture_output=True, text=True, cwd=ROOT)


def test_pipeline_fails_on_the_planted_failure_unless_accepted(tmp_path):
    p = run(tmp_path)
    assert p.returncode == 1 and "bronze_failed_series" in p.stdout
    p = run(tmp_path, "--accept", "bronze_failed_series")
    assert p.returncode == 0
    record = json.loads((tmp_path / "run_record.json").read_text())
    assert record["ok"] and record["rows"]["fact_daily"] == 4856
    assert record["checks_failed"] == ["bronze_failed_series"]


def test_serving_database_answers_every_gold_question_on_the_sample(tmp_path):
    pytest.importorskip("duckdb")
    pytest.importorskip("deltalake")
    from mandi.ai.engine import QueryEngine, build_serving_db

    assert run(tmp_path, "--accept", "bronze_failed_series").returncode == 0
    counts = build_serving_db(tmp_path / "gold", tmp_path / "serving.duckdb")
    assert counts["fact_daily"] == 4856 and counts["dim_district"] == 4
    engine = QueryEngine(tmp_path / "serving.duckdb")
    questions = json.loads((ROOT / "eval" / "questions.json").read_text())
    assert len(questions) == 30
    for q in questions:
        rows = engine.run(q["gold_sql"]).rows
        assert rows and not all(v is None for r in rows for v in r), q["question"]


def test_committed_sample_gold_csvs_match_a_fresh_pipeline_run(tmp_path):
    """sample/gold (used by the app and its tests) must not drift from what the pipeline produces."""
    pytest.importorskip("duckdb")
    pytest.importorskip("deltalake")
    import duckdb

    from mandi.ai.engine import build_serving_db, build_serving_db_from_csv

    assert run(tmp_path, "--accept", "bronze_failed_series").returncode == 0
    build_serving_db(tmp_path / "gold", tmp_path / "fresh.duckdb")
    build_serving_db_from_csv(ROOT / "sample" / "gold", tmp_path / "committed.duckdb")
    fresh = duckdb.connect(str(tmp_path / "fresh.duckdb"), read_only=True)
    committed = duckdb.connect(str(tmp_path / "committed.duckdb"), read_only=True)
    for table, column in (("fact_daily", "p_modal"), ("fact_daily", "qty"), ("fact_daily", "p_min"),
                          ("agg_weekly", "avg_modal"), ("agg_monthly", "total_qty"),
                          ("dim_district", "district_id"), ("dim_commodity", "commodity_id")):
        sql = f"SELECT COUNT(*), COUNT({column}), ROUND(SUM({column}), 3) FROM {table}"
        assert fresh.execute(sql).fetchall() == committed.execute(sql).fetchall(), (table, column)
