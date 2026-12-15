"""Gentle probe of one state: what does a request return, which commodities are active, how deep
is the history? Uses the site's own convention: district_id=0 means "all districts", state_id=0
means "all India".

    uv run python scripts/probe_state.py --state-id 33 --out-dir data/probe

Sequential, ~1 request/sec, no retries, each stage has its own failure breaker, and a time budget.
Always writes a summary of whatever it measured.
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

LAST_DAY = date(2025, 10, 30)  # the site's own latest date
SHORT = (date(2025, 10, 24), LAST_DAY)  # 7 days
SCAN = (date(2025, 10, 17), LAST_DAY)  # 14 days


class Breaker(Exception):
    pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-id", type=int, default=33)
    ap.add_argument("--out-dir", default="data/probe")
    ap.add_argument("--max-minutes", type=float, default=90)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = out_dir / "results.jsonl"
    results.write_text("")
    random.seed(args.seed)
    deadline = time.monotonic() + args.max_minutes * 60

    client = CedaClient(delay=1.0, timeout=60)
    client._request.retry.stop = stop_after_attempt(1)  # probe: never hammer a struggling server
    districts = client.districts(args.state_id)
    by_name = {d["census_district_name"]: d["census_district_id"] for d in districts}
    commodities = client.commodities()
    names = {c["commodity_id"]: c["commodity_disp_name"] for c in commodities}
    print(f"state {args.state_id}: {len(districts)} districts, {len(commodities)} commodities",
          flush=True)

    records: list[dict] = []

    class Stage:
        def __init__(self, name: str, max_fails: int):
            self.name, self.max_fails, self.fails = name, max_fails, 0

        def call(self, label, state, district, commodity, window, mode=None, year=None):
            if time.monotonic() > deadline:
                raise Breaker("time budget used up")
            t = time.time()
            rec = {"stage": self.name, "label": label, "state": state, "district": district,
                   "commodity": commodity, "commodity_name": names.get(commodity),
                   "start": window[0].isoformat(), "end": window[1].isoformat(),
                   "mode": mode, "year": year}
            try:
                rows = client.prices(state, district, commodity, *window, "d")
                self.fails = 0
                rec.update(rows=len(rows),
                           distinct_districts=len({r.get("district_id") for r in rows}),
                           keys=sorted(rows[0].keys()) if rows else [],
                           sample=rows[:2])
            except Exception as exc:  # noqa: BLE001 - probe: record and carry on
                self.fails += 1
                rec["error"] = type(exc).__name__
            rec["secs"] = round(time.time() - t, 1)
            records.append(rec)
            with results.open("a") as f:
                f.write(json.dumps(rec) + "\n")
            if self.fails >= self.max_fails:
                raise Breaker(f"{self.name}: {self.fails} failures in a row")
            return rec

    def pick(word: str) -> int:
        for cid, n in names.items():
            if n.lower() == word.lower():
                return cid
        return next(iter(names))

    def run(stage_fn) -> None:
        try:
            stage_fn()
        except Breaker as why:
            print(f"stopping stage early: {why}", flush=True)

    mode = {"value": "district"}

    def s1() -> None:
        st = Stage("S1", 4)
        chennai = by_name.get("Chennai", districts[0]["census_district_id"])
        coimbatore = by_name.get("Coimbatore", districts[-1]["census_district_id"])
        variants = [
            ("all-India (0,0)", 0, 0),
            (f"state, all districts ({args.state_id},0)", args.state_id, 0),
            ("one district A", args.state_id, chennai),
            ("one district B", args.state_id, coimbatore),
        ]
        for cname in ("Rice", "Onion", "Tomato"):
            for label, sid, did in variants:
                st.call(label, sid, did, pick(cname), SHORT)
        state_ok = [r for r in records if r["stage"] == "S1" and "error" not in r
                    and r["rows"] > 0 and r["state"] == args.state_id and r["district"] == 0]
        mode["value"] = "state" if state_ok else "district"
        print("S1 done, scan mode:", mode["value"], flush=True)

    def s2() -> None:
        st = Stage("S2", 8)
        if mode["value"] == "state":
            for c in names:
                st.call("scan", args.state_id, 0, c, SCAN, mode="state")
        else:
            big = [by_name[n] for n in ("Chennai", "Coimbatore", "Madurai") if n in by_name]
            for c in random.sample(list(names), min(60, len(names))):
                for d in big:
                    st.call("scan", args.state_id, d, c, SCAN, mode="district")
        print("S2 done", flush=True)

    def s3() -> None:
        st = Stage("S3", 6)
        active: dict[tuple[int, int], int] = {}
        for r in records:
            if r["stage"] == "S2" and "error" not in r and r["rows"] > 0:
                key = (r["district"], r["commodity"])
                active[key] = max(active.get(key, 0), r["rows"])
        for (did, cid), _ in sorted(active.items(), key=lambda kv: -kv[1])[:2]:
            for yr in range(2005, 2026):
                window = (date(yr, 10, 24), date(yr, 10, 30))
                st.call("history", args.state_id, did, cid, window, year=yr)
        print("S3 done", flush=True)

    run(s1)
    run(s2)
    run(s3)
    summary = summarize(records)
    md = to_markdown(summary, f"State probe (state_id={args.state_id})")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))
    (out_dir / "summary.md").write_text(md)
    print(md, flush=True)


if __name__ == "__main__":
    main()
