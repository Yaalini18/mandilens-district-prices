"""Silver-layer tests. They start a local Spark, so they are slower (about 30 s)."""
import json
from pathlib import Path

import pytest

pytest.importorskip("pyspark")
pytest.importorskip("delta")

from mandi.spark import get_spark
from mandi.transform import silver

SAMPLE = Path(__file__).resolve().parents[1] / "sample" / "bronze"


@pytest.fixture(scope="module")
def spark():
    s = get_spark("tests", shuffle_partitions=2)
    yield s
    s.stop()


@pytest.fixture(scope="module")
def sample_silver(spark, tmp_path_factory):
    out = tmp_path_factory.mktemp("silver")
    silver.write_delta(silver.build_prices(spark, SAMPLE), out / "prices")
    silver.write_delta(silver.build_quantities(spark, SAMPLE), out / "quantities")
    return out


def load(spark, path):
    return spark.read.format("delta").load(str(path))


def test_one_row_per_natural_key(spark, sample_silver):
    p = load(spark, sample_silver / "prices")
    assert p.count() == 4856  # 4,896 raw rows minus 40 injected duplicates
    assert p.select(*silver.NATURAL_KEY).distinct().count() == p.count()


def test_state_rows_have_no_district_and_district_rows_have_one(spark, sample_silver):
    p = load(spark, sample_silver / "prices")
    assert p.where("level = 'state' AND district_id IS NOT NULL").count() == 0
    assert p.where("level = 'district' AND district_id IS NULL").count() == 0
    assert p.where("level = 'district' AND district IS NULL").count() == 0


def test_spelling_variants_collapse_to_one_name_per_id(spark, sample_silver):
    p = load(spark, sample_silver / "prices")
    names = {r["district"] for r in p.where("level = 'district'").select("district").collect()}
    assert names == {"Salem", "Erode", "Madurai", "Coimbatore"}


def test_unit_typos_are_flagged_not_deleted(spark, sample_silver):
    p = load(spark, sample_silver / "prices")
    flagged = p.where("flag_outlier").collect()
    assert len(flagged) == 6  # exactly the x10 typos injected into the sample
    assert all(8 < r["p_modal"] / r["rolling_median"] < 12 for r in flagged)
    assert p.where("is_suspect").count() == 6


def test_quantities_built_and_unique(spark, sample_silver):
    q = load(spark, sample_silver / "quantities")
    assert q.count() > 0
    assert q.select(*silver.NATURAL_KEY).distinct().count() == q.count()
    assert q.where("flag_nonpositive").count() == 0


def test_delta_is_partitioned_by_year(sample_silver):
    assert (sample_silver / "prices" / "year=2025").is_dir()
    assert (sample_silver / "prices" / "_delta_log").is_dir()


def test_rebuilding_is_idempotent(spark, sample_silver):
    silver.write_delta(silver.build_prices(spark, SAMPLE), sample_silver / "prices")
    assert load(spark, sample_silver / "prices").count() == 4856


def test_latest_fetched_copy_wins(spark, tmp_path):
    def row(price):
        return {"t": "2025-03-01", "cmdty": "Maize", "district_id": 5, "district": "salem ",
                "p_min": 1, "p_max": 99, "p_modal": price}
    lines = [{"key": "prices|33|5|4", "fetched_at": "2025-12-01T00:00:00+00:00",
              "data": [row(10)]},
             {"key": "prices|33|5|4", "fetched_at": "2025-12-09T00:00:00+00:00",
              "data": [row(20)]}]
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "part-x.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    rows = silver.build_prices(spark, tmp_path).collect()
    assert len(rows) == 1
    assert rows[0]["p_modal"] == 20.0
    assert rows[0]["district"] == "Salem"


