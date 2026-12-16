"""One command: bronze -> silver -> gold -> quality checks -> alert, with timings.

    uv run python scripts/run_pipeline.py --bronze sample/bronze --work /tmp/lake --as-of 2025-10-30

Writes <work>/run_record.json (what ran, how long, which checks failed). Exit 1 if an
error-level check failed that was not listed in --accept.
"""
import argparse
import json
import time
from datetime import date
from pathlib import Path

from mandi.quality import alerts, checks
from mandi.spark import get_spark
from mandi.transform import gold, silver


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--work", required=True, help="folder for silver/ and gold/ output")
    ap.add_argument("--as-of", required=True)
    ap.add_argument("--max-lag-days", type=int, default=3)
    ap.add_argument("--accept", nargs="*", default=[],
                    help="check names whose failure is expected (e.g. the sample's planted "
                         "failed download); they are reported but do not fail the run")
    args = ap.parse_args()
    bronze, work = Path(args.bronze), Path(args.work)
    spark = get_spark("pipeline")
    timings: dict[str, float] = {}

    def timed(name, fn):
        t0 = time.time()
        out = fn()
        timings[name] = round(time.time() - t0, 1)
        print(f"{name}: {timings[name]}s", flush=True)
        return out

    flat = silver.read_all(spark, bronze)  # parse the raw JSON once; both endpoints share it
    timed("silver_prices", lambda: silver.write_delta(
        silver.build_prices(spark, bronze, flat), work / "silver" / "prices"))
    timed("silver_quantities", lambda: silver.write_delta(
        silver.build_quantities(spark, bronze, flat), work / "silver" / "quantities"))
    flat.unpersist()
    counts = timed("gold", lambda: gold.build_gold(spark, work / "silver", work / "gold"))
    previous = work / "run_record.json"
    rows_before = (json.loads(previous.read_text())["rows"].get("fact_daily")
                   if previous.exists() else None)
    results = timed("checks", lambda: checks.run_all(
        spark, bronze, work / "silver", work / "gold", date.fromisoformat(args.as_of),
        rows_before, args.max_lag_days))

    failed = [r for r in results if not r.passed]
    blocking = [r for r in failed if r.severity == "error" and r.name not in args.accept]
    for r in failed:
        print(f"FAIL [{r.severity}] {r.name}: {r.message}"
              + ("  (accepted)" if r.name in args.accept else ""))
    text = alerts.format_alert([r for r in results if r.name not in args.accept], args.as_of)
    if text:
        print("\nALERT\n" + text)
        alerts.send_telegram(text)
    record = {"as_of": args.as_of, "timings_s": timings, "rows": counts,
              "checks_total": len(results), "checks_failed": [r.name for r in failed],
              "accepted": args.accept, "ok": not blocking}
    work.mkdir(parents=True, exist_ok=True)
    previous.write_text(json.dumps(record, indent=2))
    print(json.dumps(record))
    raise SystemExit(1 if blocking else 0)


if __name__ == "__main__":
    main()
