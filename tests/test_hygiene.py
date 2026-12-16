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


def test_detects_git_ignored_sample_files(tmp_path):
    import subprocess

    ignored_sample_files = hygiene.ignored_sample_files
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("data/\n")  # unanchored: also hides sample/x/data/
    (tmp_path / "sample" / "x" / "data").mkdir(parents=True)
    (tmp_path / "sample" / "x" / "data" / "part.jsonl").write_text("{}")
    assert len(ignored_sample_files(tmp_path)) == 1
    (tmp_path / ".gitignore").write_text("/data/\n")  # anchored: the sample is visible again
    assert ignored_sample_files(tmp_path) == []
