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
- From the cloud sandbox the server often hung (even simple GETs). A coverage probe of
  2025-12 stopped after 5 consecutive failures and measured nothing. Size is still unknown.

## Open questions
- How far back does the history go?
- What share of the 289,920 (district x commodity) pairs has any data?
