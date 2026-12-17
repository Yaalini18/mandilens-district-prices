"""Where the app finds its data and its model. All settings come from environment variables."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from mandi.ai.engine import QueryEngine, build_serving_db_from_csv
from mandi.ai.llm import OpenAICompatLLM
from mandi.api.service import PriceService


def find_repo() -> Path:
    """The folder holding sample/ and eval/: MANDI_REPO if set, else the working directory (the repo
    root for `streamlit run`, Docker and Streamlit Cloud), else next to the source tree."""
    env = os.environ.get("MANDI_REPO")
    if env:
        return Path(env)
    if (Path.cwd() / "sample" / "gold").exists():
        return Path.cwd()
    return Path(__file__).resolve().parents[3]


REPO = find_repo()
SAMPLE_LABEL = "Synthetic sample data: random numbers shaped like the real thing, not real prices"


def open_service() -> PriceService:
    """MANDI_DB points at a serving database (e.g. the private real one); otherwise the committed
    synthetic sample is loaded from CSV into a temporary database."""
    db = os.environ.get("MANDI_DB")
    if db:
        return PriceService(QueryEngine(Path(db)), os.environ.get("MANDI_SOURCE", "Private data"))
    csv_dir = Path(os.environ.get("MANDI_SAMPLE_DIR", REPO / "sample" / "gold"))
    target = Path(tempfile.mkdtemp(prefix="mandilens-")) / "sample.duckdb"
    build_serving_db_from_csv(csv_dir, target)
    return PriceService(QueryEngine(target), SAMPLE_LABEL)


def open_llm() -> OpenAICompatLLM | None:
    """The "Ask" feature needs a model server; without MANDI_LLM_URL it is switched off."""
    url = os.environ.get("MANDI_LLM_URL")
    return OpenAICompatLLM(url, os.environ.get("MANDI_LLM_MODEL", "local")) if url else None
