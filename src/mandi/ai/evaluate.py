"""Score a model on the gold questions by comparing what the SQL returns, not how it is written."""
from __future__ import annotations

import datetime
import itertools
import math
import time
from collections import defaultdict
from decimal import Decimal

import httpx
import sqlglot

from mandi.ai.engine import QueryEngine
from mandi.ai.llm import LLM
from mandi.ai.text2sql import answer

REL_TOL, ABS_TOL = 1e-3, 0.01


def _num(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, Decimal | int | float):
        return float(v)
    return v


def _same(a, b) -> bool:
    a, b = _num(a), _num(b)
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    if isinstance(a, datetime.datetime) != isinstance(b, datetime.datetime):
        a, b = (x.date() if isinstance(x, datetime.datetime) else x for x in (a, b))
    return a == b


def _row_same(r1: tuple, r2: tuple) -> bool:
    return len(r1) == len(r2) and all(_same(x, y) for x, y in zip(r1, r2, strict=True))


def results_match(gold: list[tuple], pred: list[tuple], ordered: bool) -> bool:
    """Same rows (numbers to 0.1% or 0.01, dates as dates); order matters only if `ordered`."""
    if len(gold) != len(pred):
        return False
    if ordered:
        return all(_row_same(g, p) for g, p in zip(gold, pred, strict=True))
    unused = list(pred)
    for g in gold:
        for i, p in enumerate(unused):
            if _row_same(g, p):
                del unused[i]
                break
        else:
            return False
    return True


def results_match_lenient(gold: list[tuple], pred: list[tuple], ordered: bool) -> bool:
    """Like results_match, but extra or reordered columns are fine if the gold values are all there.

    A model that answers "rank the districts" with district AND average price is not wrong, but the
    strict rule counts it as a miss; this rule gives it credit. Rows must still match exactly.
    """
    if not gold or not pred or len(gold) != len(pred):
        return results_match(gold, pred, ordered)
    n_gold, n_pred = len(gold[0]), len(pred[0])
    if n_pred < n_gold or n_pred > 8:
        return False
    return any(
        results_match(gold, [tuple(row[c] for c in cols) for row in pred], ordered)
        for cols in itertools.permutations(range(n_pred), n_gold))


def is_ordered(sql: str) -> bool:
    """True if the gold query has a top-level ORDER BY (so row order is part of the answer)."""
    tree = sqlglot.parse_one(sql, read="duckdb")
    return tree.args.get("order") is not None


def evaluate(questions: list[dict], llm: LLM, engine: QueryEngine, districts: list[str],
             crops: list[str], max_repairs: int = 1) -> list[dict]:
    records = []
    for q in questions:
        gold = engine.run(q["gold_sql"])
        t0 = time.time()
        try:
            a = answer(q["question"], llm, engine, districts, crops, max_repairs)
            ordered = is_ordered(q["gold_sql"])
            matched = bool(a.ok and results_match(gold.rows, a.result.rows, ordered))
            lenient = bool(a.ok and results_match_lenient(gold.rows, a.result.rows, ordered))
            rec = {"ok": a.ok, "matched": matched, "matched_lenient": lenient, "sql": a.sql,
                   "error": a.error,
                   "repairs": len(a.attempts) - (0 if a.ok else 1)}
        except (httpx.HTTPError, KeyError, ValueError) as err:
            # a model-server failure counts as a miss; it must not stop the whole run
            msg = f"{type(err).__name__}: {err}"[:300]
            rec = {"ok": False, "matched": False, "matched_lenient": False, "sql": "",
                   "error": msg, "repairs": 0}
        records.append({"id": q["id"], "difficulty": q["difficulty"], "question": q["question"],
                        "secs": round(time.time() - t0, 1), **rec})
    return records


def wilson(correct: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% confidence interval for a proportion (Wilson), sensible even for small samples."""
    if total == 0:
        return 0.0, 0.0
    p = correct / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def summarize(records: list[dict]) -> dict:
    """Strict accuracy (exact columns) is the headline; lenient also accepts extra columns."""
    by = defaultdict(lambda: [0, 0, 0])
    for r in records:
        for key in ("all", r["difficulty"]):
            by[key][0] += r["matched"]
            by[key][1] += r["matched_lenient"]
            by[key][2] += 1
    out = {k: {"correct": c, "total": n, "accuracy": round(c / n, 3),
               "lenient_correct": lc, "lenient_accuracy": round(lc / n, 3)}
           for k, (c, lc, n) in by.items()}
    lo, hi = wilson(by["all"][0], by["all"][2])
    out["all"]["ci95"] = [round(lo, 3), round(hi, 3)]
    out["ran_ok"] = sum(r["ok"] for r in records)
    out["mean_secs"] = round(sum(r["secs"] for r in records) / max(len(records), 1), 1)
    return out
