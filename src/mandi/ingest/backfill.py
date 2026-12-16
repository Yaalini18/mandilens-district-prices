"""Bronze-layer downloader: fetch each series once, keep the response untouched, remember progress.

Layout under the bronze root:
    manifest.jsonl          one line per attempt: key, status (ok | empty | error), rows, secs ...
    data/part-<run>.jsonl   one line per successful response: request details + raw rows
A series is "done" once its latest manifest line says ok or empty. Errors are retried next run.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

from mandi.ingest.client import CedaClient

DONE = {"ok", "empty"}


@dataclass(frozen=True)
class Series:
    endpoint: str  # "prices" or "quantities"
    state_id: int
    district_id: int  # 0 = whole state
    commodity_id: int

    @property
    def key(self) -> str:
        return f"{self.endpoint}|{self.state_id}|{self.district_id}|{self.commodity_id}"


class Bronze:
    def __init__(self, root: Path, run_id: str) -> None:
        self.root = root
        self.manifest = root / "manifest.jsonl"
        self.part = root / "data" / f"part-{run_id}.jsonl"
        self.part.parent.mkdir(parents=True, exist_ok=True)

    def latest(self) -> dict[str, dict]:
        """Latest manifest entry per key (later lines override earlier ones)."""
        out: dict[str, dict] = {}
        if self.manifest.exists():
            for line in self.manifest.read_text().splitlines():
                if line.strip():
                    rec = json.loads(line)
                    out[rec["key"]] = rec
        return out

    def record(self, s: Series, start: date, end: date, rows: list[dict] | None,
               error: str | None, secs: float) -> str:
        status = "error" if error else ("ok" if rows else "empty")
        now = datetime.now(UTC).isoformat(timespec="seconds")
        entry = {"key": s.key, "endpoint": s.endpoint, "state_id": s.state_id,
                 "district_id": s.district_id, "commodity_id": s.commodity_id,
                 "start": start.isoformat(), "end": end.isoformat(), "status": status,
                 "rows": len(rows) if rows else 0, "secs": round(secs, 1), "fetched_at": now,
                 "error": error}
        if rows:  # write data first, so a manifest line never points at missing data
            with self.part.open("a") as f:
                f.write(json.dumps({"key": s.key, "fetched_at": now, "data": rows}) + "\n")
        with self.manifest.open("a") as f:
            f.write(json.dumps(entry) + "\n")
        return status


def plan_prices(state_id: int, district_ids: Iterable[int], commodity_ids: Iterable[int]
                ) -> list[Series]:
    """State-level series first (cheap, most useful), then every (district, commodity)."""
    commodities = list(commodity_ids)
    plan = [Series("prices", state_id, 0, c) for c in commodities]
    plan += [Series("prices", state_id, d, c) for d in district_ids for c in commodities]
    return plan


def prune_to_active_crops(plan: list[Series], bronze: Bronze) -> list[Series]:
    """Drop district series whose crop is empty at state level.

    The state-level series (district_id 0) aggregates every district, so if it is empty for the
    whole history, no district can have data. Checked on the real Tamil Nadu download: of 1,341
    district series with data, none belonged to a crop that was empty at state level.
    """
    state_empty = {e["commodity_id"] for e in bronze.latest().values()
                   if e["endpoint"] == "prices" and e["district_id"] == 0
                   and e["status"] == "empty"}
    return [s for s in plan if s.district_id == 0 or s.commodity_id not in state_empty]


def plan_quantities(bronze: Bronze) -> list[Series]:
    """Arrivals are only requested where prices exist: no point asking about empty series."""
    return [Series("quantities", e["state_id"], e["district_id"], e["commodity_id"])
            for e in bronze.latest().values() if e["endpoint"] == "prices" and e["status"] == "ok"]


def run(client: CedaClient, bronze: Bronze, plan: list[Series], start: date, end: date,
        deadline: float, max_consecutive_errors: int = 15,
        log: Callable[[str], None] = print) -> Counter:
    """Download every not-yet-done series in `plan`. Returns counts by status for this call."""
    done = {k for k, e in bronze.latest().items() if e["status"] in DONE}
    todo = [s for s in plan if s.key not in done]
    log(f"{len(plan)} in plan, {len(plan) - len(todo)} already done, {len(todo)} to fetch")
    counts: Counter = Counter()
    streak = 0
    for i, s in enumerate(todo, 1):
        if time.monotonic() > deadline:
            log("time budget used up: stopping, next run resumes")
            break
        call = client.prices if s.endpoint == "prices" else client.quantities
        t = time.time()
        rows, error = None, None
        try:
            rows = call(s.state_id, s.district_id, s.commodity_id, start, end)
        except Exception as exc:  # noqa: BLE001 - record and carry on; retried next run
            error = f"{type(exc).__name__}: {exc}"[:200]
        status = bronze.record(s, start, end, rows, error, time.time() - t)
        counts[status] += 1
        streak = streak + 1 if status == "error" else 0
        if streak >= max_consecutive_errors:
            log(f"{streak} errors in a row: server unhappy, stopping, next run resumes")
            break
        if i % 100 == 0:
            log(f"{i}/{len(todo)}  {dict(counts)}")
    return counts


def summarize_bronze(root: Path) -> dict:
    bronze = Bronze(root, "summary")
    by_endpoint: dict[str, dict] = {}
    for e in bronze.latest().values():
        d = by_endpoint.setdefault(e["endpoint"], {"series": Counter(), "rows": 0})
        d["series"][e["status"]] += 1
        d["rows"] += e["rows"]
    dates: dict[str, list[str]] = {}
    for part in sorted((root / "data").glob("part-*.jsonl")):
        for line in part.read_text().splitlines():
            rec = json.loads(line)
            ep = rec["key"].split("|")[0]
            ts = [r["t"] for r in rec["data"] if "t" in r]
            if ts:
                lo, hi = min(ts), max(ts)
                cur = dates.setdefault(ep, [lo, hi])
                cur[0], cur[1] = min(cur[0], lo), max(cur[1], hi)
    for ep, d in by_endpoint.items():
        d["series"] = dict(d["series"])
        d["first_date"], d["last_date"] = dates.get(ep, [None, None])
    return by_endpoint


def to_markdown(summary: dict, title: str) -> str:
    o = [f"## {title}", ""]
    for ep, d in sorted(summary.items()):
        o.append(f"- **{ep}**: series {d['series']}, **{d['rows']:,} rows**, "
                 f"dates {d['first_date']} to {d['last_date']}")
    if not summary:
        o.append("- nothing downloaded yet")
    return "\n".join(o) + "\n"
