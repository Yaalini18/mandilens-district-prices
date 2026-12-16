import json
import time
from datetime import date

import httpx

from mandi.ingest import backfill
from mandi.ingest.backfill import Bronze, Series
from mandi.ingest.client import CedaClient

START, END = date(2000, 1, 1), date(2025, 10, 30)
FAR = time.monotonic() + 3600


def make_client(handler) -> CedaClient:
    return CedaClient(delay=0, transport=httpx.MockTransport(handler))


def server(rows_by_commodity: dict[int, int], failing: set[int] = frozenset()):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.read())
        c = body["commodity_id"]
        if c in failing:
            return httpx.Response(400, json={"error": "bad"})  # 4xx: not retried, fails fast
        n = rows_by_commodity.get(c, 0)
        return httpx.Response(200, json={"data": [{"t": f"2025-01-{i + 1:02d}", "p_modal": 1}
                                                  for i in range(n)]})
    return handler


def test_statuses_ok_empty_error_and_raw_data_kept(tmp_path):
    bronze = Bronze(tmp_path, "r1")
    plan = [Series("prices", 33, 0, c) for c in (1, 2, 3)]
    counts = backfill.run(make_client(server({1: 3}, failing={3})), bronze, plan, START, END,
                          FAR, log=lambda m: None)
    assert dict(counts) == {"ok": 1, "empty": 1, "error": 1}
    latest = bronze.latest()
    assert latest["prices|33|0|1"]["rows"] == 3
    saved = [json.loads(line) for line in bronze.part.read_text().splitlines()]
    assert len(saved) == 1 and saved[0]["data"][0] == {"t": "2025-01-01", "p_modal": 1}


def test_resume_skips_done_and_retries_errors(tmp_path):
    plan = [Series("prices", 33, 0, c) for c in (1, 2, 3)]
    backfill.run(make_client(server({1: 3}, failing={3})), Bronze(tmp_path, "r1"), plan, START,
                 END, FAR, log=lambda m: None)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.read())["commodity_id"])
        return httpx.Response(200, json={"data": [{"t": "2025-02-01", "p_modal": 5}]})

    counts = backfill.run(make_client(handler), Bronze(tmp_path, "r2"), plan, START, END, FAR,
                          log=lambda m: None)
    assert calls == [3]  # only the earlier error is fetched again
    assert dict(counts) == {"ok": 1}
    assert Bronze(tmp_path, "x").latest()["prices|33|0|3"]["status"] == "ok"


def test_stops_after_consecutive_errors(tmp_path):
    plan = [Series("prices", 33, 0, c) for c in range(1, 11)]
    counts = backfill.run(make_client(server({}, failing=set(range(1, 11)))),
                          Bronze(tmp_path, "r1"), plan, START, END, FAR,
                          max_consecutive_errors=3, log=lambda m: None)
    assert counts["error"] == 3


def test_stops_when_time_is_up(tmp_path):
    plan = [Series("prices", 33, 0, c) for c in (1, 2)]
    counts = backfill.run(make_client(server({1: 1})), Bronze(tmp_path, "r1"), plan, START, END,
                          deadline=time.monotonic() - 1, log=lambda m: None)
    assert sum(counts.values()) == 0


def test_quantities_planned_only_where_prices_exist(tmp_path):
    bronze = Bronze(tmp_path, "r1")
    plan = backfill.plan_prices(33, [7], [1, 2])
    backfill.run(make_client(server({1: 2})), bronze, plan, START, END, FAR, log=lambda m: None)
    q = backfill.plan_quantities(bronze)
    assert {(s.district_id, s.commodity_id) for s in q} == {(0, 1), (7, 1)}
    assert all(s.endpoint == "quantities" for s in q)


def test_plan_puts_state_level_first():
    plan = backfill.plan_prices(33, [10, 11], [1, 2])
    assert [s.district_id for s in plan[:2]] == [0, 0]
    assert len(plan) == 2 + 2 * 2


def test_summary_counts_rows_and_dates(tmp_path):
    bronze = Bronze(tmp_path, "r1")
    backfill.run(make_client(server({1: 3, 2: 2})), bronze,
                 [Series("prices", 33, 0, c) for c in (1, 2, 3)], START, END, FAR,
                 log=lambda m: None)
    s = backfill.summarize_bronze(tmp_path)
    assert s["prices"]["rows"] == 5
    assert s["prices"]["series"] == {"ok": 2, "empty": 1}
    assert (s["prices"]["first_date"], s["prices"]["last_date"]) == ("2025-01-01", "2025-01-03")


def test_prune_drops_districts_for_crops_empty_at_state_level(tmp_path):
    bronze = Bronze(tmp_path, "r1")
    plan = backfill.plan_prices(33, [10, 11], [1, 2])
    state = [s for s in plan if s.district_id == 0]
    backfill.run(make_client(server({1: 3})), bronze, state, START, END, FAR, log=lambda m: None)
    kept = backfill.prune_to_active_crops(plan, bronze)
    # crop 2 is empty statewide, so its district series are skipped; state rows always stay
    assert {(s.district_id, s.commodity_id) for s in kept} == {(0, 1), (0, 2), (10, 1), (11, 1)}


def test_prune_keeps_crops_whose_state_series_errored(tmp_path):
    bronze = Bronze(tmp_path, "r1")
    plan = backfill.plan_prices(33, [10], [1])
    backfill.run(make_client(server({}, failing={1})), bronze,
                 [s for s in plan if s.district_id == 0], START, END, FAR, log=lambda m: None)
    assert len(backfill.prune_to_active_crops(plan, bronze)) == 2  # unknown is not "empty"
