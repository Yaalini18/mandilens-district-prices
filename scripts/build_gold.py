"""Silver -> gold Delta tables.

    uv run python scripts/build_gold.py --silver /tmp/silver --out /tmp/gold
"""
import argparse
import time
from pathlib import Path

from mandi.spark import get_spark
from mandi.transform import gold


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--silver", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    spark = get_spark("build-gold")
    t0 = time.time()
    counts = gold.build_gold(spark, Path(args.silver), Path(args.out))
    for name, n in counts.items():
        print(f"gold.{name}: {n:,} rows", flush=True)
    print(f"done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
