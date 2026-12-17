import datetime as dt
from pathlib import Path

import httpx
import pytest

pytest.importorskip("duckdb")
pytest.importorskip("fastapi")

from fastapi.testclient import TestClient

from mandi.ai.engine import QueryEngine, build_serving_db_from_csv
from mandi.ai.text2sql import Answer
from mandi.api import service as svc
from mandi.api.app import RateLimiter, create_app, make_ask_fn

SAMPLE = Path(__file__).resolve().parents[1] / "sample" / "gold"


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    db = tmp_path_factory.mktemp("api") / "s.duckdb"
    build_serving_db_from_csv(SAMPLE, db)
    return svc.PriceService(QueryEngine(db), "test source")


@pytest.fixture()
def client(service):
    return TestClient(create_app(service))


# ---------- service ----------
def test_meta_lists_names_and_the_date_range(service):
    m = service.meta()
    assert m["districts"] == ["Coimbatore", "Erode", "Madurai", "Salem"]
    assert m["crops"] == ["Groundnut", "Maize", "Onion", "Tomato"]
    assert (m["first_date"], m["last_date"]) == ("2025-01-01", "2025-10-30")


def test_daily_series_matches_the_table(service):
    t = service.series("Maize", "Salem", "2025-03-01", "2025-03-31", "daily")
    direct = service.engine.con.execute(
        "SELECT date, p_modal FROM fact_daily WHERE level='district' AND district='Salem' AND "
        "commodity='Maize' AND date BETWEEN '2025-03-01' AND '2025-03-31' ORDER BY date").fetchall()
    assert [(r[0], r[1]) for r in t.rows] == direct and len(direct) > 15
    assert t.columns == ["period", "price", "price_min", "price_max", "arrivals"]


def test_weekly_and_monthly_series_use_their_tables(service):
    w = service.series("Onion", "Erode", freq="weekly")
    m = service.series("Onion", "Erode", freq="monthly")
    assert len(w.rows) > 30 and len(m.rows) == 10
    assert all(r[0].weekday() == 0 for r in w.rows)  # weeks start on Monday
    assert all(r[0].day == 1 for r in m.rows)


def test_state_level_series_when_no_district_is_given(service):
    t = service.series("Maize", None, freq="monthly")
    assert len(t.rows) == 10
    direct = service.engine.con.execute("SELECT avg_modal FROM agg_monthly WHERE level='state' "
                                        "AND commodity='Maize' ORDER BY month").fetchall()
    assert [r[1] for r in t.rows] == [d[0] for d in direct]


def test_compare_ranks_districts_by_average_price(service):
    t = service.compare("Maize")
    prices = [r[1] for r in t.rows]
    assert len(t.rows) == 4 and prices == sorted(prices, reverse=True)


def test_unknown_names_and_bad_input_are_refused(service):
    with pytest.raises(svc.NotFound):
        service.series("Maize", "Atlantis")
    with pytest.raises(svc.NotFound):
        service.series("Saffron", "Salem")
    with pytest.raises(svc.NotFound):
        service.series("Maize", "Salem", freq="hourly")
    with pytest.raises(ValueError):
        service.series("Maize", "Salem", start="31-12-2025")
    with pytest.raises(ValueError):
        service.series("Maize", "Salem", start="2025-06-01", end="2025-05-01")


def test_sql_injection_attempts_are_just_unknown_names(service):
    for evil in ("Salem' OR '1'='1", "Salem'; DROP TABLE fact_daily; --", "x' UNION SELECT 1 --"):
        with pytest.raises(svc.NotFound):
            service.series("Maize", evil)
        with pytest.raises(svc.NotFound):
            service.series(evil, "Salem")
    assert service.engine.con.execute("SELECT count(*) FROM fact_daily").fetchall()[0][0] > 0


def test_available_lists_what_exists(service):
    assert "Maize" in service.available(district="Salem")
    assert "Tomato" not in service.available(district="Salem")  # that series failed to download
    assert "Erode" not in service.available(crop="Groundnut")  # that series is empty
    with pytest.raises(svc.NotFound):
        service.available()


