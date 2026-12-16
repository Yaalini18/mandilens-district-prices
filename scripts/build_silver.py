"""Bronze -> silver Delta tables.

    uv run python scripts/build_silver.py --bronze sample/bronze --out /tmp/silver
"""
import argparse
import time
from pathlib import Path

from mandi.spark import get_spark
from mandi.transform import silver


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    bronze, out = Path(args.bronze), Path(args.out)

    spark = get_spark("build-silver")
    flat = silver.read_all(spark, bronze)  # parse once, shared by both tables
    for name, build in (("prices", silver.build_prices), ("quantities", silver.build_quantities)):
        t0 = time.time()
        silver.write_delta(build(spark, bronze, flat), out / name)
        n = spark.read.format("delta").load(str(out / name)).count()
        print(f"silver.{name}: {n:,} rows in {time.time() - t0:.1f}s", flush=True)
    flat.unpersist()

if __name__ == "__main__":
    main()
