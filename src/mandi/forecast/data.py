"""Load the exported weekly Parquet (see scripts/export_weekly.py) into the shape the models use."""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def load(weekly: Path, level: str) -> pd.DataFrame:
    """level = 'district' or 'state'. Columns: series_id, crop_id, district_id, week, y, qty, commodity."""
    df = pd.read_parquet(weekly / level)
    df["week"] = pd.to_datetime(df["week"])
    df["district_id"] = df["district_id"].fillna(0).astype(int)
    df["series_id"] = df["district_id"].astype(str) + "|" + df["commodity_id"].astype(str)
    return df.rename(columns={"avg_modal": "y", "total_qty": "qty", "commodity_id": "crop_id"})
