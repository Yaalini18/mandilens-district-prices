"""Figures that are safe to publish: counts, shares, dimensionless ratios and model scores only.

No chart here has a price axis. Built from the private data, written to docs/results/img.

    uv run python scripts/make_public_figures.py --weekly W --silver S --forecast F.json \
        --out docs/results/img
"""
import argparse
import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from deltalake import DeltaTable
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.transforms import IdentityTransform

from mandi.eda import analysis as an
from mandi.forecast.data import load
from mandi.forecast.select import series_stats

# Validated reference palette (light surface); see the data-viz skill's palette.md
SURFACE, INK, INK2, GRID, AXIS = "#ffffff", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE, RED, GRAY = "#257de0", "#f47230", "#ec4647", "#c2c2c2"
SOURCE = "Source: CEDA Agmarknet (DMI, Govt. of India), Tamil Nadu, district level. Counts and ratios only."
DPI = 200
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "axes.edgecolor": AXIS,
                     "figure.dpi": DPI, "savefig.dpi": DPI})


def frame(title: str, subtitle: str, size=(9.0, 5.0), rect=(0.10, 0.17, 0.86, 0.58)):
    fig = plt.figure(figsize=size, facecolor=SURFACE)
    fig.text(0.04, 0.95, title, fontsize=14.5, fontweight="bold", va="top", ha="left")
    fig.text(0.04, 0.885, subtitle, fontsize=9.5, color=INK2, va="top", ha="left")
    fig.text(0.04, 0.025, SOURCE, fontsize=7.5, color=INK2, ha="left")
    ax = fig.add_axes(rect, facecolor=SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK2, labelsize=9, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _bar(ax, orient, pos, a, b, thick_pt, color, radius_px=4):
    """A bar from a (the baseline) to b (the data end): square at the baseline, rounded at the
    data end. Drawn in display pixels, so call after the axis limits are final."""
    fig = ax.figure
    k = fig.dpi / 96.0
    r, thick = radius_px * k, thick_pt * fig.dpi / 72.0
    length = abs(ax.transData.transform((pos, b) if orient == "v" else (b, pos))[1 if orient == "v" else 0]
                 - ax.transData.transform((pos, a) if orient == "v" else (a, pos))[1 if orient == "v" else 0])
    r = max(min(r, length / 2), 0.01)  # a tiny bar stays tiny: never wider than its value
    if orient == "v":
        (x, ya), (_, yb) = ax.transData.transform((pos, a)), ax.transData.transform((pos, b))
        lo, hi = sorted((ya, yb))
        box = (x - thick / 2, lo), (thick, hi - lo)
        sq = (x - thick / 2, lo if yb >= ya else hi - 2 * r), (thick, 2 * r)
    else:
        (xa, y), (xb, _) = ax.transData.transform((a, pos)), ax.transData.transform((b, pos))
        lo, hi = sorted((xa, xb))
        box = (lo, y - thick / 2), (hi - lo, thick)
        sq = (lo if xb >= xa else hi - 2 * r, y - thick / 2), (2 * r, thick)
    for patch in (FancyBboxPatch(box[0], *box[1], boxstyle=f"round,pad=0,rounding_size={r}",
                                 transform=IdentityTransform(), fc=color, ec="none"),
                  Rectangle(sq[0], *sq[1], transform=IdentityTransform(), fc=color, ec="none")):
        ax.add_patch(patch)


def save(fig, out: Path, name: str) -> None:
    fig.savefig(out / name, dpi=DPI, facecolor=SURFACE)
    plt.close(fig)
    print("wrote", name)


# ---------------------------------------------------------------------------- 1. coverage
def fig_coverage(district: pd.DataFrame, out: Path) -> None:
    cov = an.coverage_by_year(district)["series"]
    fig, ax = frame("District series reporting per year jumped 8x in 2024",
                    "Number of district-and-crop price series with at least one price that year")
    years = list(cov.index)
    ax.set_xlim(-0.6, len(years) - 0.4)
    ax.set_ylim(0, 2400)
    ax.set_yticks([0, 500, 1000, 1500, 2000])
    ax.set_yticklabels(["0", "500", "1,000", "1,500", "2,000"])
    ax.set_xticks(range(len(years)))
    ax.set_xticklabels([str(y) if y % 2 == 1 else "" for y in years])
    for i, y in enumerate(years):
        _bar(ax, "v", i, 0, cov[y], 11, BLUE if y >= 2024 else GRAY)
    i23, i24, i25 = (years.index(y) for y in (2023, 2024, 2025))
    ax.annotate(f"{cov[2023]:,}", (i23, cov[2023]), xytext=(0, 6), textcoords="offset points", ha="center", fontsize=9)
    ax.annotate(f"{cov[2024]:,}", (i24, cov[2024]), xytext=(-9, -1), textcoords="offset points", ha="right",
                va="center", fontsize=9.5, fontweight="bold")
    ax.annotate(f"{cov[2025]:,}\n(to Oct)", (i25, cov[2025]), xytext=(0, 6), textcoords="offset points", ha="center",
                fontsize=9)
    ax.text(i24 - 2.2, 1250, "2024 onwards: far more series,\nmost of them short-lived", fontsize=9, color=INK2, ha="right")
    save(fig, out, "coverage-by-year.png")


# ---------------------------------------------------------------------------- 2. reporting
def fig_fill(district: pd.DataFrame, out: Path) -> None:
    stats = series_stats(district)
    long = stats[stats["span_weeks"] >= 104]
    counts, _ = np.histogram(long["fill"], bins=np.linspace(0, 1, 11))
    median = float(long["fill"].median())
    fig, ax = frame("Even long-running series report in only a minority of weeks",
                    f"Share of weeks with a price, for the {len(long):,} district series with 2+ years of history")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, counts.max() * 1.25)
    ax.set_xticks(np.linspace(0, 1, 6))
    ax.set_xticklabels([f"{int(v * 100)}%" for v in np.linspace(0, 1, 6)])
    ax.set_yticks(range(0, int(counts.max()) + 50, 50))
    for i, c in enumerate(counts):
        _bar(ax, "v", (i + 0.5) / 10, 0, c, 18, BLUE)
    ax.axvline(median, color=INK2, linewidth=1.5, linestyle=(0, (6, 4)), zorder=1)
    ax.text(median + 0.012, counts.max() * 1.17, f"median {median:.0%}", fontsize=9, color=INK2, va="center")
    ax.annotate(f"{counts[0]} series", (0.05, counts[0]), xytext=(0, 6), textcoords="offset points",
                ha="center", fontsize=9)
    ax.set_xlabel("Share of weeks with a price", color=INK2, fontsize=9)
    ax.set_ylabel("Number of series", color=INK2, fontsize=9)
    save(fig, out, "reporting-share.png")


