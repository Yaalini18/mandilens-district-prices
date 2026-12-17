"""Question -> SQL (model) -> guard -> run, with one self-repair attempt on errors."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import duckdb

from mandi.ai.engine import QueryEngine, QueryResult
from mandi.ai.llm import LLM
from mandi.ai.prompt import build_messages
from mandi.ai.sqlguard import UnsafeSQL

FENCE = re.compile(r"```(?:sql|duckdb)?\s*(.*?)```", re.DOTALL | re.IGNORECASE)
BARE = re.compile(r"\b(with|select)\b.*", re.DOTALL | re.IGNORECASE)


def extract_sql(text: str) -> str:
    """The SQL in a model reply: the fenced block if present, else from the first SELECT/WITH."""
    m = FENCE.search(text)
    if m:
        return m.group(1).strip().rstrip(";")
    open_fence = re.search(r"```(?:sql)?\s*(.*)", text, re.DOTALL | re.IGNORECASE)  # unterminated
    if open_fence:
        return open_fence.group(1).strip().rstrip(";")
    m = BARE.search(text)
    return (m.group(0) if m else text).strip().rstrip(";")


@dataclass
class Answer:
    question: str
    ok: bool
    sql: str = ""
    result: QueryResult | None = None
    error: str = ""
    attempts: list[tuple[str, str]] = field(default_factory=list)  # (sql, error) of failed tries


def answer(question: str, llm: LLM, engine: QueryEngine, districts: list[str], crops: list[str],
           max_repairs: int = 1) -> Answer:
    messages = build_messages(question, districts, crops)
    out = Answer(question, ok=False)
    for attempt in range(max_repairs + 1):
        reply = llm.complete(messages)
        sql = extract_sql(reply)
        try:
            out.result = engine.run(sql)
            out.ok, out.sql, out.error = True, out.result.sql, ""
            return out
        except (UnsafeSQL, duckdb.Error) as err:
            out.sql, out.error = sql, str(err)[:300]
            out.attempts.append((sql, out.error))
            messages = [*messages, {"role": "assistant", "content": reply},
                        {"role": "user", "content": f"That SQL failed: {out.error}\n"
                         "Reply with a corrected single query in a ```sql block."}]
    return out
