"""Median timings per variant from a benchmark results.jsonl, plus an identical-output check.

    uv run python scripts/summarize_benchmark.py results.jsonl [--baseline base]
"""
import argparse
import json
import statistics
from collections import defaultdict

REL_TOL = 1e-9  # sums of floats depend on addition order across partitions


def same_output(a: dict, b: dict) -> bool:
    """Counts and flags must match exactly; float sums within a relative 1e-9."""
    for table, fields in a.items():
        for key, va in fields.items():
            vb = b[table][key]
            is_sum = key in ("sum_price", "s", "q") or key.startswith("sum")
            if is_sum and va is not None and vb is not None:
                if abs(va - vb) > REL_TOL * max(abs(va), abs(vb), 1.0):
                    return False
            elif va != vb:
                return False
    return True


STAGES = ("silver_prices", "silver_quantities", "gold", "checks", "total")


def summarize(records: list[dict], baseline: str) -> str:
    by = defaultdict(list)
    for r in records:
        by[r["label"]].append(r)
    base_fp = by[baseline][0]["fingerprint"] if by.get(baseline) else None
    base_total = statistics.median(r["timings_s"]["total"] for r in by[baseline]) if base_fp else None
    lines = ["| variant | runs | " + " | ".join(STAGES) + " | vs baseline | same output |",
             "|---|---|" + "---|" * (len(STAGES) + 2)]
    for label, rs in by.items():
        med = {s: statistics.median(r["timings_s"][s] for r in rs) for s in STAGES}
        spread = max(r["timings_s"]["total"] for r in rs) - min(r["timings_s"]["total"] for r in rs)
        change = f"{(med['total'] / base_total - 1) * 100:+.0f}%" if base_total else "-"
        same = "yes" if base_fp and all(same_output(base_fp, r["fingerprint"]) for r in rs) else "NO"
        lines.append(f"| {label} | {len(rs)} | " + " | ".join(f"{med[s]:.1f}" for s in STAGES)
                     + f" | {change} (range {spread:.1f}s) | {same} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--baseline", default="base")
    args = ap.parse_args()
    with open(args.results) as fh:
        records = [json.loads(line) for line in fh]
    print(summarize(records, args.baseline))


if __name__ == "__main__":
    main()
