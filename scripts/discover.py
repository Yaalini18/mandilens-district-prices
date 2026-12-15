"""Discovery run for one state: active crops, usable window size, active (district, crop) pairs.

    uv run python scripts/discover.py --state-id 33 --out-dir data/probe

Polite: sequential, ~1 request/sec, no retries, independent failure breakers per stage, time budget.
Writes results.jsonl, summary.json (with the full active-pair list) and summary.md.
"""
import argparse
import json
import random
import time
from datetime import date, timedelta
from pathlib import Path

from tenacity import stop_after_attempt

from mandi.ingest.client import CedaClient
from mandi.ingest.discovery import largest_window_ok, summarize, to_markdown

LAST_DAY = date(2025, 10, 30)
SCAN = (date(2025, 10, 17), LAST_DAY)  # 14 days
WINDOW_DAYS = [365, 3 * 365, 5 * 365, 10 * 365, 21 * 365]


class Breaker(Exception):
    pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-id", type=int, default=33)
    ap.add_argument("--out-dir", default="data/probe")
    ap.add_argument("--max-minutes", type=float, default=150)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results = out_dir / "results.jsonl"
    results.write_text("")
    random.seed(args.seed)
    deadline = time.monotonic() + args.max_minutes * 60

    client = CedaClient(delay=1.0, timeout=60)
    client._request.retry.stop = stop_after_attempt(1)
    slow = CedaClient(delay=1.0, timeout=150)  # for the window-size test only
    slow._request.retry.stop = stop_after_attempt(1)

    districts = client.districts(args.state_id)
    dnames = {d["census_district_id"]: d["census_district_name"] for d in districts}
    names = {c["commodity_id"]: c["commodity_disp_name"] for c in client.commodities()}
    print(f"state {args.state_id}: {len(districts)} districts, {len(names)} commodities", flush=True)

    records: list[dict] = []

    class Stage:
        def __init__(self, name: str, max_fails: int, cli: CedaClient = client):
            self.name, self.max_fails, self.fails, self.cli = name, max_fails, 0, cli

        def call(self, district, commodity, window, scope=None, days=None):
            if time.monotonic() > deadline:
                raise Breaker("time budget used up")
            t = time.time()
            rec = {"stage": self.name, "scope": scope, "district": district,
                   "district_name": dnames.get(district, "ALL"), "commodity": commodity,
                   "commodity_name": names.get(commodity), "days": days}
            try:
                rows = self.cli.prices(args.state_id, district, commodity, *window, "d")
                self.fails = 0
                rec["rows"] = len(rows)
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

    def run(fn) -> None:
        try:
            fn()
        except Breaker as why:
            print(f"stopping stage early: {why}", flush=True)

    def active_state_crops() -> list[int]:
        out = {}
        for r in records:
            if r["stage"] == "A" and "error" not in r and r["rows"] > 0:
                out[r["commodity"]] = r["rows"]
        return [c for c, _ in sorted(out.items(), key=lambda kv: -kv[1])]

    def stage_a() -> None:
        st = Stage("A", 8)
        for c in names:
            st.call(0, c, SCAN)
        print(f"A done: {len(active_state_crops())} active crops", flush=True)

    def window_test(district: int, crop: int, scope: str) -> None:
        st = Stage("W", 2, slow)
        for days in WINDOW_DAYS:
            rec = st.call(district, crop, (LAST_DAY - timedelta(days=days), LAST_DAY),
                          scope=scope, days=days)
            if "error" in rec or rec["secs"] > 90:
                break  # bigger windows will not be better

    def stage_w_state() -> None:
        crops = active_state_crops()
        if crops:
            window_test(0, crops[0], "state")
        print("W (state) done", flush=True)

    def stage_d() -> None:
        st = Stage("D", 12)
        pairs = [(d["census_district_id"], c) for d in districts for c in active_state_crops()]
        random.shuffle(pairs)  # partial results stay representative if the budget runs out
        for i, (did, c) in enumerate(pairs, 1):
            st.call(did, c, SCAN)
            if i % 200 == 0:
                print(f"D {i}/{len(pairs)}", flush=True)
        print("D done", flush=True)

    def stage_w_district() -> None:
        best = [r for r in records if r["stage"] == "D" and "error" not in r and r["rows"] > 0]
        if best:
            top = max(best, key=lambda r: r["rows"])
            window_test(top["district"], top["commodity"], "district")
        print("W (district) done", flush=True)

    for fn in (stage_a, stage_w_state, stage_d, stage_w_district):
        run(fn)

    summary = summarize(records)
    summary["largest_window_days_ok"] = {
        s: largest_window_ok(summary["w"], s) for s in ("state", "district")}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    md = to_markdown(summary, f"Discovery (state_id={args.state_id})")
    md += f"\nLargest window answered quickly: {summary['largest_window_days_ok']}\n"
    (out_dir / "summary.md").write_text(md)
    print(md, flush=True)


if __name__ == "__main__":
    main()
