"""Talk to any OpenAI-compatible chat endpoint (llama.cpp server, Ollama, vLLM, LM Studio...)."""
from __future__ import annotations

import os
from typing import Protocol

import httpx


class LLM(Protocol):
    def complete(self, messages: list[dict]) -> str: ...


class OpenAICompatLLM:
    """Greedy decoding (temperature 0) so a question gets the same answer every time."""

    def __init__(self, base_url: str = "http://127.0.0.1:8080", model: str = "local",
                 api_key: str | None = None, max_tokens: int = 400, timeout: float = 180.0,
                 transport: httpx.BaseTransport | None = None):
        self.base_url, self.model, self.max_tokens = base_url.rstrip("/"), model, max_tokens
        headers = {}
        key = api_key or os.environ.get("LLM_API_KEY")
        if key:
            headers["Authorization"] = f"Bearer {key}"
        self.client = httpx.Client(timeout=timeout, headers=headers, transport=transport)

    def complete(self, messages: list[dict]) -> str:
        r = self.client.post(f"{self.base_url}/v1/chat/completions", json={
            "model": self.model, "messages": messages, "temperature": 0,
            "max_tokens": self.max_tokens})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
