import numpy as np
import pandas as pd
import pytest

pytest.importorskip("lightgbm")

from mandi.eda import analysis as an


def frame(n_years=6, peak_month=7, seed=0, series=2):
    rng = np.random.default_rng(seed)
    weeks = pd.date_range("2016-01-04", periods=52 * n_years, freq="W-MON")
    rows = []
    for s in range(series):
        for i, w in enumerate(weeks):
            season = 0.2 * np.cos(2 * np.pi * (w.month - peak_month) / 12)
            trend = 0.03 * i / 52  # inflation must not affect the seasonal index
            rows.append({"series_id": f"s{s}", "crop_id": 1, "district_id": s + 1, "week": w,
                         "y": 1000 * np.exp(season + trend + rng.normal(0, 0.01)),
                         "qty": 10 * np.exp(-season + rng.normal(0, 0.05))})
    return pd.DataFrame(rows)


def test_coverage_counts_series_and_observations():
    c = an.coverage_by_year(frame())
    assert c["series"].eq(2).all() and c.loc[2016, "weekly_obs"] > 100


def test_seasonal_index_finds_the_peak_and_ignores_trend():
    s = an.seasonal_summary(an.seasonal_index(frame(peak_month=7)))
    assert s.loc[1, "peak_month"] in (6, 7, 8)
    assert s.loc[1, "trough_month"] in (12, 1, 2)
    assert 1.3 < s.loc[1, "peak_to_trough"] < 1.6  # cos amplitude 0.2 -> exp(0.4) ~ 1.49


def test_price_and_arrivals_move_oppositely_in_the_synthetic_data():
    assert an.price_arrivals_corr(frame()).loc[1] < -0.2


def test_volatility_is_small_for_a_calm_series():
    assert an.volatility(frame()).loc[1] < 0.1


def test_long_run_growth_recovers_the_trend():
    g = an.long_run_growth(frame(n_years=8))
    assert 0.02 < g.loc[1] < 0.04


def test_district_spread_needs_enough_districts():
    assert an.district_spread(frame(series=2)).empty
    assert not an.district_spread(frame(series=6), min_districts=5).empty


def test_unit_switch_is_detected_and_excluded_from_growth_and_seasonality():
    d = frame(n_years=8)
    switch = d["week"] >= pd.Timestamp("2020-07-06")
    d.loc[switch, "y"] *= 100  # Rs/kg -> Rs/quintal
    b = an.unit_breaks(d)
    assert set(b["year"]) == {2020} and set(b["series_id"]) == {"s0", "s1"}
    assert an.long_run_growth(d).empty  # would otherwise report ~+80% a year
    idx = an.seasonal_index(d)  # the break year is dropped, the rest still gives a clean peak
    assert an.seasonal_summary(idx).loc[1, "peak_month"] in (6, 7, 8)


def test_no_false_unit_breaks_in_a_normal_series():
    assert an.unit_breaks(frame()).empty


def test_a_single_mistyped_price_is_not_a_unit_switch():
    d = frame(n_years=4)
    d.loc[d.index[100], "y"] *= 100  # one bad week, then back to normal
    assert an.unit_breaks(d).empty


def test_a_short_wrong_unit_stretch_does_not_distort_seasonality():
    d = frame(n_years=8, series=1)
    june = (d["week"] >= "2020-06-01") & (d["week"] < "2020-06-29")
    d.loc[june, "y"] /= 100  # four weeks entered in Rs/kg
    s = an.seasonal_summary(an.seasonal_index(d))
    assert s.loc[1, "peak_month"] in (6, 7, 8)
    assert an.seasonal_index(d).loc[1].min() > 0.75  # no spurious June collapse
