# 0004: How the forecast is judged

**Status:** accepted

## Context
Prices change slowly, so a naive "same as last week" forecast is hard to beat, and it is easy to
fool yourself with leakage or a lucky split.

## Decision
- **Target:** weekly average modal price, 4 weeks ahead, for series with long, steady history
  (84 series).
- **Baselines first:** naive, seasonal naive, 4-week average. The model must beat the best of them.
- **No peeking:** features use only data up to the forecast week (a test changes all later prices
  and requires identical features). Training rows must have their target week before the test block.
- **Walk-forward:** four consecutive test blocks, each predicted by a model trained only on the past.
- **Model choice on an earlier validation year**, final test year run once. One earlier look at the
  test year is disclosed in `docs/results/forecast.md`.
- **Uncertainty:** 95% intervals from resampling whole weeks, because forecasts made in the same
  week are not independent.
- **Same rows for every model;** forecasts whose answer is more than 5x the last price (source
  unit switches) are dropped for all models and counted.
- **Corrections are published,** not overwritten (the result moved from +3.5% to +2.7% after a bug fix).

## Consequences
The headline is modest (+2.7%, interval +0.6% to +4.6%) and honest about not holding in the
validation year. That is a better interview story than an unexplained large number.