# ---------------------------------------------------------------------------- 3. unit switch
def read_silver(path: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.register("prices", DeltaTable(str(path / "prices")).to_pyarrow_dataset().to_table())
    return con


def fig_unit_switch(con, out: Path) -> None:
    df = con.execute("""
        WITH new AS (
            SELECT district_id, commodity_id FROM prices WHERE level = 'district'
            GROUP BY 1, 2 HAVING MIN(date) >= DATE '2024-01-01' AND bool_or(flag_unit_rescaled)),
        ref AS (
            SELECT p.district_id, p.commodity_id, median(p.p_modal) AS ref
            FROM prices p JOIN new USING (district_id, commodity_id)
            WHERE p.level = 'district' AND p.date BETWEEN DATE '2024-08-15' AND DATE '2024-10-15'
            GROUP BY 1, 2)
        SELECT p.date AS d,
               median(CASE WHEN p.flag_unit_rescaled THEN p.p_modal / 100 ELSE p.p_modal END / r.ref) AS raw,
               median(p.p_modal / r.ref) AS repaired,
               count(DISTINCT (p.district_id, p.commodity_id)) AS n
        FROM prices p JOIN ref r USING (district_id, commodity_id)
        WHERE p.level = 'district' AND p.date BETWEEN DATE '2024-06-24' AND DATE '2024-07-24'
        GROUP BY 1 ORDER BY 1""").fetchdf()
    n_series = int(df["n"].max())
    fig, ax = frame("On 8 July 2024, over a thousand series jumped 100x overnight",
                    f"Typical price of {n_series:,} district series, as a multiple of each series' own later level "
                    "(log scale)")
    x = pd.to_datetime(df["d"])
    ax.set_yscale("log")
    ax.set_ylim(0.006, 2.5)
    ax.set_xlim(x.min(), x.max())
    ax.set_yticks([0.01, 0.1, 1])
    ax.set_yticklabels(["1/100", "1/10", "same as\nlater level"])
    ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.axhline(1, color=INK2, linewidth=1.5, linestyle=(0, (6, 4)), zorder=1)
    ax.axvline(pd.Timestamp("2024-07-08"), color=INK2, linewidth=1.5, linestyle=(0, (6, 4)), zorder=1)
    ax.text(pd.Timestamp("2024-07-08") + pd.Timedelta(hours=10), 0.0075, "8 Jul 2024: unit changes\nfrom Rs/kg to Rs/quintal",
            fontsize=8.5, color=INK2, va="bottom")
    ax.plot(x, df["raw"], color=ORANGE, linewidth=2, solid_capstyle="round", zorder=3)
    ax.plot(x, df["repaired"], color=BLUE, linewidth=2, solid_capstyle="round", zorder=4)
    ax.annotate("as downloaded: Rs/kg until 7 Jul", (pd.Timestamp("2024-06-26"), df["raw"].iloc[2]), xytext=(0, 9),
                textcoords="offset points", fontsize=9.5, color=INK, va="bottom")
    ax.annotate("after repair: one consistent level", (pd.Timestamp("2024-06-26"), df["repaired"].iloc[2]),
                xytext=(0, 12), textcoords="offset points", fontsize=9.5, color=INK, va="bottom")
    ax.plot([], [], color=ORANGE, label="as downloaded")
    ax.plot([], [], color=BLUE, label="after repair")
    ax.legend(loc="center right", frameon=False, fontsize=9, labelcolor=INK2)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(interval=6))
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    save(fig, out, "unit-switch-2024.png")


