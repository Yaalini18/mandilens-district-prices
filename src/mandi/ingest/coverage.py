"""Turn raw probe records into numbers and a readable summary (pure functions, easy to test)."""
from __future__ import annotations

import math
import statistics


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion k/n. Better than +/- sqrt(p(1-p)/n) when p is small."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def _pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(q * len(s)))]


def summarize(records: list[dict], total_pairs: int) -> dict:
    a = [r for r in records if r["phase"] == "A"]
    b = [r for r in records if r["phase"] == "B"]
    a_ok = [r for r in a if "error" not in r]
    b_ok = [r for r in b if "error" not in r]
    b_with = [r for r in b_ok if r["rows"] > 0]
    years = [r["year"] for r in a_ok if r["rows"] > 0]
    share = len(b_with) / len(b_ok) if b_ok else None
    lo, hi = wilson_interval(len(b_with), len(b_ok))
    secs = [r["secs"] for r in records if "secs" in r]
    return {
        "total_pairs": total_pairs,
        "a_requests": len(a), "a_failed": len(a) - len(a_ok),
        "earliest_year_with_data": min(years) if years else None,
        "b_requests": len(b), "b_failed": len(b) - len(b_ok),
        "b_answered": len(b_ok), "b_with_data": len(b_with),
        "share_with_data": share, "share_ci": (lo, hi) if b_ok else None,
        "est_active_pairs": (round(lo * total_pairs), round(share * total_pairs),
                             round(hi * total_pairs)) if share is not None else None,
        "median_rows_when_present": statistics.median([r["rows"] for r in b_with]) if b_with else None,
        "median_secs": statistics.median(secs) if secs else None,
        "p90_secs": _pct(secs, 0.9),
    }


def to_markdown(s: dict, window: str = "2025-09-01 to 2025-10-30") -> str:
    def f(v, fmt="{}"):
        return "n/a" if v is None else fmt.format(v)

    out = ["## Coverage probe", ""]
    out.append(f"- Possible (district x commodity) pairs: **{s['total_pairs']:,}**")
    out.append(
        f"- Phase A (history depth, one busy pair): {s['a_requests']} requests, "
        f"{s['a_failed']} failed; earliest year with data: **{f(s['earliest_year_with_data'])}**"
    )
    out.append(
        f"- Phase B (random pairs, window {window}): {s['b_requests']} requests, "
        f"{s['b_failed']} failed, {s['b_answered']} answered"
    )
    if s["share_with_data"] is not None:
        lo, hi = s["share_ci"]
        e_lo, e_mid, e_hi = s["est_active_pairs"]
        out.append(
            f"- Pairs with data in that window: {s['b_with_data']}/{s['b_answered']} = "
            f"**{s['share_with_data']:.1%}** (95% CI {lo:.1%} to {hi:.1%})"
        )
        out.append(f"- Estimated active pairs: **~{e_mid:,}** (range {e_lo:,} to {e_hi:,})")
        out.append(f"- Median rows per active pair in the window: {f(s['median_rows_when_present'])}")
    else:
        out.append("- **No phase B request was answered, so there is no coverage estimate.**")
    out.append(
        f"- Request time: median {f(s['median_secs'], '{:.1f}')}s, "
        f"90th percentile {f(s['p90_secs'], '{:.1f}')}s"
    )
    out.append("")
    out.append(
        "_Active means: has data in the window above, not 'ever had data'. "
        "Estimates assume the sample is random and the server answered honestly._"
    )
    return "\n".join(out) + "\n"
