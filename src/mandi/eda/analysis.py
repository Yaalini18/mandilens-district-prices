"""Exploratory analysis on the weekly series. Pure pandas, so every function is testable.

Input frames: series_id, crop_id, district_id, week (Monday), y (avg modal price), qty.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from mandi.forecast.features import make_panel

# Vegetables legitimately swing 5-15x between glut and shortage; a kg <-> quintal switch is 100x.
UNIT_SWITCH = 20.0


def coverage_by_year(df: pd.DataFrame) -> pd.DataFrame:
    """How many series reported at all in each calendar year, and how many weekly observations."""
    d = df.assign(year=df["week"].dt.year)
    return d.groupby("year").agg(series=("series_id", "nunique"), weekly_obs=("y", "count"))


def unit_breaks(df: pd.DataFrame, max_move: float = UNIT_SWITCH, window: int = 8) -> pd.DataFrame:
    """Observations where a series' *level* shifts by more than `max_move` (20x) and stays there.

    Compares the median of the next `window` observations (this one included) with the median of
    the previous `window`. A single mistyped price cannot move a median, but a Rs/kg <-> Rs/quintal
    switch in the source (a 100x step that lasts for months) does.
    """
    d = df.dropna(subset=["y"]).sort_values(["series_id", "week"]).reset_index(drop=True)
    g = d.groupby("series_id")["y"]
    prev = g.transform(lambda s: s.rolling(window, min_periods=window // 2).median().shift(1))
    nxt = g.transform(lambda s: s[::-1].rolling(window, min_periods=window // 2).median()[::-1])
    ratio = nxt / prev
    out = d.loc[(ratio > max_move) | (ratio < 1 / max_move), ["series_id", "crop_id", "week"]].copy()
    out["year"] = out["week"].dt.year
    return out


def drop_extremes(df: pd.DataFrame, factor: float = 5.0, window: int = 13) -> pd.DataFrame:
    """Drop weeks more than `factor` times above/below the series' own centred rolling median.

    Short stretches in the wrong unit (a few weeks of Rs/kg inside a Rs/quintal series) are too
    short to move a 13-week median, so they stand out and are removed before averaging.
    """
    d = df.sort_values(["series_id", "week"])
    med = d.groupby("series_id")["y"].transform(
        lambda s: s.rolling(window, center=True, min_periods=window // 2).median())
    ratio = d["y"] / med
    return d[ratio.isna() | ((ratio <= factor) & (ratio >= 1 / factor))]


def seasonal_index(df: pd.DataFrame, min_weeks_per_year: int = 40) -> pd.DataFrame:
    """Typical price by calendar month relative to the year's own average (1.0 = average).

    Uses log prices minus each series-year's mean, so trend and inflation do not leak in.
    Only series-years with at least `min_weeks_per_year` observed weeks are used.
    """
    d = drop_extremes(df).assign(year=lambda x: x["week"].dt.year,
                                 month=lambda x: x["week"].dt.month, ly=lambda x: np.log(x["y"]))
    n = d.groupby(["series_id", "year"])["ly"].transform("count")
    d = d[n >= min_weeks_per_year]
    broken = unit_breaks(df)[["series_id", "year"]].drop_duplicates().assign(_b=True)
    d = d.merge(broken, on=["series_id", "year"], how="left")
    d = d[d["_b"].isna()].copy()  # series-years that contain a unit switch are left out
    d["dev"] = d["ly"] - d.groupby(["series_id", "year"])["ly"].transform("mean")
    by = d.groupby(["crop_id", "month"])["dev"].mean().unstack("month")
    return np.exp(by)


def seasonal_summary(index: pd.DataFrame) -> pd.DataFrame:
    """Peak month, trough month and peak/trough ratio per crop."""
    return pd.DataFrame({"peak_month": index.idxmax(axis=1), "trough_month": index.idxmin(axis=1),
                         "peak_to_trough": index.max(axis=1) / index.min(axis=1)})


def volatility(df: pd.DataFrame, horizon: int = 4, max_move: float = 5.0) -> pd.Series:
    """Std of the log price change over `horizon` weeks, per crop (moves beyond max_move dropped)."""
    p = make_panel(df)
    ly = np.log(p["y"])
    chg = ly - ly.groupby(p["series_id"]).shift(horizon)
    chg = chg[chg.abs() <= np.log(max_move)]
    return chg.groupby(p.loc[chg.index, "crop_id"]).std().sort_values(ascending=False)


def price_arrivals_corr(df: pd.DataFrame, max_move: float = 5.0) -> pd.Series:
    """Spearman correlation of weekly price change with weekly arrivals change, per crop.

    Economics says more arrivals tend to push prices down, so we expect negative values.
    """
    p = make_panel(df).dropna(subset=["y", "qty"])
    p = p[p["qty"] > 0]
    p = p.sort_values(["series_id", "week"])
    gap = p.groupby("series_id")["week"].diff() == pd.Timedelta(weeks=1)
    dy = np.log(p["y"]).groupby(p["series_id"]).diff()
    dq = np.log(p["qty"]).groupby(p["series_id"]).diff()
    ok = gap & dy.notna() & dq.notna() & (dy.abs() <= np.log(max_move))
    d = pd.DataFrame({"crop_id": p["crop_id"], "dy": dy, "dq": dq})[ok]
    return d.groupby("crop_id").apply(lambda g: g["dy"].corr(g["dq"], method="spearman"),
                                      include_groups=False).sort_values()


def long_run_growth(df: pd.DataFrame, min_weeks: int = 40) -> pd.Series:
    """Compound annual price growth per crop between its first and last well-covered years.

    Crops with a unit switch anywhere in their history are skipped: a 100x step would pose as
    growth.
    """
    skip = set(unit_breaks(df)["crop_id"])
    d = df[~df["crop_id"].isin(skip)].assign(year=lambda x: x["week"].dt.year)
    ok = d.groupby(["series_id", "year"])["y"].transform("count") >= min_weeks
    annual = d[ok].groupby(["crop_id", "year"])["y"].median().reset_index()
    out = {}
    for crop, g in annual.groupby("crop_id"):
        g = g.sort_values("year")
        span = g["year"].iloc[-1] - g["year"].iloc[0]
        if span >= 5:
            out[crop] = (g["y"].iloc[-1] / g["y"].iloc[0]) ** (1 / span) - 1
    return pd.Series(out, dtype=float).sort_values(ascending=False)


def district_spread(df: pd.DataFrame, min_districts: int = 5) -> pd.Series:
    """Typical gap between districts: median over weeks of (std / mean) of that week's prices."""
    d = df[df["district_id"] != 0]
    g = d.groupby(["crop_id", "week"])["y"].agg(["std", "mean", "count"])
    g = g[g["count"] >= min_districts]
    return (g["std"] / g["mean"]).groupby("crop_id").median().sort_values(ascending=False)
