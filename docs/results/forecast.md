# Forecast evaluation (Tamil Nadu, 4 weeks ahead)

Aggregate numbers only. The prices behind them are private (see `docs/decisions/0001`).

## Question
Given everything known at the end of week *t*, what will the weekly average modal price of a
crop in a district (or in Tamil Nadu overall) be in week *t + 4*?

## Scope: what we could honestly forecast
Reporting in the source is patchy, so only series with long, fairly steady history are used:

- 74 district series (at least 2 years of span, 30%+ of weeks reported, still reporting in the
  last 8 weeks): 11 crops across 28 districts.
- 10 state-level series (3+ years, 70%+ of weeks): paddy, maize, jowar, groundnut, banana,
  red chilli, bajra, ragi, coconut, tamarind.
- Everything else is too sparse for a weekly forecast. That is a finding about the source.

## Method
- Weekly average of the modal price; missing weeks stay missing (no invented values).
- Features use only data up to the forecast week (checked by a test that changes all later
  prices and requires the features to stay identical).
- LightGBM, one model for all series, predicting the log ratio of the future price to the last
  known price. Fixed settings, not tuned on the test year.
- Baselines: **naive** (last known price), **seasonal naive** (same week last year, else naive),
  **4-week average**.
- Walk-forward: 4 consecutive blocks of forecast origins; each block is predicted by a model
  trained only on data whose target week lies before the block.
- Forecasts whose answer is more than 5x (or under 1/5) of the last price are dropped for
  every model alike: they are source unit changes (Rs/kg to Rs/quintal, a 100x step, seen in red
  chilli and tamarind in mid 2024). 168 of 57,868 usable forecasts (0.3%).
- Model choice was made on an earlier validation year (Oct 2023 to Sep 2024), then the final
  test year (Nov 2024 to Sep 2025) was run once. One earlier look at the test year happened
  before peer features were added; this is disclosed here rather than hidden.

## Results, final test year (3,252 forecasts, every model on identical rows)

| Model | MAE (Rs/quintal) | WAPE | Skill vs naive |
|---|---|---|---|
| Naive | 282.5 | 5.65% | baseline |
| 4-week average | 301.9 | 6.04% | -6.9% |
| Seasonal naive | 1325.6 | 26.5% | much worse |
| LightGBM, own history only | 281.3 | 5.63% | +0.4% (95% CI -1.5% to +2.1%) |
| **LightGBM + peer features** | **274.9** | **5.50%** | **+2.7% (95% CI +0.6% to +4.6%)** |

Peer features = how the same crop moved recently in the *other* districts.
Intervals come from resampling whole weeks. Skill per test block for the final model:
+6.1%, -3.4%, +5.2%, +2.3%.

## Honest reading
- The naive forecast is very strong at this horizon: prices change slowly.
- The final model beats it by a small margin in the test year, and the interval excludes zero,
  but only just.
- It did **not** beat naive in the earlier validation year (about 1% worse, interval spans zero),
  and one of the four test blocks was negative. So treat the gain as modest and not yet proven
  to be stable, not as a solved problem.
- Seasonal naive is poor because these staples trend and shift more than they repeat.

## By crop and by block
Against the best simple baseline *for each crop* (a tougher yardstick than naive alone), the model
wins on 4 crops (groundnut, jowar, paddy, tapioca), ties on 3 (coconut, maize, ragi) and loses on
5 (bajra, banana, bottle gourd, red chilli, tamarind); several of those crops have only 48 to 192
forecasts. Across the four test blocks it beat naive in 3 and lost in one (-3.4%). Figures and
discussion: [`data-analysis.md`](data-analysis.md).

## Correction history
- An earlier version of this page reported +3.5% (95% CI +1.5% to +5.3%). While tuning Spark
  I found that the gold layer gave state-level rows no arrivals (a join on a NULL
  `district_id` never matches), so the arrivals feature was empty for the 10 state-level series.
  Fixed (null-safe join, with a test); everything was re-run and the numbers above replace the
  old ones. The model choice on the validation year was re-checked and did not change.
