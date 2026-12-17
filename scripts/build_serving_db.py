"""Gold Delta tables -> one DuckDB file for the "ask your data" feature and the app.

    uv run python scripts/build_serving_db.py --gold /path/lake/gold --out /path/serving.duckdb
"""
import argparse
from pathlib import Path

from mandi.ai.engine import build_serving_db


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    for table, n in build_serving_db(Path(args.gold), Path(args.out)).items():
        print(f"{table}: {n:,} rows")


if __name__ == "__main__":
    main()
