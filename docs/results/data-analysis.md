# Detailed analysis of the data

Every figure here shows **counts, shares, ratios or model scores**, never a rupee price. Price-level
statistics (seasonality, volatility, growth) are computed from the private data and are not
published, because the reuse terms of the source could not be verified. Figures are rebuilt with
`scripts/make_public_figures.py`.

## 1. The source changed in 2024

![District series reporting per year jumped 8x in 2024](img/coverage-by-year.png)

For 23 years the number of district-and-crop series with a price in a given year grew slowly from
about 20 (2001) to a peak of about 410 (2009) and never went higher. In 2024 it jumped to 2,111
(252 the year before), and 2025 has 1,992 up to October. Most of the new series are short: 17% of all district series have less than a year of
history, and 32% stopped reporting more than 8 weeks before the data ends.

**Why it matters:** a model trained on "all series" would be dominated by recent, short series.
Only 84 series (74 district, 10 state-level) have enough steady history to forecast, so the
forecast is restricted to those.

## 2. Reporting is patchy, even for old series

![Share of weeks with a price](img/reporting-share.png)

Of the 598 district series with at least two years of history, the median series has a price in
just 22% of weeks; 178 of them (30%) have one in fewer than 10% of weeks, and only 26% report in at
least half. Weekly values are therefore left empty when nothing was reported, never filled in.

## 3. A hidden unit switch on 8 July 2024

![About 1,100 series jumped 100x overnight](img/unit-switch-2024.png)

Series that first appeared in 2024 are in rupees per **kg** up to 7 July 2024 and per **quintal**
from 8 July (1 quintal = 100 kg). Plotted as a multiple of each series' own later level, the
as-downloaded data sits at 1/100 and then steps to 1, on the same day for more than a thousand
series (1,171 district series in this chart; about 1,100 report on a typical day around the switch).

The silver layer repairs this narrowly: only series with no data before 2024 whose median jumps by
30x to 300x get their earlier values multiplied by 100, and every repaired row is marked
(`flag_unit_rescaled`). In total 22,543 rows in 1,208 series were repaired. The blue line shows
the result: one consistent level. My first guess for the switch date (15 July) was wrong; the
daily medians gave the exact day.

## 4. What the cleaning step found

![Rows carrying each cleaning flag](img/cleaning-flags.png)

Out of 1,528,763 price rows, 22,543 were rescaled for the unit switch, 6,784 had no modal price,
4,233 had inconsistent min/max entries (min above max, or the modal price outside the range;
1,842 of these have min above max), 1,636 were far from their own recent prices, and 76 were under
Rs 1 per quintal (per-nut prices in a per-quintal series). A row can carry several flags. Prices
that are null, outliers or under the floor are left out of averages; min/max problems blank only
min and max, not the modal price.

## 5. How the forecast does

![Forecast error by crop](img/forecast-by-crop.png)

The pooled result is a small gain over the naive forecast (+2.7%, 95% CI +0.6% to +4.6%), but it
is not uniform. Against the best simple baseline for each crop (a tougher yardstick than the naive
forecast alone), the model **wins on 4 crops** (groundnut, jowar, paddy, tapioca), **ties on 3**
(coconut, maize, ragi) and **loses on 5** (bajra, banana, bottle gourd, red chilli, tamarind).
Several of the losses are crops with only 48 to 192 forecasts, so they are noisy.

![Improvement over naive by test block](img/forecast-by-block.png)

By time block the model beat the naive forecast in 3 of 4 blocks and lost in the second
(January to April: -3.4%). Details of the protocol and a correction history: [`forecast.md`](forecast.md).

## What is not shown here
Seasonality, volatility, the price-versus-arrivals relationship, long-run growth and gaps between
districts. They are computed by `scripts/run_eda.py` into a private report. If the source's terms
turn out to allow republishing derived statistics, they can be added back with attribution.
