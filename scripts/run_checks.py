"""Run all quality checks, write a JSON report, print/send an alert if anything failed.

    uv run python scripts/run_checks.py --bronze sample/bronze --silver S --gold G --as-of 2025-10-30
Exit code 1 if any *error*-level check failed (so schedulers and CI mark the run as failed).
"""
import argparse
from datetime import date
from pathlib import Path

from mandi.quality import alerts, checks
from mandi.spark import get_spark


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--silver", required=True)
    ap.add_argument("--gold", required=True)
    ap.add_argument("--as-of", required=True, help="date data is expected up to, YYYY-MM-DD")
    ap.add_argument("--max-lag-days", type=int, default=3)
    ap.add_argument("--rows-before", type=int, default=None)
    ap.add_argument("--report", default=None, help="write the JSON report here")
    args = ap.parse_args()

    spark = get_spark("checks")
    results = checks.run_all(spark, Path(args.bronze), Path(args.silver), Path(args.gold),
                             date.fromisoformat(args.as_of), args.rows_before, args.max_lag_days)
    for r in results:
        print(f"{'PASS' if r.passed else 'FAIL'} [{r.severity}] {r.name}: {r.message}")
    if args.report:
        Path(args.report).write_text(checks.to_json(results))
    text = alerts.format_alert(results, run=args.as_of)
    if text:
        print("\nALERT\n" + text)
        print("telegram sent" if alerts.send_telegram(text) else "telegram not configured")
    raise SystemExit(1 if any(not r.passed and r.severity == "error" for r in results) else 0)


if __name__ == "__main__":
    main()
