from mandi.ingest.coverage import summarize, to_markdown, wilson_interval


def test_wilson_contains_point_estimate_and_is_bounded():
    lo, hi = wilson_interval(30, 100)
    assert 0 <= lo < 0.30 < hi <= 1


def test_wilson_zero_successes_still_has_upper_bound():
    lo, hi = wilson_interval(0, 50)
    assert lo == 0.0 and 0 < hi < 0.1


def test_wilson_no_data():
    assert wilson_interval(0, 0) == (0.0, 1.0)


def _recs():
    return [
        {"phase": "A", "year": 2005, "rows": 0, "secs": 1.0},
        {"phase": "A", "year": 2006, "error": "TransientError", "secs": 80.0},
        {"phase": "A", "year": 2007, "rows": 12, "secs": 2.0},
        {"phase": "B", "rows": 40, "secs": 1.0},
        {"phase": "B", "rows": 0, "secs": 1.0},
        {"phase": "B", "rows": 0, "secs": 1.0},
        {"phase": "B", "rows": 20, "secs": 1.0},
        {"phase": "B", "error": "TransientError", "secs": 80.0},
    ]


def test_summarize_counts_and_ignores_failures():
    s = summarize(_recs(), total_pairs=1000)
    assert s["earliest_year_with_data"] == 2007  # failed 2006 request is not "no data"
    assert (s["b_requests"], s["b_failed"], s["b_answered"], s["b_with_data"]) == (5, 1, 4, 2)
    assert s["share_with_data"] == 0.5
    assert s["median_rows_when_present"] == 30
    lo, mid, hi = s["est_active_pairs"]
    assert lo < mid == 500 < hi


def test_summarize_with_nothing_answered_says_so():
    recs = [{"phase": "B", "error": "TransientError", "secs": 60.0}] * 3
    s = summarize(recs, total_pairs=1000)
    assert s["share_with_data"] is None and s["est_active_pairs"] is None
    assert "No phase B request was answered" in to_markdown(s)
