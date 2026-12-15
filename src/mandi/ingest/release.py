"""Fetch the bronze snapshot published as a GitHub Release asset and verify its checksum."""
from __future__ import annotations

import hashlib
import tarfile
from pathlib import Path

import httpx

DEFAULT_REPO = "Yaalini18/mandilens-district-prices"


def asset_name(state_id: int) -> str:
    return f"bronze-state{state_id}.tar.gz"


def tag_name(state_id: int) -> str:
    return f"data-bronze-state{state_id}"


def parse_sha256(text: str) -> str:
    """First field of a `sha256sum` line."""
    return text.split()[0].lower()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fetch(state_id: int, dest: Path, repo: str = DEFAULT_REPO,
          client: httpx.Client | None = None) -> Path:
    """Download the release asset into `dest`, check its sha256, unpack to `dest`/bronze."""
    base = f"https://github.com/{repo}/releases/download/{tag_name(state_id)}"
    name = asset_name(state_id)
    dest.mkdir(parents=True, exist_ok=True)
    http = client or httpx.Client(follow_redirects=True, timeout=300)
    expected = parse_sha256(http.get(f"{base}/{name}.sha256").raise_for_status().text)
    archive = dest / name
    with http.stream("GET", f"{base}/{name}") as resp:
        resp.raise_for_status()
        with archive.open("wb") as f:
            for chunk in resp.iter_bytes():
                f.write(chunk)
    actual = sha256_file(archive)
    if actual != expected:
        archive.unlink()
        raise ValueError(f"checksum mismatch for {name}: expected {expected}, got {actual}")
    with tarfile.open(archive) as tar:
        tar.extractall(dest, filter="data")  # 'data' filter refuses paths outside dest
    archive.unlink()
    return dest / "bronze"
