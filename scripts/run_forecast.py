"""Walk-forward forecast evaluation: LightGBM vs naive / seasonal / 4-week-average baselines.

    uv run python scripts/run_forecast.py --weekly /path/lake/weekly --out /path/results.json
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from mandi.forecast import evaluate as ev
from mandi.forecast import features as ft
from mandi.forecast.select import select_series


def load(weekly: Path, level: str) -> pd.DataFrame:
    df = pd.read_parquet(weekly / level)
    df["week"] = pd.to_datetime(df["week"])
    df["district_id"] = df["district_id"].fillna(0).astype(int)
    df["series_id"] = df["district_id"].astype(str) + "|" + df["commodity_id"].astype(str)
    return df.rename(columns={"avg_modal": "y", "total_qty": "qty", "commodity_id": "crop_id"})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--first-origin", default="2024-10-28")
    ap.add_argument("--last-origin", default="2025-09-29")
    ap.add_argument("--folds", type=int, default=4)
    args = ap.parse_args()
    weekly = Path(args.weekly)

    district, state = load(weekly, "district"), load(weekly, "state")
    last_week = max(district["week"].max(), state["week"].max())
    keep_d = select_series(district, min_span_weeks=104, min_fill=0.3, last_week=last_week)
    keep_s = select_series(state, min_span_weeks=156, min_fill=0.7, last_week=last_week)
    df = pd.concat([district[district["series_id"].isin(keep_d)],
                    state[state["series_id"].isin(keep_s)]], ignore_index=True)
    print(f"series: {len(keep_d)} district + {len(keep_s)} state-level; last week {last_week:%F}")

    panel = ft.build_features(df)
    dropped, total = ft.count_unit_breaks(panel)
    print(f"dropped {dropped} of {total} forecast rows for >5x moves (source unit changes)")
    folds = ev.make_folds(args.first_origin, args.last_origin, args.folds)
    preds = ev.walk_forward(panel, folds, {"pred_lgbm": ft.FEATURES, "pred_lgbm_no_peers": ft.FEATURES_V1})
    table = ev.summarize(preds)
    print(table.round(4).to_string())

    names = df.drop_duplicates("crop_id").set_index("crop_id")["commodity"]
    preds["crop"] = preds["crop_id"].map(names)
    by_crop = {}
    for crop, g in preds.groupby("crop"):
        t = ev.summarize(g)
        by_crop[crop] = {"n": int(t.loc["pred_naive", "n"]),
                         "wape_lgbm": round(float(t.loc["pred_lgbm", "wape"]), 4),
                         "wape_best_baseline": round(float(min(
                             t.loc[b, "wape"] for b in ev.BASELINES)), 4)}
    per_fold = {int(f): ev.summarize(g)["skill_vs_best_baseline"].round(4).to_dict()
                for f, g in preds.groupby("fold")}
    skill = {m: dict(zip(("point", "lo95", "hi95"), (round(x, 4) for x in ev.skill_ci(preds, m)),
                         strict=True)) for m in ev.model_columns(preds)}
    result = {"horizon_weeks": ft.HORIZON, "rows_dropped_unit_breaks": dropped,
              "rows_before_drop": total, "skill_vs_naive_ci": skill, "series_district": len(keep_d),
              "series_state": len(keep_s), "folds": args.folds,
              "origins": [args.first_origin, args.last_origin],
              "pooled": json.loads(table.round(5).to_json(orient="index")),
              "skill_per_fold": per_fold, "by_crop": by_crop}
    Path(args.out).write_text(json.dumps(result, indent=2))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
