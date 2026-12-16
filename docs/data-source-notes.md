# Data source notes

Checked 2025-12 (cloud session) and confirmed in a browser.

## Endpoints used (no login needed)
- `GET  /api/categories`, `/api/commodities`, `/api/states`, `/api/districts?state_id=N`
- `POST /api/prices` and `/api/quantities` with JSON body
  `{state_id, district_id, commodity_id, calculation_type: "d"|"m", start_date, end_date}`
  Daily rows look like `{t, cmdty, district_id, district, p_min, p_max, p_modal}`.
  `district_id` is required (omitting it returns a validation error).

## Not used
The site's "Download Data" button needs an email one-time code on another host
(`api.ceda.ashoka.edu.in`). Not needed, because the API exposes the same fields.

## Known behaviour
- Latest date available is 30/10/2025 (shown by the site itself).
- Long date ranges are slow and often time out; short windows are safer.
- Speed varies by time of day. In the cloud sandbox and in an early GitHub run the server hung
  (even simple GETs) and long monthly ranges timed out; a later GitHub run was fast. The client
  must therefore be patient, resumable and retry later.

## Tamil Nadu probe, GitHub Actions run, 2026-12-15 (0 failures out of ~510 requests)
- Median request 1.0 s, max 22.6 s. Server speed varies by time: earlier runs timed out at ~100 s.
- `state_id=0, district_id=0` = all-India aggregate: one row per day.
- `state_id=33, district_id=0` = Tamil Nadu aggregate: **one row per day**, not one per district.
  So per-district data needs one request per district.
- Districts differ in coverage: for onion and tomato, Coimbatore had data in a 7-day window and
  Chennai had none. Rice had no Tamil Nadu data in that window.
- Tamil Nadu has **84 of 453 commodities** with data in the last 14 days (max 13 of 14 days).
- History: data exists in every sampled year 2005-2025 for maize and groundnut. 2005 was the
  first year probed, so the true start may be earlier.
- Unknown still: largest date window the server answers reliably; which (district, commodity)
  pairs are active; total rows.

## Tamil Nadu discovery run, GitHub Actions, 2026-12-15 (3,151 requests, 1 failed)
- 84 crops have state-level data in the last 14 days.
- **1,681 of 2,688 (district, crop) pairs (62.6%) are active** in that window.
  Chennai and Tiruppur have no active crop; Salem (74), Coimbatore and Madurai (71) have the most.
- **One request can cover 21 years.** A 7,665-day window answered in about 1 second:
  Maize at state level returned 7,035 rows. So a full backfill is roughly one request per series.
- History depth varies by pair: Ginger (Green) in its busiest district stops at 469 rows however
  wide the window, so that series only starts recently.
- 141 of 3,151 requests took over 10 s; one timed out at 60 s. Median 1.0 s.
- Planned backfill: 453 state series + 2,688 district series = 3,141 requests (about 1 hour).
  Using all pairs (not only the 1,681 active) also catches series that stopped before Oct 2025.

## Open questions
- Earliest date per series (a downloader should record min and max date per request).
- Total rows (estimate after backfill).

## Findings from the full Tamil Nadu download (Dec 2025 snapshot, data to 30 Oct 2025)

Counts only; the prices themselves are private.

**Size.** 1,528,763 price rows (2,842 district/crop series with data, 32 districts, 176 crops,
2001-03 to 2025-10) and 1,220,596 arrivals rows. No duplicate rows in the real source (the
synthetic sample has some on purpose, to exercise the de-duplication).

**Coverage jumped in 2024.** District series reporting per year: about 250 in 2023, about 2,100
in 2024. Most of the new series are short, so only 84 series (74 district, 10 state-level) have
enough steady history to forecast. Even among series with 2+ years of history, the median share
of weeks with a price is only 22%.

**Unit switch on 8 July 2024.** Series that first appeared in 2024 are in Rs/kg up to 7 July
2024 and Rs/quintal from 8 July on. About 1,100 series step by about 100x on that same day
(daily medians sit at 0.011x their later level through 7 July and 1.1x from 8 July). Silver
repairs this narrowly and visibly: only series with no data before 2024 whose post-switch
median is 30-300x their pre-switch median get their earlier values multiplied by 100, and each
repaired row is marked `flag_unit_rescaled`. Result: 22,543 rows in 1,208 series repaired;
suspect-price rows fell from about 13,000 to 8,457. The forecast result did not change, because
the forecast series all pre-date 2024.

**Other unit problems.** A price below Rs 1 per quintal is never real (Coconut Seed, 2015-16,
per-nut prices in a per-quintal series); silver flags it. After the repair, 70 series across 41
crops still show a sustained 20x level shift (for example short per-kg stretches inside 2024 in
state-level aggregates such as red chilli). They are reported, not repaired.

**Min/max entry errors.** 1,842 rows have min above max. Silver flags them and blanks min and max
in gold, but keeps the modal price (the modal price itself is fine in these rows).

**Arrivals.** No clean unit step, but rows are missing from about 1 July to 4 August 2024 and the
typical per-row volume drops afterwards. Not repaired; arrivals are used only as a weak feature.
