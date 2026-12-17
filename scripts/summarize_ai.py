"""Markdown table from run_ai_eval result files.

    uv run python scripts/summarize_ai.py eval/results/qwen-1.5b-sample.json ...
"""
import json
import sys
from pathlib import Path

from mandi.ai.evaluate import summarize


def cell(summary: dict, group: str) -> str:
    return f"{summary[group]['correct']}/{summary[group]['total']}"


def row(path: str) -> str:
    data = json.loads(Path(path).read_text())
    s = summarize(data["records"])  # recomputed, so older result files get the newest fields
    a = s["all"]
    where = "synthetic sample" if "sample" in path else "real (private)"
    strict = f"{a['correct']}/{a['total']} ({a['accuracy']:.0%}, 95% CI {a['ci95'][0]:.0%}-{a['ci95'][1]:.0%})"
    lenient = f"{a['lenient_correct']}/{a['total']} ({a['lenient_accuracy']:.0%})"
    groups = " | ".join(cell(s, g) for g in ("easy", "medium", "hard"))
    return (f"| {data['label']} | {where} | {strict} | {lenient} | {groups} | "
            f"{s['ran_ok']}/{a['total']} | {s['mean_secs']} |")


def main() -> None:
    print("| model | data | strict | lenient | easy | medium | hard | ran without error | s/question |")
    print("|---|---|---|---|---|---|---|---|---|")
    for path in sys.argv[1:]:
        print(row(path))


if __name__ == "__main__":
    main()