# ---------------------------------------------------------------------------- 4. flags
def fig_flags(con, out: Path) -> None:
    r = con.execute("""SELECT count(*) AS n,
        sum(flag_unit_rescaled::INT) AS rescaled, sum(flag_modal_outside_range::INT) AS minmax,
        sum(flag_outlier::INT) AS outlier, sum(flag_nonpositive::INT) AS missing,
        sum(flag_below_floor::INT) AS below FROM prices""").fetchdf().iloc[0]
    items = sorted([("Prices rescaled (unit switch)", r.rescaled),
                    ("Min/max inconsistent", r.minmax),
                    ("No modal price reported", r.missing),
                    ("Outlier vs own neighbours", r.outlier),
                    ("Under Rs 1 (unit slip)", r.below)], key=lambda t: -t[1])
    fig, ax = frame("What the cleaning step found in 1.5 million price rows",
                    f"Rows carrying each flag (a row can carry several), out of {int(r.n):,}. Unit switch: Rs/kg to Rs/quintal, 8 Jul 2024",
                    size=(9.0, 4.6), rect=(0.30, 0.17, 0.66, 0.58))
    ax.set_xlim(0, 27000)
    ax.set_ylim(len(items) - 0.5, -0.5)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_xticks([0, 5000, 10000, 15000, 20000, 25000])
    ax.set_xticklabels(["0", "5,000", "10,000", "15,000", "20,000", "25,000"])
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([name for name, _ in items], fontsize=8.8, color=INK)
    for i, (_, value) in enumerate(items):
        _bar(ax, "h", i, 0, value, 16, BLUE)
        ax.annotate(f"{int(value):,}", (value, i), xytext=(8, 0), textcoords="offset points", va="center", fontsize=9)
    save(fig, out, "cleaning-flags.png")


