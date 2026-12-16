import json
from datetime import date

import httpx
import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")

from mandi.quality import alerts, checks
from mandi.quality.checks import CheckResult
from mandi.spark import get_spark


@pytest.fixture(scope="module")
def spark():
    s = get_spark("tests-quality", shuffle_partitions=2)
    yield s
    s.stop()


def fact(spark, rows):
    cols = ["level", "state_id", "district_id", "commodity_id", "date", "p_modal", "price_suspect"]
    return spark.createDataFrame([(*r,) for r in rows], cols).selectExpr(
        "level", "cast(state_id as int) state_id", "cast(district_id as int) district_id",
        "cast(commodity_id as int) commodity_id", "cast(date as date) date",
        "cast(p_modal as double) p_modal", "price_suspect")


GOOD = [("district", 33, 608, 4, "2025-10-29", 2000.0, False),
        ("district", 33, 608, 4, "2025-10-30", 2100.0, False)]


def test_duplicates_are_caught(spark):
    df = fact(spark, GOOD + [GOOD[0]])
    assert not checks.check_unique_keys(df, "t").passed
    assert checks.check_unique_keys(fact(spark, GOOD), "t").passed


def test_stale_data_is_caught(spark):
    df = fact(spark, GOOD)
    assert checks.check_freshness(df, date(2025, 11, 2), max_lag_days=3).passed
    r = checks.check_freshness(df, date(2025, 11, 9), max_lag_days=3)
    assert not r.passed and r.observed == 10


def test_suspect_share_threshold(spark):
    rows = [("district", 33, 1, 4, f"2025-01-{d:02d}", 10.0, d == 1) for d in range(1, 11)]
    assert not checks.check_suspect_share(fact(spark, rows), max_share=0.05).passed
    assert checks.check_suspect_share(fact(spark, rows), max_share=0.2).passed


def test_insane_prices_are_caught(spark):
    rows = GOOD + [("district", 33, 608, 4, "2025-10-28", 99_999_999.0, False)]
    assert checks.check_price_range(fact(spark, rows)).observed == 1


def test_orphan_ids_are_caught(spark):
    f = fact(spark, GOOD)
    dim_d = spark.createDataFrame([(999,)], ["district_id"])
    dim_c = spark.createDataFrame([(4,)], ["commodity_id"])
    r = checks.check_dimension_coverage(f, dim_d, dim_c)
    assert [x.passed for x in r] == [False, True]


def test_null_columns_are_caught(spark):
    rows = GOOD + [("district", 33, 608, None, "2025-10-28", 5.0, False)]
    res = checks.check_not_null(fact(spark, rows), "f", ["commodity_id", "level"])
    assert [r.passed for r in res] == [False, True]


def test_bronze_failed_series_uses_latest_status(tmp_path):
    m = tmp_path / "manifest.jsonl"
    lines = [{"key": "a", "status": "error"}, {"key": "a", "status": "ok"},
             {"key": "b", "status": "error"}]
    m.write_text("".join(json.dumps(x) + "\n" for x in lines))
    r = checks.check_bronze_errors(m)
    assert not r.passed and r.observed == 1  # a was retried successfully, b still failing


def test_volume_drop_is_a_warning():
    assert checks.check_volume_vs_previous(100, 100).passed
    r = checks.check_volume_vs_previous(70, 100)
    assert not r.passed and r.severity == "warn"
    assert checks.check_volume_vs_previous(5, None).passed


def ok(name="a", sev="error"):
    return CheckResult(name, sev, True, 0, "", "fine")


def bad(name, sev):
    return CheckResult(name, sev, False, 1, "", f"{name} broke")


def test_no_alert_when_all_pass():
    assert alerts.format_alert([ok(), ok("b")], "2025-10-30") is None


def test_alert_lists_errors_before_warnings():
    text = alerts.format_alert([bad("w", "warn"), ok(), bad("e", "error")], "run1")
    lines = text.splitlines()
    assert lines[0] == "mandilens run1: 1 error(s), 1 warning(s)"
    assert lines[1].startswith("- [error] e") and lines[2].startswith("- [warn] w")


def test_telegram_sends_only_when_configured(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    sent = []

    def handler(req: httpx.Request) -> httpx.Response:
        sent.append((str(req.url), json.loads(req.read())))
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    assert alerts.send_telegram("hi", transport=transport) is False and sent == []
    assert alerts.send_telegram("hi", "TOK", "42", transport=transport) is True
    assert sent == [("https://api.telegram.org/botTOK/sendMessage",
                     {"chat_id": "42", "text": "hi"})]


def test_unstable_series_detected(spark):
    # one series where 20% of 40 rows are suspect, one clean series
    rows = [("district", 33, 1, 4, f"2025-01-{d:02d}", 10.0, d <= 8) for d in range(1, 31)]
    rows += [("district", 33, 1, 4, f"2025-02-{d:02d}", 10.0, d <= 2) for d in range(1, 11)]
    rows += [("district", 33, 2, 4, f"2025-01-{d:02d}", 10.0, False) for d in range(1, 31)]
    r = checks.check_unstable_series(fact(spark, rows), max_share=0.05, max_series=0)
    assert not r.passed and r.observed == 1
