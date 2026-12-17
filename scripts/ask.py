"""Ask a question about the prices in plain English (needs a local model server running).

    uv run python scripts/ask.py --db serving.duckdb "Which district had the highest Maize price in 2025?"

Start a model server first, for example (see README):
    python -m llama_cpp.server --model model.gguf --host 127.0.0.1 --port 8080
"""
import argparse
from pathlib import Path

from mandi.ai.engine import QueryEngine
from mandi.ai.llm import OpenAICompatLLM
from mandi.ai.text2sql import answer


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question")
    ap.add_argument("--db", required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8080")
    ap.add_argument("--model", default="local")
    args = ap.parse_args()

    engine = QueryEngine(Path(args.db))
    a = answer(args.question, OpenAICompatLLM(args.url, args.model), engine,
               engine.distinct("dim_district", "district"),
               engine.distinct("dim_commodity", "commodity"))
    print("SQL:", a.sql or "(none)")
    if not a.ok:
        raise SystemExit(f"Could not answer: {a.error}")
    print("repaired after an error" if a.attempts else "")
    print(" | ".join(a.result.columns))
    for row in a.result.rows[:20]:
        print(" | ".join("" if v is None else str(v) for v in row))
    if len(a.result.rows) > 20:
        print(f"... {len(a.result.rows)} rows in total, showing 20")


if __name__ == "__main__":
    main()
