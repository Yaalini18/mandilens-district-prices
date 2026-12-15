"""Gentle coverage probe: how far back does data go, and how dense is it?

Phase A: monthly aggregates per year for one busy pair -> earliest year with data.
Phase B: random (district, commodity) pairs, last 60 days daily -> share of pairs with data.
Sequential, 1 request/sec, resumable (appends to JSONL), stops after 5 failures in a row.
"""
import json
import random
import time
from datetime import date
from pathlib import Path

from tenacity import stop_after_attempt

from mandi.ingest.client import CedaClient

OUT = Path("data/probe/results.jsonl")
LAST_DATA_DAY = date(2025, 10, 30)  # the site's own latest date
N_SAMPLES = 200
random.seed(42)

client = CedaClient(delay=1.0, timeout=60)
client._request.retry.stop = stop_after_attempt(2)

districts = [(int(s), d["census_district_id"]) for s, ds in
             json.loads(Path("data/ref/districts.json").read_text()).items() for d in ds]
commodities = [c["commodity_id"] for c in client.commodities()]
print(f"{len(districts)} districts x {len(commodities)} commodities = "
      f"{len(districts) * len(commodities):,} possible pairs", flush=True)

done = set()
if OUT.exists():
    for line in OUT.read_text().splitlines():
        r = json.loads(line)
        done.add((r["phase"], r["state"], r["district"], r["commodity"], r.get("year")))
fails = 0


def record(rec: dict) -> None:
    with OUT.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def attempt(phase, s, d, c, start, end, calc, year=None):
    global fails
    key = (phase, s, d, c, year)
    if key in done:
        return
    t = time.time()
    try:
        rows = client.prices(s, d, c, start, end, calc)
        fails = 0
        dates = sorted(r["t"] for r in rows)
        record({"phase": phase, "state": s, "district": d, "commodity": c, "year": year,
                "rows": len(rows), "first": dates[0] if dates else None,
                "last": dates[-1] if dates else None, "secs": round(time.time() - t, 1)})
    except Exception as exc:  # noqa: BLE001 - probe script, record and move on
        fails += 1
        record({"phase": phase, "state": s, "district": d, "commodity": c, "year": year,
                "error": type(exc).__name__, "secs": round(time.time() - t, 1)})
        if fails >= 5:
            print("5 failures in a row: server unhappy, stopping politely.", flush=True)
            raise SystemExit(1)


# Phase A: Saharanpur (UP) wheat, one monthly request per year
for yr in range(2005, 2026):
    attempt("A", 9, 132, 1, date(yr, 1, 1), min(date(yr, 12, 31), LAST_DATA_DAY), "m", year=yr)
print("phase A done", flush=True)

# Phase B: random pairs, last 60 days, daily
pairs = random.sample([(s, d, c) for s, d in districts for c in commodities], N_SAMPLES)
for i, (s, d, c) in enumerate(pairs, 1):
    attempt("B", s, d, c, date(2025, 9, 1), LAST_DATA_DAY, "d")
    if i % 20 == 0:
        print(f"phase B {i}/{N_SAMPLES}", flush=True)
print("ALL DONE", flush=True)
