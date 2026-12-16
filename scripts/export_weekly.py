"""Export the weekly gold aggregate to Parquet for the forecasting stage (private output).

    uv run python scripts/export_weekly.py --gold /path/lake/gold --out /path/lake/weekly
"""
import argparse
from pathlib import Path

from mandi.spark import get_spark


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gold", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spark = get_spark("export-weekly")
    w = spark.read.format("delta").load(str(Path(args.gold) / "agg_weekly")).where(
        "avg_modal IS NOT NULL")
    for level in ("district", "state"):
        (w.where(f"level = '{level}'")
         .select("district_id", "commodity_id", "commodity", "week", "avg_modal", "total_qty")
         .coalesce(1).write.mode("overwrite").parquet(str(Path(args.out) / level)))
        print(f"exported {level}")


if __name__ == "__main__":
    main()
