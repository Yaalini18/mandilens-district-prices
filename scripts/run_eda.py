"""EDA on the weekly series. Writes a PUBLIC counts-only report and PRIVATE charts + full report.

    uv run python scripts/run_eda.py --weekly /path/lake/weekly --charts /path/private/eda \
        --report docs/results/eda.md
"""
import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from mandi.eda import analysis as an
from mandi.forecast.data import load
from mandi.forecast.select import select_series, series_stats

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False)]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", required=True)
    ap.add_argument("--charts", required=True, help="PRIVATE folder for charts built from real data")
    ap.add_argument("--report", required=True,
                    help="PUBLIC report: counts and shares of reporting only")
    ap.add_argument("--private-report", default=None,
                    help="full report with per-crop price statistics (default: <charts>/eda-full.md)")
    args = ap.parse_args()
    weekly, charts = Path(args.weekly), Path(args.charts)
    charts.mkdir(parents=True, exist_ok=True)

    district, state = load(weekly, "district"), load(weekly, "state")
    names = pd.concat([district, state]).drop_duplicates("crop_id").set_index("crop_id")["commodity"]
    last = max(district["week"].max(), state["week"].max())
    keep_d = select_series(district, 104, 0.3, last)
    keep_s = select_series(state, 156, 0.7, last)
    fc = pd.concat([district[district["series_id"].isin(keep_d)],
                    state[state["series_id"].isin(keep_s)]], ignore_index=True)

    cov = an.coverage_by_year(district)
    stats = series_stats(district)
    long = stats[stats["span_weeks"] >= 104]  # fill is only meaningful once a series has history
    fill_q = long["fill"].quantile([0.25, 0.5, 0.75]).round(2).tolist()
    share50 = float((long["fill"] >= 0.5).mean())
    short_share = float((stats["span_weeks"] < 52).mean())
    ended_share = float((stats["last"] < last - pd.Timedelta(weeks=8)).mean())
    seas = an.seasonal_summary(an.seasonal_index(state[state["series_id"].isin(keep_s)]))
    seas = seas.assign(crop=seas.index.map(names), peak=seas["peak_month"].map(lambda m: MONTHS[m - 1]),
                       trough=seas["trough_month"].map(lambda m: MONTHS[m - 1]),
                       swing=((seas["peak_to_trough"] - 1) * 100).round(0).astype(int).astype(str) + "%")
    vol = an.volatility(fc)
    corr = an.price_arrivals_corr(district[district["series_id"].isin(keep_d)])
    growth = an.long_run_growth(state[state["series_id"].isin(keep_s)])
    spread = an.district_spread(district[district["series_id"].isin(keep_d)])
    state_kept = state[state["series_id"].isin(keep_s)]
    skipped = sorted({names[c] for c in an.unit_breaks(state_kept)["crop_id"]})
    all_breaks = an.unit_breaks(pd.concat([district, state]))
    n_break_series, n_break_crops = all_breaks["series_id"].nunique(), all_breaks["crop_id"].nunique()

    # ---- private charts (derived from the private data; not committed)
    fig, ax = plt.subplots(figsize=(8, 3.5))
    cov["series"].plot.bar(ax=ax, color="#4c78a8")
    ax.set_title("District-level series reporting per year"); ax.set_ylabel("series")
    fig.tight_layout(); fig.savefig(charts / "coverage_by_year.png", dpi=130); plt.close(fig)
    idx = an.seasonal_index(state[state["series_id"].isin(keep_s)])
    fig, ax = plt.subplots(figsize=(8, 4))
    for c in idx.index:
        ax.plot(range(1, 13), idx.loc[c].values, label=names[c][:18])
    ax.axhline(1, color="grey", lw=0.5); ax.set_xticks(range(1, 13)); ax.set_xticklabels(MONTHS)
    ax.set_title("Typical price by month (1.0 = that year's average)"); ax.legend(fontsize=6, ncol=2)
    fig.tight_layout(); fig.savefig(charts / "seasonality.png", dpi=130); plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4))
    vol.rename(names).sort_values().plot.barh(ax=ax, color="#f58518")
    ax.set_title("Volatility: std of 4-week log price change"); fig.tight_layout()
    fig.savefig(charts / "volatility.png", dpi=130); plt.close(fig)

    # ---- aggregate report for the repo
    def crop_rows(series: pd.Series, fmt, label: str) -> str:
        return md_table(pd.DataFrame([(names[c], fmt(v)) for c, v in series.items()],
                                     columns=["crop", label]))

    coverage_note = (
        f"There are {len(stats):,} district series in total. {short_share:.0%} have less than a "
        f"year of history and {ended_share:.0%} stopped reporting more than 8 weeks before the "
        f"data ends. Among the {len(long):,} series with at least 2 years of history, the typical "
        f"(median) share of weeks with a price is {fill_q[1]:.0%} (quartiles {fill_q[0]:.0%} to "
        f"{fill_q[2]:.0%}); {share50:.0%} report in at least half of their weeks."
    )
    growth_note = (
        "State-level crops with a sustained level shift of more than 20x in their history are left "
        "out (a 100x unit switch would pose as growth): "
        + (", ".join(skipped) if skipped else "none among these crops") + ". "
        f"After the silver-layer repair, {n_break_series} series across {n_break_crops} crops "
        "still show such a shift (all levels)."
    )
    cov_table = md_table(cov.reset_index().rename(columns={
        "series": "district series reporting", "weekly_obs": "weekly observations"}))
    n_forecast_districts = district[district["series_id"].isin(keep_d)]["district_id"].nunique()
    n_forecast_crops = fc["crop_id"].nunique()
    forecast_note = (
        f"{len(keep_d)} district series ({n_forecast_districts} districts) and {len(keep_s)} "
        f"state-level series have at least 2 to 3 years of history, report often enough and still "
        f"report at the end of the data; together they cover {n_forecast_crops} crops. Everything "
        "else is too sparse for a weekly forecast."
    )
    unit_note = (
        f"{n_break_series} series across {n_break_crops} crops still show a sustained level shift "
        "of more than 20x after the silver-layer repair (a level that moves by more than 20x and "
        "stays there is treated as a unit switch)."
    )

    public = [
        "# Exploratory analysis (Tamil Nadu weekly prices): counts only", "",
        ("Only counts and shares of reporting are published here. Price-derived statistics "
         "(seasonality, volatility, price/arrivals relationship, long-run growth, gaps between "
         "districts) and all charts are computed from the private data into a private report, "
         "because the reuse terms of the source could not be verified. "
         "`scripts/run_eda.py` regenerates both."), "",
        "## 1. Coverage: the source changed in 2024", "", cov_table, "", coverage_note, "",
        "## 2. What can be forecast", "", forecast_note, "",
        "## 3. Unit switches", "", unit_note, "",
    ]
    full = [
        "# Exploratory analysis (Tamil Nadu weekly prices): FULL, PRIVATE", "",
        "Contains price-derived statistics. Do not commit.", "",
        "## 1. Coverage: the source changed in 2024", "", cov_table, "", coverage_note, "",
        "## 2. Seasonality (state level, trend removed)", "",
        md_table(seas[["crop", "peak", "trough", "swing"]].sort_values("crop")), "",
        ("`swing` = how much higher the peak month is than the trough month. Series-years that "
         "contain a unit switch are left out."), "",
        "## 3. Volatility (std of 4-week log price change)", "",
        crop_rows(vol, lambda v: f"{v:.3f}", "volatility"), "",
        "## 4. Price vs arrivals (Spearman, weekly changes)", "",
        crop_rows(corr, lambda v: f"{v:+.2f}", "correlation"), "",
        ("Negative = more arrivals tend to come with lower prices. District series only; weekly "
         "arrivals are a patchy measure in this source."), "",
        "## 5. Long-run price growth (state level, per year)", "",
        crop_rows(growth, lambda v: f"{v:+.1%}", "growth"), "", growth_note, "",
        "## 6. Gaps between districts (typical CV of same-week prices)", "",
        crop_rows(spread, lambda v: f"{v:.0%}", "CV"), "",
        "## 7. What can be forecast", "", forecast_note, "",
    ]
    Path(args.report).write_text("\n".join(public))
    private = Path(args.private_report) if args.private_report else charts / "eda-full.md"
    private.write_text("\n".join(full))
    print("\n".join(public))
    print(f"\nfull private report: {private}")


if __name__ == "__main__":
    main()
