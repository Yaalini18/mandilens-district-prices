"""Walk-forward evaluation: train only on the past, test on the next block, repeat."""
from __future__ import annotations

from dataclasses import dataclass

import lightgbm as lgb
import numpy as np
import pandas as pd

from mandi.forecast.features import FEATURES, HORIZON, usable

BASELINES = ("pred_naive", "pred_seasonal", "pred_ma4")
PARAMS = {
    "objective": "regression_l1", "n_estimators": 400, "learning_rate": 0.03, "num_leaves": 15,
    "min_child_samples": 50, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8,
    "random_state": 7, "verbose": -1,
}


@dataclass(frozen=True)
class Fold:
    start: pd.Timestamp  # first forecast origin in the test block
    end: pd.Timestamp    # exclusive


def make_folds(first: str, last: str, n: int) -> list[Fold]:
    """n equal blocks of origins between `first` and `last` (inclusive)."""
    edges = pd.date_range(pd.Timestamp(first), pd.Timestamp(last) + pd.Timedelta(days=1),
                          periods=n + 1)
    edges = [e.normalize() for e in edges]
    return [Fold(edges[i], edges[i + 1]) for i in range(n)]


def split(df: pd.DataFrame, fold: Fold, horizon: int = HORIZON) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train rows must have their *target week* before the test block starts (no peeking)."""
    d = usable(df)
    target_week = d["week"] + pd.Timedelta(weeks=horizon)
    train = d[target_week < fold.start]
    test = d[(d["week"] >= fold.start) & (d["week"] < fold.end)]
    return train, test


def fit_predict(train: pd.DataFrame, test: pd.DataFrame,
                features: list[str] | None = None) -> np.ndarray:
    """LightGBM on the log price ratio target/base; converted back to a price."""
    features = features or FEATURES
    model = lgb.LGBMRegressor(**PARAMS)
    y = np.log(train["target"] / train["base"])
    model.fit(train[features], y, categorical_feature=["crop_id", "district_id"])
    return test["base"].to_numpy() * np.exp(model.predict(test[features]))


def metrics(actual: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    err = np.abs(pred - actual)
    return {"mae": float(err.mean()), "wape": float(err.sum() / np.abs(actual).sum()),
            "mape": float((err / actual).mean()), "n": len(actual)}


def walk_forward(df: pd.DataFrame, folds: list[Fold],
                 feature_sets: dict[str, list[str]] | None = None) -> pd.DataFrame:
    """Predictions of every model on every test row of every fold (long format)."""
    rows = []
    for i, fold in enumerate(folds):
        train, test = split(df, fold)
        if train.empty or test.empty:
            continue
        t = test[["series_id", "crop_id", "district_id", "week", "target", *BASELINES]].copy()
        for name, feats in (feature_sets or {"pred_lgbm": FEATURES}).items():
            t[name] = fit_predict(train, test, feats)
        t["fold"] = i
        t["train_rows"] = len(train)
        rows.append(t)
    return pd.concat(rows, ignore_index=True)


def model_columns(preds: pd.DataFrame) -> list[str]:
    return [c for c in preds.columns if c.startswith("pred_") and c not in BASELINES]


def summarize(preds: pd.DataFrame) -> pd.DataFrame:
    """One row per model: pooled metrics + skill vs the best baseline (1 - MAE / baseline MAE)."""
    res = {m: metrics(preds["target"].to_numpy(), preds[m].to_numpy())
           for m in (*BASELINES, *model_columns(preds))}
    best = min(res[b]["mae"] for b in BASELINES)
    table = pd.DataFrame(res).T
    table["skill_vs_best_baseline"] = 1 - table["mae"] / best
    return table


def skill_ci(preds: pd.DataFrame, model: str, baseline: str = "pred_naive", n_boot: int = 1000,
             seed: int = 7) -> tuple[float, float, float]:
    """Skill = 1 - MAE(model)/MAE(baseline), with a 95% interval from resampling whole weeks.

    Whole weeks are resampled together because forecasts made in the same week are not
    independent (the same weather, the same market news).
    """
    rng = np.random.default_rng(seed)
    d = preds.assign(e_m=(preds[model] - preds["target"]).abs(),
                     e_b=(preds[baseline] - preds["target"]).abs())
    per_week = d.groupby("week")[["e_m", "e_b"]].agg(["sum", "count"])
    sm, sb = per_week[("e_m", "sum")].to_numpy(), per_week[("e_b", "sum")].to_numpy()
    cnt = per_week[("e_m", "count")].to_numpy()
    point = 1 - sm.sum() / sb.sum()
    boots = []
    for _ in range(n_boot):
        i = rng.integers(0, len(cnt), len(cnt))
        boots.append(1 - sm[i].sum() / sb[i].sum())
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return float(point), float(lo), float(hi)