# ---------------------------------------------------------------------------- 5-6. forecast
def fig_forecast_by_crop(results: dict, out: Path) -> None:
    rows = sorted(results["by_crop"].items(), key=lambda kv: -kv[1]["n"])
    tie = 0.0010  # within 0.1 percentage point counts as the same error
    wins = sum(v["wape_lgbm"] < v["wape_best_baseline"] - tie for _, v in rows)
    ties = sum(abs(v["wape_lgbm"] - v["wape_best_baseline"]) <= tie for _, v in rows)
    losses = len(rows) - wins - ties
    fig, ax = frame(f"Against the best simple baseline the model wins on {wins} crops, ties on {ties}, loses on {losses}",
                    "4-week-ahead forecasts, Nov 2024 to Sep 2025. Weighted absolute % error: lower is better",
                    size=(9.0, 5.6), rect=(0.30, 0.15, 0.66, 0.62))
    ax.set_xlim(0, 0.20)
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_xticks([0, 0.05, 0.10, 0.15, 0.20])
    ax.set_xticklabels(["0%", "5%", "10%", "15%", "20%"])
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([f"{k[:26]} ({v['n']})" for k, v in rows], fontsize=8.8, color=INK)
    for i, (_, v) in enumerate(rows):
        ax.plot([v["wape_lgbm"], v["wape_best_baseline"]], [i, i], color=AXIS, linewidth=2, zorder=2)
        # grey is drawn larger and behind: when the two errors are equal a grey halo shows around the blue dot
        ax.plot(v["wape_best_baseline"], i, "o", color=GRAY, markersize=13, markeredgecolor=SURFACE, markeredgewidth=2, zorder=3)
        ax.plot(v["wape_lgbm"], i, "o", color=BLUE, markersize=8, markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
    ax.plot([], [], "o", color=GRAY, markersize=10, label="best simple baseline")
    ax.plot([], [], "o", color=BLUE, markersize=8, label="LightGBM model")
    ax.legend(loc="upper right", frameon=False, fontsize=9, labelcolor=INK2)
    fig.text(0.04, 0.075, "Number of forecasts in brackets. Blue left of grey = the model did better; "
             "a grey ring around blue = the same error.", fontsize=8, color=INK2)
    save(fig, out, "forecast-by-crop.png")


def fig_forecast_by_block(results: dict, out: Path) -> None:
    skill = [results["skill_per_fold"][str(i)]["pred_lgbm"] * 100 for i in range(4)]
    pooled = results["skill_vs_naive_ci"]["pred_lgbm"]
    labels = ["Oct to Jan", "Jan to Apr", "Apr to Jul", "Jul to Sep"]
    fig, ax = frame("The model beat the naive forecast in 3 of 4 test blocks",
                    "Improvement over the naive 'same as last week' forecast, by block of forecast dates (positive is better)",
                    size=(9.0, 4.8), rect=(0.10, 0.17, 0.86, 0.58))
    ax.set_xlim(-0.6, 3.6)
    ax.set_ylim(-5, 8.5)
    ax.set_yticks([-4, -2, 0, 2, 4, 6, 8])
    ax.set_yticklabels(["\u22124%", "\u22122%", "0", "+2%", "+4%", "+6%", "+8%"])
    ax.set_xticks(range(4))
    ax.set_xticklabels(labels)
    ax.axhline(0, color=AXIS, linewidth=1.2, zorder=1)
    for i, v in enumerate(skill):
        _bar(ax, "v", i, 0, v, 18, BLUE if v >= 0 else RED)
        ax.annotate(f"{v:+.1f}%".replace("-", "\u2212"), (i, v), xytext=(0, 6 if v >= 0 else -6), textcoords="offset points",
                    ha="center", va="bottom" if v >= 0 else "top", fontsize=9.5,
                    bbox={"fc": SURFACE, "ec": "none", "pad": 1.5}, zorder=5)
    ax.axhline(pooled["point"] * 100, color=INK2, linewidth=1.5, linestyle=(0, (6, 4)), zorder=1)
    ax.plot([1.7, 2.0], [-3.1, -3.1], color=INK2, linewidth=1.5, linestyle=(0, (6, 4)))
    ax.text(2.07, -3.1, f"all blocks together: {pooled['point'] * 100:+.1f}%\n(95% CI {pooled['lo95'] * 100:+.1f}% "
            f"to {pooled['hi95'] * 100:+.1f}%)", fontsize=8.8, color=INK2, va="center")
    save(fig, out, "forecast-by-block.png")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", required=True)
    ap.add_argument("--silver", required=True)
    ap.add_argument("--forecast", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    district = load(Path(args.weekly), "district")
    con = read_silver(Path(args.silver))
    results = json.loads(Path(args.forecast).read_text())
    fig_coverage(district, out)
    fig_fill(district, out)
    fig_unit_switch(con, out)
    fig_flags(con, out)
    fig_forecast_by_crop(results, out)
    fig_forecast_by_block(results, out)


if __name__ == "__main__":
    main()
