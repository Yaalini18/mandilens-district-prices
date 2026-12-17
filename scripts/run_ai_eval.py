"""Score a local model on the 30 gold questions.

    uv run python scripts/run_ai_eval.py --db serving.duckdb --url http://127.0.0.1:8080 \
        --label qwen-1.5b --out eval/results-sample.json
"""
import argparse
import json
from pathlib import Path

from mandi.ai import evaluate as ev
from mandi.ai.engine import QueryEngine
from mandi.ai.llm import OpenAICompatLLM


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default="local")
    ap.add_argument("--label", required=True)
    ap.add_argument("--questions", default="eval/questions.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repairs", type=int, default=1)
    args = ap.parse_args()

    engine = QueryEngine(Path(args.db))
    districts = engine.distinct("dim_district", "district")
    crops = engine.distinct("dim_commodity", "commodity")
    questions = json.loads(Path(args.questions).read_text())
    records = ev.evaluate(questions, OpenAICompatLLM(args.url, args.model), engine, districts,
                          crops, args.repairs)
    summary = ev.summarize(records)
    Path(args.out).write_text(json.dumps({"label": args.label, "summary": summary,
                                          "records": records}, indent=1))
    print(args.label, json.dumps(summary))


if __name__ == "__main__":
    main()
