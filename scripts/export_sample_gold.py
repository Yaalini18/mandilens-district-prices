"""Export the synthetic sample's gold tables as small CSVs (committed in sample/gold).

    uv run python scripts/run_pipeline.py --bronze sample/bronze --work /tmp/lake --as-of 2025-10-30 \
        --accept bronze_failed_series
    uv run python scripts/build_serving_db.py --gold /tmp/lake/gold --out /tmp/sample.duckdb
    uv run python scripts/export_sample_gold.py --db /tmp/sample.duckdb --out sample/gold
"""
import argparse
from pathlib import Path

from mandi.ai.engine import export_csv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", default="sample/gold")
    args = ap.parse_args()
    export_csv(Path(args.db), Path(args.out))
    print(f"wrote CSVs to {args.out}")


if __name__ == "__main__":
    main()
