"""Gentle coverage probe: how far back does data go, and how dense is it?

Phase A: one busy pair (Saharanpur wheat), one monthly request per year, ascending ->
         earliest year with data.
Phase B: random (district, commodity) pairs over the last 60 days -> share of pairs with data.
Sequential, ~1 request/sec, stops after 5 failures in a row (server unhappy), always writes
a summary of whatever it managed to measure.

    uv run python scripts/probe_coverage.py --samples 200 --out-dir data/probe
"""
import argparse
import json
import random
import time
from datetime import date
from pathlib import Path

from tenacity import stop_after_attempt

from mandi.ingest.client import CedaClient
from mandi.ingest.coverage import summarize, to_markdown

LAST_DATA_DAY = date(2025, 10, 30)  # the site's own latest date
WINDOW_START = date(2025, 9, 1)


class ServerUnhappy(Exception):
    pass


def load_districts(client: CedaClient, ref_dir: Path) -> list[tuple[int, int]]:
    cache = ref_dir / "districts.json"
    if not cache.exists():
        ref_dir.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({str(s["census_state_id"]): client.districts(s["census_state_id"])
                                     for s in client.states()}))
    data = json.loads(cache.read_text())
    return [(int(sid), d["census_district_id"]) for sid, ds in data.items() for d in ds]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=200)
    ap.add_argument("--out-dir", default="data/probe")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = out_dir / "results.jsonl"
    random.seed(args.seed)

    client = CedaClient(delay=1.0, timeout=60)
    client._request.retry.stop = stop_after_attempt(2)  # probe: do not hammer a struggling server
    districts = load_districts(client, Path("data/ref"))
    commodities = [c["commodity_id"] for c in client.commodities()]
    total_pairs = len(districts) * len(commodities)
    print(f"{len(districts)} districts x {len(commodities)} commodities = {total_pairs:,} pairs",
          flush=True)

    records: list[dict] = []
    fails = 0

    def attempt(phase, s, d, c, start, end, calc, year=None):
        nonlocal fails
        t = time.time()
        rec = {"phase": phase, "state": s, "district": d, "commodity": c, "year": year}
        try:
            rows = client.prices(s, d, c, start, end, calc)
            fails = 0
            dates = sorted(r["t"] for r in rows)
            rec.update(rows=len(rows), first=dates[0] if dates else None,
                       last=dates[-1] if dates else None)
        except Exception as exc:  # noqa: BLE001 - probe: record and carry on
            fails += 1
            rec.update(error=type(exc).__name__)
        rec["secs"] = round(time.time() - t, 1)
        records.append(rec)
        with results.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        if fails >= 5:
            raise ServerUnhappy
        return rec

    try:
        for yr in range(2000, 2026):
            rec = attempt("A", 9, 132, 1, date(yr, 1, 1), min(date(yr, 12, 31), LAST_DATA_DAY),
                          "m", year=yr)
            if rec.get("rows"):
                break  # earliest year with data found
        print("phase A done", flush=True)
        pairs = random.sample([(s, d, c) for s, d in districts for c in commodities], args.samples)
        for i, (s, d, c) in enumerate(pairs, 1):
            attempt("B", s, d, c, WINDOW_START, LAST_DATA_DAY, "d")
            if i % 20 == 0:
                print(f"phase B {i}/{args.samples}", flush=True)
    except ServerUnhappy:
        print("5 failures in a row: server unhappy, stopping politely.", flush=True)

    summary = summarize(records, total_pairs)
    md = to_markdown(summary)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    (out_dir / "summary.md").write_text(md)
    print(md, flush=True)


if __name__ == "__main__":
    main()
