"""Weekly panel + features for "what will this series cost HORIZON weeks from now?".

Rule that matters most: a row is a *forecast origin* (week t). Every feature uses data up to and
including week t, never later. The target is the price at week t + HORIZON.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HORIZON = 4          # weeks ahead
MAX_STALE = 8        # a series' last known price is reused for at most this many empty weeks
LAGS = (1, 2, 3, 4, 8, 13, 52)
ROLLS = (4, 13, 52)

FEATURES_V1 = (
    [f"lag{k}_ratio" for k in LAGS] + [f"mean{w}_ratio" for w in ROLLS]
    + ["std13_ratio", "weeks_since_obs", "obs_share_13", "qty_ratio_13", "woy_sin", "woy_cos",
       "crop_id", "district_id", "is_state"]
)
PEER_FEATURES = ["peer_chg4", "peer_chg13", "peer_n"]
FEATURES = FEATURES_V1 + PEER_FEATURES


def make_panel(df: pd.DataFrame) -> pd.DataFrame:
    """One row per series per Monday between its first and last observed week (gaps become NaN).

    df needs: series_id, crop_id, district_id (0 for the state-level series), week, y, qty.
    """
    parts = []
    for sid, g in df.groupby("series_id", sort=True):
        g = g.drop_duplicates("week").set_index("week").sort_index()
        full = pd.date_range(g.index.min(), g.index.max(), freq="W-MON")
        r = g.reindex(full)
        r.index.name = "week"
        r["series_id"] = sid
        r["crop_id"] = int(g["crop_id"].iloc[0])
        r["district_id"] = int(g["district_id"].iloc[0])
        parts.append(r.reset_index()[["series_id", "crop_id", "district_id", "week", "y", "qty"]])
    return pd.concat(parts, ignore_index=True)


def add_features(panel: pd.DataFrame, horizon: int = HORIZON) -> pd.DataFrame:
    """Add features, baselines and the target. Only looks backwards from each row's week."""
    out = []
    for _, g in panel.groupby("series_id", sort=True):
        g = g.sort_values("week").copy()
        y = g["y"]
        idx = np.arange(len(g))
        seen = np.where(y.notna().to_numpy(), idx, np.nan)
        last_seen = pd.Series(seen, index=g.index).ffill()
        g["weeks_since_obs"] = idx - last_seen.to_numpy()
        g["base"] = y.ffill(limit=MAX_STALE)  # last known price (the "naive" forecast)
        for k in LAGS:
            g[f"lag{k}_ratio"] = np.log(y.shift(k) / g["base"])
        for w in ROLLS:
            g[f"mean{w}_ratio"] = np.log(y.rolling(w, min_periods=1).mean() / g["base"])
        g["std13_ratio"] = y.rolling(13, min_periods=3).std() / g["base"]
        g["obs_share_13"] = y.notna().astype(float).rolling(13, min_periods=1).mean()
        g["qty_ratio_13"] = np.log1p(g["qty"].rolling(13, min_periods=1).mean()) \
            - np.log1p(g["qty"].rolling(52, min_periods=1).mean())
        target_week = g["week"] + pd.Timedelta(weeks=horizon)
        woy = target_week.dt.isocalendar().week.astype(float)
        g["woy_sin"], g["woy_cos"] = np.sin(2 * np.pi * woy / 52), np.cos(2 * np.pi * woy / 52)
        g["is_state"] = int((g["district_id"] == 0).all())
        # baselines for the same target
        g["pred_naive"] = g["base"]
        g["pred_ma4"] = y.rolling(4, min_periods=1).mean().fillna(g["base"])
        g["pred_seasonal"] = y.shift(52 - horizon).fillna(g["base"])  # last year's price, else naive
        # target: known only for evaluation / training
        g["target"] = y.shift(-horizon)
        out.append(g)
    return pd.concat(out, ignore_index=True)


def add_peer_features(df: pd.DataFrame) -> pd.DataFrame:
    """What did the *other* series of the same crop do recently? (leave-one-out average)

    Uses each series' own log-price change over 4 and 13 weeks up to the origin week, so it is
    as backward-looking as every other feature. peer_n = how many peers had a value.
    """
    df = df.copy()
    ly = np.log(df["base"])
    for w in (4, 13):
        chg = ly - ly.groupby(df["series_id"]).shift(w)
        key = [df["crop_id"], df["week"]]
        tot = chg.groupby(key).transform("sum")  # NaN skipped
        cnt = chg.groupby(key).transform("count")
        own = chg.fillna(0.0)
        n_peer = cnt - chg.notna().astype(int)
        df[f"peer_chg{w}"] = ((tot - own) / n_peer).where(n_peer > 0)
        if w == 4:
            df["peer_n"] = n_peer
    return df


def build_features(df: pd.DataFrame, horizon: int = HORIZON) -> pd.DataFrame:
    """Raw weekly rows -> panel on a full weekly grid -> own-series + peer features + target."""
    return add_peer_features(add_features(make_panel(df), horizon))


MAX_JUMP = 5.0  # a 4-week move beyond 5x either way is a unit change (kg vs quintal), not a price move


def usable(df: pd.DataFrame, max_jump: float = MAX_JUMP) -> pd.DataFrame:
    """Rows where we can forecast (a recent price exists) and check the answer.

    Rows whose answer is more than `max_jump` times (or under 1/max_jump of) the last known price
    are dropped for every model alike: in the real data those are source unit switches
    (e.g. Rs/kg to Rs/quintal, a 100x step), which no model can or should be asked to predict.
    """
    ok = df[df["base"].notna() & df["target"].notna() & (df["target"] > 0)]
    ratio = ok["target"] / ok["base"]
    return ok[(ratio <= max_jump) & (ratio >= 1 / max_jump)]


def count_unit_breaks(df: pd.DataFrame, max_jump: float = MAX_JUMP) -> tuple[int, int]:
    """(rows dropped for a >max_jump move, rows otherwise usable) -- reported with the results."""
    ok = df[df["base"].notna() & df["target"].notna() & (df["target"] > 0)]
    return len(ok) - len(usable(df, max_jump)), len(ok)
