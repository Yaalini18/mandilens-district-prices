"""FastAPI backend: price series, district comparison, and the optional "ask your data" endpoint."""
from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable

import duckdb
import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from mandi.ai.sqlguard import UnsafeSQL
from mandi.ai.text2sql import Answer, answer
from mandi.api.service import FREQS, NotFound, PriceService, summarize

ASK_LIMIT, ASK_WINDOW_S = 10, 60.0


class RateLimiter:
    """At most `limit` calls per `window_s` seconds per client (in memory; one process)."""

    def __init__(self, limit: int, window_s: float, clock: Callable[[], float] = time.monotonic):
        self.limit, self.window_s, self.clock = limit, window_s, clock
        self.calls: dict[str, deque] = defaultdict(deque)

    def allow(self, who: str) -> bool:
        now, q = self.clock(), self.calls[who]
        while q and now - q[0] > self.window_s:
            q.popleft()
        if len(q) >= self.limit:
            return False
        q.append(now)
        return True


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=300)


def create_app(service: PriceService, ask_fn: Callable[[str], Answer] | None = None,
               limiter: RateLimiter | None = None) -> FastAPI:
    app = FastAPI(title="MandiLens API", version="0.1.0",
                  description="Crop price series for Tamil Nadu. " + service.source)
    limiter = limiter or RateLimiter(ASK_LIMIT, ASK_WINDOW_S)

    def guarded(fn):
        try:
            return fn()
        except NotFound as err:
            raise HTTPException(404, str(err)) from err
        except ValueError as err:
            raise HTTPException(422, str(err)) from err

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "ask_enabled": ask_fn is not None}

    @app.get("/meta")
    def meta() -> dict:
        return service.meta()

    @app.get("/available")
    def available(district: str | None = None, crop: str | None = None) -> dict:
        return {"items": guarded(lambda: service.available(district, crop))}

    @app.get("/prices")
    def prices(crop: str, district: str | None = None, start: str | None = None,
               end: str | None = None, freq: str = Query("weekly", description=" | ".join(FREQS))):
        table = guarded(lambda: service.series(crop, district, start, end, freq))
        return {"crop": crop, "district": district or "Tamil Nadu (state level)", "freq": freq,
                "summary": summarize(table), "rows": table.records()}

    @app.get("/compare")
    def compare(crop: str, start: str | None = None, end: str | None = None):
        table = guarded(lambda: service.compare(crop, start, end))
        return {"crop": crop, "rows": table.records()}

    @app.post("/ask")
    def ask(body: AskRequest, request: Request):
        if ask_fn is None:
            raise HTTPException(503, "The ask feature is off: no model server is configured.")
        who = request.client.host if request.client else "unknown"
        if not limiter.allow(who):
            raise HTTPException(429, f"Too many questions: {ASK_LIMIT} per minute.")
        try:
            a = ask_fn(body.question)
        except (UnsafeSQL, duckdb.Error) as err:  # should be handled inside answer(); belt and braces
            raise HTTPException(400, str(err)[:300]) from err
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as err:  # server down / bad reply
            raise HTTPException(502, f"The model server failed: {type(err).__name__}") from err
        if not a.ok:
            raise HTTPException(400, f"Could not answer: {a.error}")
        return {"question": a.question, "sql": a.sql, "columns": a.result.columns,
                "rows": [list(r) for r in a.result.rows], "repaired": bool(a.attempts)}

    return app


def make_ask_fn(service: PriceService, llm) -> Callable[[str], Answer]:
    return lambda q: answer(q, llm, service.engine, service.districts, service.crops)


def app_from_env() -> FastAPI:
    """uvicorn --factory mandi.api.app:app_from_env"""
    from mandi.api.config import open_llm, open_service

    service, llm = open_service(), open_llm()
    return create_app(service, make_ask_fn(service, llm) if llm else None)
