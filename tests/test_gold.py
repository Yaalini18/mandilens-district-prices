"""Gold-layer tests (local Spark; they reuse the synthetic sample)."""
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")

from mandi.spark import get_spark
from mandi.transform import gold, silver

SAMPLE = Path(__file__).resolve().parents[1] / "sample" / "bronze"


@pytest.fixture(scope="module")
def spark():
    s = get_spark("tests-gold", shuffle_partitions=2)
    yield s
    s.stop()


@pytest.fixture(scope="module")
def built(spark, tmp_path_factory):
    root = tmp_path_factory.mktemp("lake")
    silver.write_delta(silver.build_prices(spark, SAMPLE), root / "silver" / "prices")
    silver.write_delta(silver.build_quantities(spark, SAMPLE), root / "silver" / "quantities")
    counts = gold.build_gold(spark, root / "silver", root / "gold")
    return root / "gold", counts


def table(spark, root, name):
    return spark.read.format("delta").load(str(root / name))


def test_row_counts(built):
    _, counts = built
    # 18 series x 44 Monday-weeks (30 Dec 2024 .. 27 Oct 2025) = 792; x 10 months = 180
    assert counts == {"fact_daily": 4856, "agg_weekly": 792, "agg_monthly": 180,
                      "dim_district": 4, "dim_commodity": 4}


def test_weeks_start_on_monday(spark, built):
    w = table(spark, built[0], "agg_weekly")
    assert w.where("dayofweek(week) != 2").count() == 0  # Spark: 1=Sunday, 2=Monday


def test_suspect_prices_are_blank_not_zero(spark, built):
    f = table(spark, built[0], "fact_daily")
    bad = f.where("price_suspect").collect()
    assert len(bad) == 6
    assert all(r["p_modal"] is None for r in bad)
    assert f.where("p_modal = 0").count() == 0


def test_arrivals_joined_to_prices(spark, built):
    f = table(spark, built[0], "fact_daily")
    district = f.where("level = 'district'")
    assert district.where("qty IS NULL").count() == 0  # every district price day has arrivals


def test_state_level_rows_also_get_arrivals(spark, built):
    """district_id is NULL at state level; a plain join key would never match it."""
    f = table(spark, built[0], "fact_daily").where("level = 'state'")
    assert f.count() > 0 and f.where("qty IS NULL").count() == 0


def test_monthly_matches_daily_for_one_series(spark, built):
    gold_dir = built[0]
    f = table(spark, gold_dir, "fact_daily")
    m = table(spark, gold_dir, "agg_monthly")
    one = f.where("level = 'district' AND district = 'Salem' AND commodity = 'Maize' "
                  "AND date >= '2025-03-01' AND date < '2025-04-01'")
    mean = one.agg({"p_modal": "avg"}).collect()[0][0]
    row = m.where("level = 'district' AND district = 'Salem' AND commodity = 'Maize' "
                  "AND month = '2025-03-01'").collect()[0]
    assert row["avg_modal"] == pytest.approx(mean, abs=0.01)
    assert row["price_days"] == one.where("p_modal IS NOT NULL").count()


def test_bad_min_max_blanks_min_max_but_keeps_modal(spark, built):
    f = table(spark, built[0], "fact_daily")
    # nothing in the sample has inconsistent min/max, so just check the rule on a made-up row
    from pyspark.sql import Row
    prices = spark.createDataFrame([Row(
        level="district", state_id=33, district_id=5, district="Salem", commodity_id=4,
        commodity="Maize", date=__import__("datetime").date(2025, 3, 1), year=2025, p_min=3000.0,
        p_max=2000.0, p_modal=2500.0, is_suspect=False, flag_modal_outside_range=True,
        flag_nonpositive=False)])
    qty = f.limit(0).select("level", "state_id", "district_id", "commodity_id", "date", "qty") \
        .withColumn("flag_nonpositive", f.qty.isNull())
    row = gold.build_fact_daily(prices, qty).collect()[0]
    assert row["p_modal"] == 2500.0 and row["p_min"] is None and row["p_max"] is None
