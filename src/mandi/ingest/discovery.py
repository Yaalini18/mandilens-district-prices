"""Summaries for the discovery run: which crops are active, how big a window works, which
(district, crop) pairs have data. Pure functions so they are easy to test."""
from __future__ import annotations

import statistics
from collections import Counter


def _ok(rs: list[dict]) -> list[dict]:
    return [r for r in rs if "error" not in r]


def summarize(records: list[dict]) -> dict:
    a = [r for r in records if r["stage"] == "A"]
    w = [r for r in records if r["stage"] == "W"]
    d = [r for r in records if r["stage"] == "D"]

    active_crops = {}
    for r in _ok(a):
        if r["rows"] > 0:
            active_crops[r["commodity_name"]] = r["rows"]

    pairs = [r for r in _ok(d) if r["rows"] > 0]
    per_district = Counter(r["district_name"] for r in pairs)
    per_crop = Counter(r["commodity_name"] for r in pairs)
    all_secs = [r["secs"] for r in records if "secs" in r]

    return {
        "a": {"requests": len(a), "failed": len(a) - len(_ok(a)),
              "active_crops": len(active_crops), "crops": active_crops},
        "w": [{k: r.get(k) for k in ("scope", "commodity_name", "days", "rows", "secs", "error")}
              for r in w],
        "d": {"requests": len(d), "failed": len(d) - len(_ok(d)), "answered": len(_ok(d)),
              "active_pairs": len(pairs),
              "share_active": (len(pairs) / len(_ok(d))) if _ok(d) else None,
              "per_district": dict(per_district.most_common()),
              "top_crops_by_districts": per_crop.most_common(15),
              "median_rows_per_active_pair": statistics.median([r["rows"] for r in pairs])
              if pairs else None},
        "median_secs": statistics.median(all_secs) if all_secs else None,
        "max_secs": max(all_secs) if all_secs else None,
        "active_pairs": [
            {"district": r["district"], "district_name": r["district_name"],
             "commodity": r["commodity"], "commodity_name": r["commodity_name"], "rows": r["rows"]}
            for r in pairs
        ],
    }


def largest_window_ok(w: list[dict], scope: str, max_secs: float = 60.0) -> int | None:
    """Largest window (days) that answered without error in a sensible time, for one scope."""
    good = [r["days"] for r in w if r["scope"] == scope and not r["error"]
            and r["secs"] is not None and r["secs"] <= max_secs]
    return max(good) if good else None


def to_markdown(s: dict, title: str) -> str:
    o = [f"## {title}", ""]
    a, d = s["a"], s["d"]
    o.append("### A: active crops at state level (last 14 days)")
    o.append(f"- {a['requests']} requests, {a['failed']} failed, **{a['active_crops']}** crops active")
    o += ["", "### W: how big a window works?", "",
          "| scope | crop | days | rows | secs | result |", "|---|---|---|---|---|---|"]
    for r in s["w"]:
        o.append(f"| {r['scope']} | {r['commodity_name']} | {r['days']} | {r['rows']} | "
                 f"{r['secs']} | {r['error'] or 'ok'} |")
    o += ["", "### D: which (district, crop) pairs have data (last 14 days)", ""]
    o.append(f"- {d['requests']} requests, {d['failed']} failed, {d['answered']} answered")
    if d["share_active"] is not None:
        o.append(f"- **{d['active_pairs']} active pairs** ({d['share_active']:.1%} of answered)")
        o.append(f"- Median rows per active pair in the window: {d['median_rows_per_active_pair']}")
        o += ["", "| district | active crops |", "|---|---|"]
        o += [f"| {k} | {v} |" for k, v in d["per_district"].items()]
        o.append("")
        o.append("- Crops present in the most districts: "
                 + ", ".join(f"{n} ({c})" for n, c in d["top_crops_by_districts"]))
    else:
        o.append("- **No district request was answered.**")
    med, mx = s["median_secs"], s["max_secs"]
    o += ["", f"Request time: median {med:.1f}s, max {mx:.1f}s" if med is not None
          else "No request completed."]
    o.append("")
    o.append(
        "_'Active' means data in the 14-day window ending 2025-10-30. A failed request "
        "is not the same as 'no data'._"
    )
    return "\n".join(o) + "\n"
