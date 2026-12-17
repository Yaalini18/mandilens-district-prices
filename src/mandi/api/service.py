"""Price queries for the API and the dashboard. Fixed SQL with `?` parameters, no model involved.

Every name coming from a user is checked against the real lists first, and values are bound as
parameters, so nothing user-typed is ever pasted into the SQL text.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from mandi.ai.engine import QueryEngine

FREQS = {
    "daily": ("fact_daily", "date", "p_modal", "p_min", "p_max", "qty"),
    "weekly": ("agg_weekly", "week", "avg_modal", "min_price", "max_price", "total_qty"),
    "monthly": ("agg_monthly", "month", "avg_modal", "min_price", "max_price", "total_qty"),
}
MAX_POINTS = 5000


class NotFound(ValueError):
    """An unknown district, crop or option."""


@dataclass
class Table:
    columns: list[str]
    rows: list[tuple]

    def records(self) -> list[dict]:
        return [dict(zip(self.columns, r, strict=True)) for r in self.rows]


def _parse_date(value: str | dt.date | None, default: dt.date) -> dt.date:
    if value is None or value == "":
        return default
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(value)
    except ValueError as err:
        raise ValueError(f"not a date (use YYYY-MM-DD): {value!r}") from err


class PriceService:
    def __init__(self, engine: QueryEngine, source: str):
        self.engine, self.source = engine, source
        self.districts = engine.distinct("dim_district", "district")
        self.crops = engine.distinct("dim_commodity", "commodity")
        first, last = engine.run("SELECT MIN(date), MAX(date) FROM fact_daily").rows[0]
        self.first_date, self.last_date = first, last

    # ---- helpers
    def _check(self, crop: str, district: str | None) -> None:
        if crop not in self.crops:
            raise NotFound(f"unknown crop {crop!r}")
        if district is not None and district not in self.districts:
            raise NotFound(f"unknown district {district!r}")

    def _query(self, sql: str, params: list, max_rows: int = MAX_POINTS) -> Table:
        r = self.engine.run(sql, max_rows=max_rows, params=params)
        return Table(r.columns, r.rows)

    # ---- public
    def meta(self) -> dict:
        return {"source": self.source, "districts": self.districts, "crops": self.crops,
                "first_date": self.first_date.isoformat(), "last_date": self.last_date.isoformat(),
                "frequencies": list(FREQS)}

    def available(self, district: str | None = None, crop: str | None = None) -> list[str]:
        """Crops with prices in a district, or districts with prices for a crop."""
        if district is not None and district in self.districts:
            t = self._query("SELECT DISTINCT commodity FROM fact_daily WHERE level = 'district' "
                            "AND district = ? AND p_modal IS NOT NULL ORDER BY commodity", [district])
        elif crop is not None and crop in self.crops:
            t = self._query("SELECT DISTINCT district FROM fact_daily WHERE level = 'district' "
                            "AND commodity = ? AND p_modal IS NOT NULL ORDER BY district", [crop])
        else:
            raise NotFound("give a known district or crop")
        return [r[0] for r in t.rows]

    def series(self, crop: str, district: str | None = None, start: str | dt.date | None = None,
               end: str | dt.date | None = None, freq: str = "weekly") -> Table:
        """Price over time. district=None means Tamil Nadu overall (the state-level series)."""
        if freq not in FREQS:
            raise NotFound(f"unknown frequency {freq!r}; use one of {', '.join(FREQS)}")
        self._check(crop, district)
        lo, hi = (_parse_date(start, self.first_date), _parse_date(end, self.last_date))
        if lo > hi:
            raise ValueError("start must not be after end")
        table, period, price, pmin, pmax, qty = FREQS[freq]
        where = f"level = ? AND commodity = ? AND {period} >= ? AND {period} <= ?"
        params: list = ["district" if district else "state", crop, lo, hi]
        if district:
            where += " AND district = ?"
            params.append(district)
        sql = (f"SELECT {period} AS period, {price} AS price, {pmin} AS price_min, "
               f"{pmax} AS price_max, {qty} AS arrivals FROM {table} WHERE {where} "
               "ORDER BY period")
        return self._query(sql, params)

    def compare(self, crop: str, start: str | dt.date | None = None,
                end: str | dt.date | None = None) -> Table:
        """Average price by district for one crop, highest first."""
        self._check(crop, None)
        lo, hi = (_parse_date(start, self.first_date), _parse_date(end, self.last_date))
        if lo > hi:
            raise ValueError("start must not be after end")
        return self._query(
            "SELECT district, AVG(p_modal) AS avg_price, COUNT(p_modal) AS price_days, "
            "SUM(qty) AS total_arrivals FROM fact_daily WHERE level = 'district' AND commodity = ? "
            "AND date >= ? AND date <= ? GROUP BY district HAVING COUNT(p_modal) > 0 "
            "ORDER BY avg_price DESC", [crop, lo, hi])

    def quality(self) -> dict:
        """Row counts and how many prices were flagged, for the About page."""
        n, suspect, levels = self.engine.run(
            "SELECT COUNT(*), SUM(CASE WHEN price_suspect THEN 1 ELSE 0 END), "
            "COUNT(DISTINCT district_id) FROM fact_daily").rows[0]
        return {"price_rows": n, "flagged_suspect": int(suspect or 0), "districts_with_data": levels,
                "crops": len(self.crops)}


def summarize(table: Table) -> dict:
    """Headline numbers for a price series (ignores empty periods)."""
    prices = [r[1] for r in table.rows if r[1] is not None]
    if not prices:
        return {"points": 0}
    last = next(r for r in reversed(table.rows) if r[1] is not None)
    return {"points": len(prices), "latest": last[1], "latest_period": str(last[0]),
            "mean": sum(prices) / len(prices), "min": min(prices), "max": max(prices)}
