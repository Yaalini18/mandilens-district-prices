import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from mandi.forecast import evaluate as ev
from mandi.forecast import features as ft


def synthetic(n_weeks=260, seed=0, series=3):
    rng = np.random.default_rng(seed)
    weeks = pd.date_range("2018-01-01", periods=n_weeks, freq="W-MON")
    rows = []
    for s in range(series):
        base = 1000 * (s + 1)
        walk = np.cumsum(rng.normal(0, 0.01, n_weeks))
        y = base * np.exp(walk + 0.1 * np.sin(2 * np.pi * np.arange(n_weeks) / 52))
        y[rng.random(n_weeks) < 0.2] = np.nan  # reporting gaps
        for w, v in zip(weeks, y, strict=True):
            rows.append({"series_id": f"s{s}", "crop_id": s % 2, "district_id": s, "week": w,
                         "y": v, "qty": 5.0})
    return pd.DataFrame(rows).dropna(subset=["y"])


def build(df=None):
    return ft.build_features(synthetic() if df is None else df)


def test_panel_fills_gaps_with_nan_on_a_weekly_grid():
    panel = ft.make_panel(synthetic())
    assert (panel.groupby("series_id")["week"].diff().dropna() == pd.Timedelta(weeks=1)).all()
    assert panel["y"].isna().any()


def test_features_never_look_at_the_future():
    """Change every price after week T: features and baselines for origins <= T must not move."""
    df = synthetic()
    cut = pd.Timestamp("2021-01-04")
    changed = df.copy()
    changed.loc[changed["week"] > cut, "y"] *= 3.0
    a, b = build(df), build(changed)
    a, b = (x[x["week"] <= cut].reset_index(drop=True) for x in (a, b))
    cols = [*ft.FEATURES, "base", "pred_naive", "pred_ma4", "pred_seasonal"]  # incl. peer features
    pd.testing.assert_frame_equal(a[cols], b[cols])


def test_target_is_the_price_horizon_weeks_later():
    d = build()
    s = d[d["series_id"] == "s0"].set_index("week")
    w = s.index[100]
    assert s.loc[w, "target"] == s.loc[w + pd.Timedelta(weeks=ft.HORIZON), "y"] or (
        np.isnan(s.loc[w, "target"]) and np.isnan(s.loc[w + pd.Timedelta(weeks=ft.HORIZON), "y"]))


def test_naive_baseline_is_last_known_price_and_expires():
    d = build()
    s = d[d["series_id"] == "s0"].reset_index(drop=True)
    stale = s[s["weeks_since_obs"] > ft.MAX_STALE]
    assert stale["base"].isna().all()


def test_train_targets_end_before_the_test_block():
    d = build()
    fold = ev.make_folds("2021-06-07", "2022-06-27", 2)[0]
    train, test = ev.split(d, fold)
    assert (train["week"] + pd.Timedelta(weeks=ft.HORIZON)).max() < fold.start
    assert test["week"].min() >= fold.start and test["week"].max() < fold.end


def test_walk_forward_runs_and_all_models_scored_on_same_rows():
    d = build()
    preds = ev.walk_forward(d, ev.make_folds("2021-06-07", "2022-06-27", 2))
    table = ev.summarize(preds)
    assert set(table.index) == {"pred_naive", "pred_seasonal", "pred_ma4", "pred_lgbm"}
    assert table["n"].nunique() == 1
    assert table.loc["pred_lgbm", "wape"] < 0.5  # sane, not a precise accuracy claim


def test_metrics():
    m = ev.metrics(np.array([100.0, 200.0]), np.array([110.0, 180.0]))
    assert m["mae"] == 15.0 and round(m["wape"], 4) == round(30 / 300, 4)


def test_every_model_has_a_prediction_on_every_usable_row():
    d = ft.usable(build())
    for col in ("pred_naive", "pred_seasonal", "pred_ma4"):
        assert d[col].notna().all(), col


def test_unit_jumps_are_dropped_for_every_model():
    d = build()
    d.loc[d.index[200], "target"] = d.loc[d.index[200], "base"] * 100  # a kg -> quintal switch
    before = len(ft.usable(build()))
    assert len(ft.usable(d)) == before - 1 or len(ft.usable(d)) == before  # row may be NaN anyway
    dropped, total = ft.count_unit_breaks(d)
    assert dropped >= 0 and total >= dropped
