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

## Open questions
- How far back does the history go?
- What share of the 289,920 (district x commodity) pairs has any data?
