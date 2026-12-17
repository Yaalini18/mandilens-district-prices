from pathlib import Path

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("duckdb")

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


def run(monkeypatch):
    monkeypatch.delenv("MANDI_DB", raising=False)
    monkeypatch.delenv("MANDI_LLM_URL", raising=False)
    return AppTest.from_file(APP, default_timeout=60).run()


def test_app_loads_on_the_sample_without_errors(monkeypatch):
    at = run(monkeypatch)
    assert not at.exception
    assert "Synthetic sample" in at.warning[0].value  # the warning banner says the data is synthetic
    assert [t.label for t in at.tabs] == ["Prices over time", "Compare districts", "Ask a question",
                                          "About the data"]
    assert len(at.metric) == 4 and at.metric[0].value.startswith("₹")


def test_changing_the_crop_and_place_updates_the_page(monkeypatch):
    at = run(monkeypatch)
    before = at.metric[0].value
    at.selectbox(key="crop").select("Onion").run()
    assert not at.exception
    at.selectbox(key="area").select("Salem").run()
    assert not at.exception and at.metric[0].value != before
    assert "Salem" in [o for o in at.selectbox(key="area").options]


def test_place_choices_only_list_districts_that_have_the_crop(monkeypatch):
    at = run(monkeypatch)
    at.selectbox(key="crop").select("Groundnut").run()
    options = at.selectbox(key="area").options
    assert "Erode" not in options  # the Erode groundnut series is empty in the sample
    assert options[0].startswith("Tamil Nadu")


def test_compare_tab_and_ask_tab_without_a_model(monkeypatch):
    at = run(monkeypatch)
    at.selectbox(key="crop_compare").select("Maize").run()
    assert not at.exception
    assert any("Qwen2.5-Coder 7B" in i.value for i in at.info)  # ask tab explains it is recorded
