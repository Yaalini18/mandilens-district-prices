"""Which series have enough steady history to forecast honestly."""
from __future__ import annotations

import pandas as pd


def series_stats(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("series_id")["week"].agg(first="min", last="max", observed="count")
    g["span_weeks"] = (g["last"] - g["first"]).dt.days // 7 + 1
    g["fill"] = g["observed"] / g["span_weeks"]
    return g


def select_series(df: pd.DataFrame, min_span_weeks: int, min_fill: float, last_week: pd.Timestamp,
                  active_weeks: int = 8) -> list[str]:
    """Long enough, reported often enough, and still reporting at the end of the data."""
    g = series_stats(df)
    ok = g[(g["span_weeks"] >= min_span_weeks) & (g["fill"] >= min_fill)
           & (g["last"] >= last_week - pd.Timedelta(weeks=active_weeks))]
    return sorted(ok.index)
