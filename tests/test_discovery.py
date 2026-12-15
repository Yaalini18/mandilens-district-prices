from mandi.ingest.discovery import largest_window_ok, summarize, to_markdown


def r(stage, **kw):
    return {"stage": stage, "scope": None, "district": 1, "district_name": "Chennai",
            "commodity": 1, "commodity_name": "Rice", "days": None, "secs": 1.0, **kw}


def test_summary_counts_pairs_and_ignores_failures():
    recs = [
        r("A", rows=13), r("A", commodity_name="Onion", rows=0),
        r("A", commodity_name="Tomato", error="TransientError"),
        r("D", rows=13), r("D", district_name="Salem", rows=0),
        r("D", district_name="Salem", commodity_name="Onion", rows=9),
        r("D", district_name="Madurai", error="TransientError"),
    ]
    s = summarize(recs)
    assert s["a"]["active_crops"] == 1 and s["a"]["failed"] == 1
    assert s["d"]["answered"] == 3 and s["d"]["failed"] == 1
    assert s["d"]["active_pairs"] == 2
    assert s["d"]["per_district"] == {"Chennai": 1, "Salem": 1}
    assert len(s["active_pairs"]) == 2


def test_largest_window_ignores_errors_and_slow_answers():
    w = [
        {"scope": "state", "days": 365, "rows": 300, "secs": 2.0, "error": None},
        {"scope": "state", "days": 1095, "rows": 900, "secs": 30.0, "error": None},
        {"scope": "state", "days": 1825, "rows": 0, "secs": 150.0, "error": "TransientError"},
        {"scope": "district", "days": 365, "rows": 10, "secs": 100.0, "error": None},
    ]
    assert largest_window_ok(w, "state") == 1095
    assert largest_window_ok(w, "district") is None


def test_markdown_handles_empty_run():
    md = to_markdown(summarize([]), "t")
    assert "No district request was answered" in md and "No request completed" in md
