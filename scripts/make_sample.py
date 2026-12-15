"""Regenerate the committed synthetic sample:  uv run python scripts/make_sample.py"""
import shutil
from pathlib import Path

from mandi.sample import write_bronze

root = Path("sample/bronze")
shutil.rmtree(root, ignore_errors=True)
write_bronze(root)
print("wrote", root)