def test_summarize():
    t = svc.Table(["period", "price"], [(dt.date(2025, 1, 1), 10.0), (dt.date(2025, 1, 8), None),
                                        (dt.date(2025, 1, 15), 30.0)])
    s = svc.summarize(t)
    assert (s["points"], s["latest"], s["mean"], s["min"], s["max"]) == (2, 30.0, 20.0, 10.0, 30.0)
    assert svc.summarize(svc.Table(["period", "price"], [])) == {"points": 0}


# ---------- HTTP API ----------
def test_health_meta_prices_compare(client):
    assert client.get("/health").json() == {"status": "ok", "ask_enabled": False}
    assert "Salem" in client.get("/meta").json()["districts"]
    r = client.get("/prices", params={"crop": "Maize", "district": "Salem", "freq": "monthly"})
    body = r.json()
    assert r.status_code == 200 and body["summary"]["points"] == 10 and len(body["rows"]) == 10
    assert client.get("/compare", params={"crop": "Maize"}).json()["rows"][0]["district"]


def test_http_errors_are_clear(client):
    assert client.get("/prices", params={"crop": "Saffron"}).status_code == 404
    assert client.get("/prices", params={"crop": "Maize", "start": "nope"}).status_code == 422
    assert client.get("/prices").status_code == 422  # crop is required


# ---------- /ask ----------
class FakeLLM:
    def complete(self, messages):
        return "```sql\nSELECT COUNT(*) FROM dim_district\n```"


def ask_client(service, limiter=None, llm=None):
    return TestClient(create_app(service, make_ask_fn(service, llm or FakeLLM()), limiter))


def test_ask_is_off_without_a_model(client):
    r = client.post("/ask", json={"question": "how many districts?"})
    assert r.status_code == 503


def test_ask_answers_through_the_guarded_pipeline(service):
    c = ask_client(service)
    assert c.get("/health").json()["ask_enabled"] is True
    r = c.post("/ask", json={"question": "how many districts are there?"})
    assert r.status_code == 200 and r.json()["rows"] == [[4]] and r.json()["repaired"] is False


def test_ask_refuses_dangerous_sql_from_the_model(service):
    class Evil:
        def complete(self, messages):
            return "```sql\nDROP TABLE fact_daily\n```"

    r = ask_client(service, llm=Evil()).post("/ask", json={"question": "drop everything please"})
    assert r.status_code == 400 and "SELECT" in r.json()["detail"]
    assert service.engine.con.execute("SELECT count(*) FROM fact_daily").fetchall()[0][0] > 0


def test_ask_reports_a_dead_model_server(service):
    class Down:
        def complete(self, messages):
            raise httpx.ConnectError("refused")

    r = ask_client(service, llm=Down()).post("/ask", json={"question": "anything at all"})
    assert r.status_code == 502


def test_ask_validates_and_rate_limits(service):
    t = [0.0]
    c = ask_client(service, RateLimiter(2, 60.0, clock=lambda: t[0]))
    assert c.post("/ask", json={"question": "x"}).status_code == 422  # too short
    assert c.post("/ask", json={"question": "y" * 301}).status_code == 422  # too long
    ok = {"question": "how many districts?"}
    assert [c.post("/ask", json=ok).status_code for _ in range(3)] == [200, 200, 429]
    t[0] = 61.0  # a minute later the window has passed
    assert c.post("/ask", json=ok).status_code == 200


def test_rate_limiter_tracks_clients_separately():
    t = [0.0]
    lim = RateLimiter(1, 10.0, clock=lambda: t[0])
    assert lim.allow("a") and not lim.allow("a") and lim.allow("b")


def test_answer_object_is_what_the_endpoint_expects():
    assert Answer("q", ok=False).attempts == []


def test_many_threads_can_query_one_engine_safely(service):
    from concurrent.futures import ThreadPoolExecutor

    def work(i):
        crop = service.crops[i % len(service.crops)]
        return len(service.series(crop, None, freq="weekly").rows)

    with ThreadPoolExecutor(8) as pool:
        counts = list(pool.map(work, range(64)))
    assert all(c > 30 for c in counts)
