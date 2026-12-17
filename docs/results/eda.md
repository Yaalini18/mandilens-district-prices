# Exploratory analysis (Tamil Nadu weekly prices): counts only

Only counts and shares of reporting are published here. Price-derived statistics (seasonality, volatility, price/arrivals relationship, long-run growth, gaps between districts) and all charts are computed from the private data into a private report, because the reuse terms of the source could not be verified. `scripts/run_eda.py` regenerates both.

## 1. Coverage: the source changed in 2024

| year | district series reporting | weekly observations |
|---|---|---|
| 2001 | 20 | 106 |
| 2002 | 57 | 985 |
| 2003 | 94 | 1852 |
| 2004 | 92 | 2120 |
| 2005 | 216 | 3079 |
| 2006 | 236 | 4737 |
| 2007 | 293 | 6428 |
| 2008 | 246 | 4624 |
| 2009 | 407 | 9282 |
| 2010 | 360 | 8498 |
| 2011 | 336 | 8810 |
| 2012 | 358 | 8974 |
| 2013 | 316 | 9735 |
| 2014 | 317 | 9413 |
| 2015 | 286 | 9181 |
| 2016 | 272 | 8622 |
| 2017 | 255 | 8031 |
| 2018 | 261 | 7602 |
| 2019 | 240 | 5876 |
| 2020 | 185 | 4119 |
| 2021 | 176 | 4292 |
| 2022 | 214 | 5376 |
| 2023 | 252 | 5352 |
| 2024 | 2111 | 48655 |
| 2025 | 1992 | 73453 |

There are 2,659 district series in total. 17% have less than a year of history and 32% stopped reporting more than 8 weeks before the data ends. Among the 598 series with at least 2 years of history, the typical (median) share of weeks with a price is 22% (quartiles 8% to 51%); 26% report in at least half of their weeks.

## 2. What can be forecast

74 district series (28 districts) and 10 state-level series have at least 2 to 3 years of history, report often enough and still report at the end of the data; together they cover 12 crops. Everything else is too sparse for a weekly forecast.

## 3. Unit switches

70 series across 41 crops still show a sustained level shift of more than 20x after the silver-layer repair (a level that moves by more than 20x and stays there is treated as a unit switch).
