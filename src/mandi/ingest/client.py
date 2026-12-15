"""Small, polite client for the CEDA Agri-Market chart API (district-level daily prices).

Source: CEDA, Ashoka University, built on data from the Directorate of Marketing &
Inspection (DMI), Ministry of Agriculture and Farmers Welfare, Government of India.
"""
from __future__ import annotations

import os
import time
from datetime import date

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

BASE_URL = "https://agmarknet.ceda.ashoka.edu.in"


class TransientError(Exception):
    """Network problem or 5xx: safe to retry."""


class CedaClient:
    def __init__(self, delay: float = 0.3, timeout: float = 60.0,
                 transport: httpx.BaseTransport | None = None,
                 base_url: str | None = None) -> None:
        self._delay = delay  # pause between calls so we stay gentle on their server
        self._http = httpx.Client(
            base_url=base_url or os.environ.get("MANDI_BASE_URL", BASE_URL), timeout=timeout,
            headers={"User-Agent": "mandi-pipeline/0.1 (learning project)"},
            transport=transport,
        )
        self._last_call = 0.0

    def _throttle(self) -> None:
        wait = self._delay - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    @retry(retry=retry_if_exception_type(TransientError), stop=stop_after_attempt(4),
           wait=wait_exponential(multiplier=1, min=1, max=20), reraise=True)
    def _request(self, method: str, path: str, **kwargs) -> dict:
        self._throttle()
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.TransportError as exc:  # timeouts, resets
            raise TransientError(str(exc)) from exc
        if resp.status_code >= 500 or resp.status_code == 429:
            raise TransientError(f"HTTP {resp.status_code}")
        resp.raise_for_status()  # other 4xx are our bug: do not retry
        return resp.json()

    # --- reference data ---
    def categories(self) -> list[dict]:
        return self._request("GET", "/api/categories")["data"]

    def commodities(self) -> list[dict]:
        return self._request("GET", "/api/commodities")["data"]

    def states(self) -> list[dict]:
        return self._request("GET", "/api/states")["data"]

    def districts(self, state_id: int) -> list[dict]:
        return self._request("GET", "/api/districts", params={"state_id": state_id})["data"]

    # --- facts ---
    def _fact(self, endpoint: str, state_id: int, district_id: int, commodity_id: int,
              start: date, end: date, calc: str = "d") -> list[dict]:
        body = {"state_id": state_id, "district_id": district_id, "commodity_id": commodity_id,
                "calculation_type": calc, "start_date": start.isoformat(), "end_date": end.isoformat()}
        return self._request("POST", endpoint, json=body)["data"]

    def prices(self, state_id, district_id, commodity_id, start: date, end: date, calc="d"):
        return self._fact("/api/prices", state_id, district_id, commodity_id, start, end, calc)

    def quantities(self, state_id, district_id, commodity_id, start: date, end: date, calc="d"):
        return self._fact("/api/quantities", state_id, district_id, commodity_id, start, end, calc)

    def close(self) -> None:
        self._http.close()
