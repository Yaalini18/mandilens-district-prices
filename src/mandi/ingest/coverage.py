"""Turn raw probe records into numbers and a readable summary (pure functions, easy to test)."""
from __future__ import annotations

import statistics


def _ok(records: list[dict]) -> list[dict]:
    return [r for r in records if "error" not in r]


def _stage(records: list[dict], name: str) -> list[dict]:
    return [r for r in records if r["stage"] == name]


def summarize(records: list[dict]) -> dict:
    s1, s2, s3 = (_stage(records, n) for n in ("S1", "S2", "S3"))
    secs = [r["secs"] for r in records if "secs" in r]

    active: dict[str, int] = {}  # commodity name -> max rows seen in the scan window
    for r in _ok(s2):
        if r["rows"] > 0:
            active[r["commodity_name"]] = max(active.get(r["commodity_name"], 0), r["rows"])

    years: dict[str, list[int]] = {}
    for r in _ok(s3):
        if r["rows"] > 0:
            years.setdefault(r["commodity_name"], []).append(r["year"])

    return {
        "s1": [
            {k: r.get(k) for k in ("label", "commodity_name", "rows", "distinct_districts",
                                   "keys", "error", "secs")}
            for r in s1
        ],
        "s2": {
            "mode": s2[0]["mode"] if s2 else None,
            "requests": len(s2), "failed": len(s2) - len(_ok(s2)), "answered": len(_ok(s2)),
            "active_commodities": len(active),
            "top_active": sorted(active.items(), key=lambda kv: -kv[1])[:15],
        },
        "s3": {
            "requests": len(s3), "failed": len(s3) - len(_ok(s3)),
            "earliest_year_with_data": min((y for ys in years.values() for y in ys), default=None),
            "years_with_data": {k: sorted(v) for k, v in years.items()},
        },
        "median_secs": statistics.median(secs) if secs else None,
        "max_secs": max(secs) if secs else None,
    }


def to_markdown(s: dict, title: str = "Coverage probe") -> str:
    out = [f"## {title}", "", "### S1: what does one request return?", ""]
    out.append("| variant | commodity | rows | districts in response | result | secs |")
    out.append("|---|---|---|---|---|---|")
    for r in s["s1"]:
        result = r["error"] or "ok"
        out.append(f"| {r['label']} | {r['commodity_name']} | {r['rows']} | "
                   f"{r['distinct_districts']} | {result} | {r['secs']} |")
    s2, s3 = s["s2"], s["s3"]
    out += ["", f"### S2: which commodities are active (mode: {s2['mode']})", ""]
    out.append(f"- {s2['requests']} requests, {s2['failed']} failed, {s2['answered']} answered")
    out.append(f"- Commodities with data in the last-14-days window: **{s2['active_commodities']}**")
    if s2["top_active"]:
        out.append("- Most rows: " + ", ".join(f"{n} ({r})" for n, r in s2["top_active"]))
    out += ["", "### S3: how far back does the history go?", ""]
    out.append(f"- {s3['requests']} requests, {s3['failed']} failed")
    out.append(f"- Earliest year with data: **{s3['earliest_year_with_data'] or 'n/a'}**")
    for name, ys in s3["years_with_data"].items():
        out.append(f"- {name}: data in {len(ys)} sampled years ({ys[0]} to {ys[-1]})")
    med, mx = s["median_secs"], s["max_secs"]
    out += ["", f"Request time: median {med:.1f}s, max {mx:.1f}s" if med is not None
            else "No request completed."]
    out.append("")
    out.append(
        "_Windows are short samples (7 or 14 days), so 'has data' means data in that window, "
        "not 'ever had data'. A failed request is not the same as 'no data'._"
    )
    return "\n".join(out) + "\n"
