import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "hygiene", Path(__file__).resolve().parents[1] / "scripts" / "check_repo_hygiene.py")
hygiene = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hygiene)


def test_flags_data_dirs_parquet_and_big_files():
    probs = hygiene.find_problems([
        ("data/bronze/manifest.jsonl", 10), ("x/y.parquet", 10), ("big.txt", 3_000_000),
        ("sample/bronze/manifest.jsonl", 5_000), ("src/mandi/a.py", 100)])
    assert len(probs) == 3
    assert not any("sample" in p or "a.py" in p for p in probs)
