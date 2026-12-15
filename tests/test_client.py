import httpx
import pytest

from mandi.ingest.client import CedaClient


def make_client(handler) -> CedaClient:
    return CedaClient(delay=0, transport=httpx.MockTransport(handler))


def test_prices_sends_expected_body_and_returns_rows():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"data": [{"t": "2025-10-01", "p_modal": 2630}]})

    rows = make_client(handler).prices(9, 132, 1, __import__("datetime").date(2025, 10, 1),
                                      __import__("datetime").date(2025, 10, 5))
    assert rows == [{"t": "2025-10-01", "p_modal": 2630}]
    assert seen["path"] == "/api/prices"
    assert '"district_id":132' in seen["body"].replace(" ", "")


def test_client_error_is_not_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400, json={"error": "bad input"})

    with pytest.raises(httpx.HTTPStatusError):
        make_client(handler).states()
    assert len(calls) == 1
