"""Fail if raw data could be published by accident: tracked files under data/, parquet files,
or anything larger than 2 MB.   uv run python scripts/check_repo_hygiene.py"""
import subprocess
import sys
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024


def find_problems(files: list[tuple[str, int]]) -> list[str]:
    problems = []
    for path, size in files:
        if path.startswith(("data/", "private-data/")) or path.endswith((".parquet", ".tar.gz")):
            problems.append(f"{path}: raw/derived data must not be tracked")
        elif size > MAX_BYTES:
            problems.append(f"{path}: {size / 1e6:.1f} MB is over the {MAX_BYTES / 1e6:.0f} MB limit")
    return problems


def ignored_sample_files(repo: Path) -> list[str]:
    """Files under sample/ that git would silently leave out (the sample must be complete)."""
    out = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard",
                          "--", "sample"], capture_output=True, text=True, check=True, cwd=repo)
    return [f"{n}: sample file is git-ignored, so it would be missing from the repo"
            for n in out.stdout.splitlines()]


def main() -> None:
    names = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                           check=True).stdout.splitlines()
    files = [(n, Path(n).stat().st_size) for n in names if Path(n).is_file()]
    problems = find_problems(files) + ignored_sample_files(Path.cwd())
    print("\n".join(problems) if problems else f"hygiene ok ({len(files)} tracked files)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
