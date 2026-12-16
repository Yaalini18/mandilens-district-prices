"""Time the whole pipeline under one Spark configuration and fingerprint its output.

One variant per process (a JVM setting such as driver memory cannot change in a live session).

    uv run python scripts/benchmark.py --label base --bronze B --work W --out results.jsonl \
        --conf spark.driver.memory=6g --conf spark.sql.shuffle.partitions=4
"""
import argparse
import json
import shutil
import time
from datetime import date
from pathlib import Path

from pyspark.sql import functions as F

from mandi.quality import checks
from mandi.spark import get_spark
from mandi.transform import gold, silver


def fingerprint(spark, work: Path) -> dict:
    """Numbers that must be identical between configurations if the results are the same."""
    p = spark.read.format("delta").load(str(work / "silver" / "prices"))
    f = spark.read.format("delta").load(str(work / "gold" / "fact_daily"))
    w = spark.read.format("delta").load(str(work / "gold" / "agg_weekly"))
    q = spark.read.format("delta").load(str(work / "silver" / "quantities"))
    r = p.agg(F.count("*").alias("n"), F.round(F.sum("p_modal"), 2).alias("sum_price"),
              F.sum(F.col("is_suspect").cast("int")).alias("suspect"),
              F.sum(F.col("flag_unit_rescaled").cast("int")).alias("rescaled")).first()
    return {"silver_prices": r.asDict(),
            "silver_qty": q.agg(F.count("*").alias("n"), F.round(F.sum("qty"), 2).alias("s")).first().asDict(),
            "fact": f.agg(F.count("*").alias("n"), F.round(F.sum("p_modal"), 2).alias("s"),
                          F.round(F.sum("qty"), 2).alias("q")).first().asDict(),
            "weekly": w.agg(F.count("*").alias("n"), F.round(F.sum("avg_modal"), 2).alias("s")).first().asDict()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--as-of", default="2025-10-30")
    ap.add_argument("--conf", action="append", default=[], help="spark key=value")
    args = ap.parse_args()
    conf = dict(c.split("=", 1) for c in args.conf)
    bronze, work = Path(args.bronze), Path(args.work)
    shutil.rmtree(work, ignore_errors=True)

    t_start = time.time()
    spark = get_spark("benchmark", conf=conf)
    startup = time.time() - t_start
    timings = {}

    def timed(name, fn):
        t0 = time.time()
        out = fn()
        timings[name] = round(time.time() - t0, 2)
        return out

    flat = silver.read_all(spark, bronze)  # lazily persisted: parsed on first use, then shared
    timed("silver_prices", lambda: silver.write_delta(
        silver.build_prices(spark, bronze, flat), work / "silver" / "prices"))
    timed("silver_quantities", lambda: silver.write_delta(
        silver.build_quantities(spark, bronze, flat), work / "silver" / "quantities"))
    flat.unpersist()
    timed("gold", lambda: gold.build_gold(spark, work / "silver", work / "gold"))
    results = timed("checks", lambda: checks.run_all(
        spark, bronze, work / "silver", work / "gold", date.fromisoformat(args.as_of)))
    timings["total"] = round(sum(timings.values()), 2)
    record = {"label": args.label, "conf": conf, "startup_s": round(startup, 2),
              "timings_s": timings, "checks_failed": [r.name for r in results if not r.passed],
              "fingerprint": fingerprint(spark, work)}
    with open(args.out, "a") as fh:
        fh.write(json.dumps(record) + "\n")
    print(args.label, timings)


if __name__ == "__main__":
    main()
