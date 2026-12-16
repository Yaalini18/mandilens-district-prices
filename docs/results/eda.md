# Exploratory analysis (Tamil Nadu weekly prices)

Aggregate findings only. Charts built from the real data are kept private.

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

## 2. Seasonality (state level, trend removed)

| crop | peak | trough | swing |
|---|---|---|---|
| Bajra (pearl Millet/cumbu) | Nov | Jan | 11% |
| Banana | Nov | Jun | 17% |
| Chili Red | Mar | Jul | 14% |
| Coconut | Mar | Jun | 24% |
| Groundnut | Aug | Jan | 8% |
| Jowar (sorghum) | Nov | Jan | 16% |
| Maize | Aug | Jan | 15% |
| Paddy(dhan)(common) | Dec | Mar | 14% |
| Ragi (finger Millet) | Dec | Jan | 9% |
| Tamarind Fruit | Sep | Jun | 25% |

`swing` = how much higher the peak month is than the trough month. Series-years that contain a unit switch are left out.

## 3. Volatility (std of 4-week log price change)

| crop | volatility |
|---|---|
| Tamarind Fruit | 0.214 |
| Coconut | 0.202 |
| Tapioca | 0.191 |
| Bottle Gourd | 0.179 |
| Chili Red | 0.174 |
| Banana | 0.159 |
| Jowar (sorghum) | 0.135 |
| Groundnut | 0.116 |
| Ragi (finger Millet) | 0.103 |
| Bajra (pearl Millet/cumbu) | 0.102 |
| Paddy(dhan)(common) | 0.097 |
| Maize | 0.089 |

## 4. Price vs arrivals (Spearman, weekly changes)

| crop | correlation |
|---|---|
| Bottle Gourd | -0.15 |
| Tapioca | -0.10 |
| Banana | -0.05 |
| Groundnut | -0.01 |
| Tamarind Fruit | +0.01 |
| Paddy(dhan)(common) | +0.03 |
| Jowar (sorghum) | +0.03 |
| Maize | +0.03 |
| Coconut | +0.03 |
| Bajra (pearl Millet/cumbu) | +0.05 |
| Ragi (finger Millet) | +0.08 |

Negative = more arrivals tend to come with lower prices. District series only; weekly arrivals are a patchy measure in this source.

## 5. Long-run price growth (state level, per year)

| crop | growth |
|---|---|
| Tamarind Fruit | +14.0% |
| Chili Red | +10.0% |
| Ragi (finger Millet) | +9.1% |
| Banana | +9.0% |
| Jowar (sorghum) | +8.6% |
| Maize | +7.6% |
| Bajra (pearl Millet/cumbu) | +7.0% |
| Paddy(dhan)(common) | +5.8% |
| Groundnut | +5.1% |
| Coconut | +1.3% |

State-level crops with a sustained level shift of more than 20x in their history are left out (a 100x unit switch would pose as growth): none among these crops. After the silver-layer repair, 70 series across 41 crops still show such a shift (all levels).

## 6. Gaps between districts (typical CV of same-week prices)

| crop | CV |
|---|---|
| Coconut | 39% |
| Groundnut | 17% |
| Paddy(dhan)(common) | 13% |
| Ragi (finger Millet) | 10% |
| Maize | 7% |
