"""Download the bronze layer for one state (resumable).

    uv run python scripts/backfill.py --state-id 33 --bronze data/bronze --max-minutes 300
"""
import argparse
import time
from datetime import date
from pathlib import Path

from mandi.ingest import backfill
from mandi.ingest.client import CedaClient


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-id", type=int, default=33)
    ap.add_argument("--bronze", default="data/bronze")
    ap.add_argument("--run-id", default=time.strftime("%Y%m%dT%H%M%S"))
    ap.add_argument("--start", default="2000-01-01")
    ap.add_argument("--end", default="2025-10-30")  # the site's latest date
    ap.add_argument("--max-minutes", type=float, default=300)
    ap.add_argument("--delay", type=float, default=1.0)
    args = ap.parse_args()

    start, end = date.fromisoformat(args.start), date.fromisoformat(args.end)
    deadline = time.monotonic() + args.max_minutes * 60
    client = CedaClient(delay=args.delay, timeout=90)
    root = Path(args.bronze)
    root.mkdir(parents=True, exist_ok=True)
    bronze = backfill.Bronze(root, args.run_id)

    districts = [d["census_district_id"] for d in client.districts(args.state_id)]
    commodities = [c["commodity_id"] for c in client.commodities()]
    print(f"state {args.state_id}: {len(districts)} districts, {len(commodities)} commodities",
          flush=True)

    print("pass 1a: state-level prices", flush=True)
    plan = backfill.plan_prices(args.state_id, districts, commodities)
    backfill.run(client, bronze, [s for s in plan if s.district_id == 0], start, end, deadline)
    print("pass 1b: district prices, skipping crops with no state-level data", flush=True)
    backfill.run(client, bronze, backfill.prune_to_active_crops(plan, bronze),
                 start, end, deadline)
    print("pass 2: quantities (only where prices exist)", flush=True)
    backfill.run(client, bronze, backfill.plan_quantities(bronze), start, end, deadline)

    md = backfill.to_markdown(backfill.summarize_bronze(root), f"Bronze (state {args.state_id})")
    (root / "summary.md").write_text(md)
    print(md, flush=True)


if __name__ == "__main__":
    main()
