import json
from pathlib import Path

from mandi import sample
from mandi.ingest import backfill


def test_generation_is_deterministic():
    assert sample.generate(7) == sample.generate(7)
    assert sample.generate(7) != sample.generate(8)


def test_row_layouts_match_the_real_api(tmp_path):
    s = sample.generate()
    state_p = s["prices|33|0|4"][0]
    dist_p = s["prices|33|632|4"][0]
    state_q = s["quantities|33|0|4"][0]
    dist_q = s["quantities|33|632|4"][0]
    assert set(state_p) == {"t", "cmdty", "state_id", "state", "p_min", "p_max", "p_modal"}
    assert set(dist_p) == {"t", "cmdty", "district_id", "district", "p_min", "p_max", "p_modal"}
    assert set(state_q) == {"t", "cmdty", "state_id", "state", "qty"}
    assert set(dist_q) == {"t", "cmdty", "state_id", "state", "district_id", "district", "qty"}
    assert state_p["t"] > s["prices|33|0|4"][-1]["t"]  # newest first, like the API


def test_defects_are_present_for_the_cleaning_stage_to_find():
    s = sample.generate()
    rows = [r for k, v in s.items() if k.startswith("prices|33|") and "|0|" not in k for r in v]
    keys = [(r["t"], r["cmdty"], r["district_id"]) for r in rows]
    assert len(keys) > len(set(keys)), "expected duplicates"
    assert any(r["district"] != sample.DISTRICTS[r["district_id"]] for r in rows), "name variants"
    assert max(r["p_modal"] for r in rows) > 20000, "expected a x10 unit typo"
    assert "prices|33|610|10" in s and s["prices|33|610|10"] == []  # empty series
    assert "prices|33|608|78" not in s  # failed series: no data at all


def test_bronze_files_are_readable_by_the_downloader_code(tmp_path):
    sample.write_bronze(tmp_path)
    latest = backfill.Bronze(tmp_path, "x").latest()
    statuses = {e["status"] for e in latest.values()}
    assert statuses == {"ok", "empty", "error"}
    summary = backfill.summarize_bronze(tmp_path)
    assert summary["prices"]["series"] == {"ok": 18, "empty": 1, "error": 1}
    assert summary["quantities"]["series"] == {"ok": 18}
    assert summary["prices"]["first_date"] == "2025-01-01"


def test_committed_sample_matches_generator(tmp_path):
    committed = Path(__file__).resolve().parents[1] / "sample" / "bronze"
    if not committed.exists():
        return  # generated later in the repo's history
    sample.write_bronze(tmp_path)
    for name in ("manifest.jsonl", "data/part-sample.jsonl"):
        assert (tmp_path / name).read_text() == (committed / name).read_text(), \
            "sample is stale: run scripts/make_sample.py"
    assert json.loads((committed / "manifest.jsonl").read_text().splitlines()[0])["key"]
