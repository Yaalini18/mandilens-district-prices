"""Synthetic sample dataset in the *bronze* format (same files and field names as the real thing).

These are NOT real prices. Values come from a seeded random model (seasonality + noise) so the
pipeline can be run and tested by anyone without the private raw data. Defects that a cleaning
stage should handle (duplicates, x10 unit typos, spelling and whitespace variants, a failed and an
empty series) are injected on purpose; they are assumptions, not a description of the real data.
Row layouts mirror what the CEDA API returned when the real data was downloaded: state-level rows carry
state_id/state, district-level price rows carry district_id/district only, district-level
quantity rows carry both.
"""
from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

STATE_ID, STATE = 33, "Tamil Nadu"
CROPS = {4: ("Maize", 2600.0), 10: ("Groundnut", 6200.0), 23: ("Onion", 1800.0),
         78: ("Tomato", 2200.0)}
DISTRICTS = {608: "Salem", 610: "Erode", 623: "Madurai", 632: "Coimbatore"}
START, END = date(2025, 1, 1), date(2025, 10, 30)
FETCHED_AT = "2025-12-01T00:00:00+00:00"
EMPTY = (610, 10)   # Erode x Groundnut: no data
FAILED = (608, 78)  # Salem x Tomato: request failed


def _days() -> list[date]:
    return [START + timedelta(days=i) for i in range((END - START).days + 1)]


def _level_path(rng: random.Random, base: float, phase: float) -> dict[date, float]:
    x, out = 0.0, {}
    for d in _days():
        x = 0.9 * x + rng.gauss(0, 0.02)
        season = 1 + 0.15 * math.sin(2 * math.pi * d.timetuple().tm_yday / 365 + phase)
        out[d] = base * season * math.exp(x)
    return out


def generate(seed: int = 7) -> dict[str, list[dict]]:
    """Return {series_key: rows} plus special entries; deterministic for a given seed."""
    rng = random.Random(seed)
    truth: dict[tuple[int, int], dict[date, dict]] = {}
    for cid, (_, base) in CROPS.items():
        for did in DISTRICTS:
            level = _level_path(rng, base * rng.uniform(0.92, 1.08), rng.uniform(0, 6.28))
            days = {}
            for d, lv in level.items():
                if rng.random() < 0.14:  # market did not report
                    continue
                modal = lv
                days[d] = {"p_min": modal * rng.uniform(0.88, 0.97),
                           "p_max": modal * rng.uniform(1.03, 1.12), "p_modal": modal,
                           "qty": max(0.05, rng.lognormvariate(0.2, 0.7))}
            truth[(cid, did)] = days

    out: dict[str, list[dict]] = {}
    for cid, (cname, _) in CROPS.items():
        # state level: averages across the districts that reported that day
        state_p, state_q = [], []
        for d in _days():
            rows = [truth[(cid, did)][d] for did in DISTRICTS if d in truth[(cid, did)]]
            if not rows:
                continue
            n = len(rows)
            state_p.append({"t": d.isoformat(), "cmdty": cname, "state_id": STATE_ID,
                            "state": STATE, **{k: sum(r[k] for r in rows) / n
                                               for k in ("p_min", "p_max", "p_modal")}})
            state_q.append({"t": d.isoformat(), "cmdty": cname, "state_id": STATE_ID,
                            "state": STATE, "qty": sum(r["qty"] for r in rows)})
        out[f"prices|{STATE_ID}|0|{cid}"] = state_p[::-1]
        out[f"quantities|{STATE_ID}|0|{cid}"] = state_q[::-1]

        for did, dname in DISTRICTS.items():
            if (did, cid) == EMPTY:
                out[f"prices|{STATE_ID}|{did}|{cid}"] = []
                continue
            if (did, cid) == FAILED:
                continue
            pr, qt = [], []
            for d in sorted(truth[(cid, did)]):
                t = truth[(cid, did)][d]
                name = dname
                if rng.random() < 0.03:  # spelling / whitespace variants
                    name = rng.choice([dname + " ", dname.upper(), dname[:-1]])
                p = {k: round(t[k]) for k in ("p_min", "p_max", "p_modal")}
                if rng.random() < 0.003:  # unit typo
                    p = {k: v * 10 for k, v in p.items()}
                row = {"t": d.isoformat(), "cmdty": cname, "district_id": did, "district": name,
                       **p}
                pr.append(row)
                if rng.random() < 0.01:  # duplicate inside one response
                    pr.append(dict(row))
                qt.append({"t": d.isoformat(), "cmdty": cname, "state_id": STATE_ID,
                           "state": STATE, "district_id": did, "district": dname,
                           "qty": round(t["qty"], 2)})
            out[f"prices|{STATE_ID}|{did}|{cid}"] = pr[::-1]
            out[f"quantities|{STATE_ID}|{did}|{cid}"] = qt[::-1]
    return out


def write_bronze(root: Path, seed: int = 7) -> None:
    """Write manifest.jsonl and data/part-sample.jsonl in the layout of mandi.ingest.backfill."""
    series = generate(seed)
    (root / "data").mkdir(parents=True, exist_ok=True)
    manifest, parts = [], []
    keys = [f"prices|{STATE_ID}|{d}|{c}" for c in CROPS for d in (0, *DISTRICTS)]
    keys += [k.replace("prices", "quantities", 1) for k in keys if series.get(k)]
    for key in keys:
        endpoint, state_id, did, cid = key.split("|")
        rows = series.get(key)
        failed = rows is None
        status = "error" if failed else ("ok" if rows else "empty")
        manifest.append({
            "key": key, "endpoint": endpoint, "state_id": int(state_id),
            "district_id": int(did), "commodity_id": int(cid), "start": "2000-01-01",
            "end": END.isoformat(), "status": status, "rows": len(rows or []), "secs": 1.0,
            "fetched_at": FETCHED_AT,
            "error": "TransientError: synthetic failure" if failed else None})
        if rows:
            parts.append({"key": key, "fetched_at": FETCHED_AT, "data": rows})
    (root / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest))
    (root / "data" / "part-sample.jsonl").write_text(
        "".join(json.dumps(p) + "\n" for p in parts))
