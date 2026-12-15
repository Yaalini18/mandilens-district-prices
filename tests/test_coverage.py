from mandi.ingest.coverage import summarize, to_markdown


def rec(stage, **kw):
    base = {"stage": stage, "label": "x", "commodity_name": "Rice", "secs": 1.0}
    return {**base, **kw}


def test_summary_counts_active_commodities_and_ignores_failures():
    records = [
        rec("S1", label="state all districts", rows=14, distinct_districts=9, keys=["t"]),
        rec("S1", label="all-India", error="TransientError", secs=60.0),
        rec("S2", mode="state", commodity_name="Rice", rows=14),
        rec("S2", mode="state", commodity_name="Onion", rows=0),
        rec("S2", mode="state", commodity_name="Tomato", error="TransientError"),
        rec("S2", mode="state", commodity_name="Rice", rows=10),
        rec("S3", commodity_name="Rice", rows=7, year=2012),
        rec("S3", commodity_name="Rice", rows=0, year=2008),
        rec("S3", commodity_name="Rice", error="TransientError", year=2006),
    ]
    s = summarize(records)
    assert s["s2"] == {"mode": "state", "requests": 4, "failed": 1, "answered": 3,
                       "active_commodities": 1, "top_active": [("Rice", 14)]}
    assert s["s3"]["earliest_year_with_data"] == 2012  # failed 2006 is not "no data"
    assert s["s3"]["failed"] == 1
    assert s["max_secs"] == 60.0


def test_markdown_is_honest_when_nothing_worked():
    s = summarize([rec("S1", error="TransientError", secs=60.0)])
    md = to_markdown(s)
    assert "n/a" in md and "failed request is not the same as 'no data'" in md


def test_empty_records_do_not_crash():
    assert "No request completed." in to_markdown(summarize([]))
