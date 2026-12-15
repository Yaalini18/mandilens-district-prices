"""Download the published bronze snapshot (seconds) instead of re-fetching from CEDA (hours).

    uv run python scripts/fetch_bronze.py --state-id 33
"""
import argparse
from pathlib import Path

from mandi.ingest import backfill, release


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state-id", type=int, default=33)
    ap.add_argument("--repo", default=release.DEFAULT_REPO)
    ap.add_argument("--dest", default="data")
    args = ap.parse_args()
    root = release.fetch(args.state_id, Path(args.dest), args.repo)
    print(backfill.to_markdown(backfill.summarize_bronze(root), f"Fetched bronze to {root}"))


if __name__ == "__main__":
    main()