def test_swapped_min_max_does_not_make_the_modal_price_suspect(spark, tmp_path):
    row = {"t": "2025-03-01", "cmdty": "Maize", "district_id": 5, "district": "Salem",
           "p_min": 3000, "p_max": 2000, "p_modal": 2500}  # min and max entered the wrong way round
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "p.jsonl").write_text(json.dumps(
        {"key": "prices|33|5|4", "fetched_at": "2025-12-01T00:00:00+00:00", "data": [row]}) + "\n")
    r = silver.build_prices(spark, tmp_path).collect()[0]
    assert r["flag_modal_outside_range"] and not r["is_suspect"]


def test_price_below_floor_is_suspect(spark, tmp_path):
    rows = [{"t": f"2025-03-{d:02d}", "cmdty": "Coconut Seed", "district_id": 5, "district": "Erode",
             "p_min": 0.5, "p_max": 1.0, "p_modal": 0.8 if d > 1 else 0.7} for d in range(1, 21)]
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "p.jsonl").write_text(json.dumps(
        {"key": "prices|33|5|4", "fetched_at": "2025-12-01T00:00:00+00:00", "data": rows}) + "\n")
    out = silver.build_prices(spark, tmp_path).collect()
    # the whole series sits below Rs 1, so the rolling median cannot catch it; the floor does
    assert all(r["is_suspect"] and r["flag_below_floor"] and not r["flag_outlier"] for r in out)


def _series(tmp_path, rows_by_key):
    (tmp_path / "data").mkdir(exist_ok=True)
    lines = [{"key": k, "fetched_at": "2025-12-01T00:00:00+00:00", "data": rows}
             for k, rows in rows_by_key.items()]
    (tmp_path / "data" / "p.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


def _rows(start, n, price, did=5):
    from datetime import timedelta
    return [{"t": (start + timedelta(days=i)).isoformat(), "cmdty": "Tomato", "district_id": did,
             "district": "Salem", "p_min": price, "p_max": price, "p_modal": price}
            for i in range(n)]


def test_new_2024_series_in_kg_are_rescaled_to_quintal(spark, tmp_path):
    from datetime import date
    kg = _rows(date(2024, 3, 1), 40, 25) + _rows(date(2024, 7, 8), 60, 2500)  # 100x switch
    _series(tmp_path, {"prices|33|5|78": kg})
    out = {r["date"]: r for r in silver.build_prices(spark, tmp_path).collect()}
    assert out[date(2024, 3, 1)]["p_modal"] == 2500.0 and out[date(2024, 3, 1)]["flag_unit_rescaled"]
    assert out[date(2024, 7, 8)]["p_modal"] == 2500.0 and not out[date(2024, 7, 8)]["flag_unit_rescaled"]
    assert not any(r["is_suspect"] for r in out.values())  # the repaired series is now consistent


def test_old_series_and_ordinary_moves_are_left_alone(spark, tmp_path):
    from datetime import date
    old = _rows(date(2015, 1, 1), 30, 2000) + _rows(date(2024, 3, 1), 40, 25) \
        + _rows(date(2024, 7, 8), 60, 2500)  # has history before 2024: not repaired
    calm = _rows(date(2024, 3, 1), 40, 2000, did=6) + _rows(date(2024, 7, 8), 60, 2400, did=6)
    _series(tmp_path, {"prices|33|5|78": old, "prices|33|6|78": calm})
    out = silver.build_prices(spark, tmp_path).collect()
    assert not any(r["flag_unit_rescaled"] for r in out)


def test_sharing_one_parse_gives_the_same_tables(spark):
    flat = silver.read_all(spark, SAMPLE)
    shared_p, shared_q = silver.build_prices(spark, SAMPLE, flat), silver.build_quantities(
        spark, SAMPLE, flat)
    alone_p, alone_q = silver.build_prices(spark, SAMPLE), silver.build_quantities(spark, SAMPLE)
    assert shared_p.exceptAll(alone_p).count() == 0 and alone_p.exceptAll(shared_p).count() == 0
    assert shared_q.exceptAll(alone_q).count() == 0 and alone_q.exceptAll(shared_q).count() == 0
    flat.unpersist()
