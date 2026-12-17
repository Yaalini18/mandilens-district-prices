import datetime
import json
from pathlib import Path

import duckdb
import httpx
import pytest

pytest.importorskip("duckdb")
pytest.importorskip("sqlglot")

from mandi.ai import evaluate as ev
from mandi.ai import prompt, text2sql
from mandi.ai.engine import QueryEngine
from mandi.ai.llm import OpenAICompatLLM
from mandi.ai.sqlguard import UnsafeSQL, validate

QUESTIONS = json.loads((Path(__file__).resolve().parents[1] / "eval" / "questions.json").read_text())


@pytest.fixture()
def db(tmp_path):
    path = tmp_path / "t.duckdb"
    con = duckdb.connect(str(path))
    con.execute("""CREATE TABLE fact_daily(level VARCHAR, state_id INT, district_id INT,
        district VARCHAR, commodity_id INT, commodity VARCHAR, date DATE, year INT,
        p_modal DOUBLE, p_min DOUBLE, p_max DOUBLE, qty DOUBLE, price_suspect BOOLEAN)""")
    rows = [("district", 33, 608, "Salem", 4, "Maize", f"2025-03-{d:02d}", 2025, 2000.0 + d,
             1900.0, 2100.0, 1.5, False) for d in range(1, 11)]
    rows += [("state", 33, None, None, 4, "Maize", "2025-03-01", 2025, 2100.0, 2000.0, 2200.0, 9.0,
              False)]
    con.executemany("INSERT INTO fact_daily VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.execute("CREATE TABLE dim_district(state_id INT, district_id INT, district VARCHAR)")
    con.execute("INSERT INTO dim_district VALUES (33, 608, 'Salem'), (33, 610, 'Erode')")
    con.execute("CREATE TABLE dim_commodity(commodity_id INT, commodity VARCHAR)")
    con.execute("INSERT INTO dim_commodity VALUES (4, 'Maize'), (23, 'Onion')")
    con.execute("CREATE TABLE agg_weekly(level VARCHAR, district VARCHAR, week DATE, avg_modal DOUBLE)")
    con.execute("CREATE TABLE agg_monthly(level VARCHAR, district VARCHAR, month DATE, avg_modal DOUBLE)")
    con.close()
    return path


# ---------- the guard ----------
@pytest.mark.parametrize("sql", [
    "DROP TABLE fact_daily", "DELETE FROM fact_daily", "UPDATE fact_daily SET qty = 0",
    "INSERT INTO dim_district VALUES (1, 1, 'x')", "SELECT 1; DROP TABLE fact_daily",
    "SELECT * FROM read_csv('/etc/passwd')", "SELECT * FROM '/etc/passwd'",
    "SELECT * FROM fact_daily WHERE district IN (SELECT * FROM read_parquet('x'))",
    "SELECT * FROM secrets", "SELECT * FROM main.fact_daily", "COPY fact_daily TO '/tmp/x.csv'",
    "ATTACH '/tmp/x.db'", "PRAGMA database_list", "SELECT getenv('HOME')", "show me prices",
    "INSTALL httpfs", "CREATE TABLE t AS SELECT 1", "SET enable_external_access = true",
])
def test_guard_refuses_anything_but_a_plain_select(sql):
    with pytest.raises(UnsafeSQL):
        validate(sql)


def test_guard_allows_normal_queries_and_caps_the_limit():
    assert validate("SELECT district FROM dim_district").endswith("LIMIT 200")
    assert validate("SELECT * FROM dim_district LIMIT 5").endswith("LIMIT 5")
    assert validate("SELECT * FROM fact_daily LIMIT 99999").endswith("LIMIT 200")
    assert "WITH" in validate("WITH a AS (SELECT * FROM agg_monthly) SELECT * FROM a")
    assert validate("SELECT district FROM dim_district;")  # trailing semicolon is fine


# ---------- the engine ----------
def test_engine_runs_a_query_and_returns_columns(db):
    r = QueryEngine(db).run("SELECT district, AVG(p_modal) AS m FROM fact_daily "
                            "WHERE level = 'district' GROUP BY district")
    assert r.columns == ["district", "m"] and r.rows == [("Salem", 2005.5)]


def test_engine_is_read_only_and_blocks_file_access_even_without_the_guard(db):
    engine = QueryEngine(db)
    with pytest.raises(duckdb.Error):
        engine.con.execute("DELETE FROM fact_daily")
    with pytest.raises(duckdb.Error):
        engine.con.execute("SELECT * FROM read_csv('/etc/passwd')").fetchall()


def test_engine_times_out_runaway_queries(db):
    engine = QueryEngine(db, timeout_s=0.3)
    with pytest.raises(duckdb.Error):
        engine.run("SELECT COUNT(*) FROM fact_daily a, fact_daily b, fact_daily c, fact_daily d, "
                   "fact_daily e, fact_daily f, fact_daily g, fact_daily h, fact_daily i, "
                   "fact_daily j, fact_daily k, fact_daily l")


# ---------- extracting SQL from a model reply ----------
@pytest.mark.parametrize("reply", [
    "```sql\nSELECT 1\n```", "Sure! Here you go:\n```sql\nSELECT 1;\n```\nHope it helps.",
    "```\nSELECT 1\n```", "```sql\nSELECT 1", "SELECT 1", "The answer is: SELECT 1;",
])
def test_extract_sql_handles_common_reply_shapes(reply):
    assert text2sql.extract_sql(reply) == "SELECT 1"


# ---------- the prompt ----------
def test_relevant_names_finds_exact_and_misspelled_crops():
    crops = ["Maize", "Onion", "Tomato", "Paddy(dhan)(common)", "Chili Red"]
    assert prompt.relevant_names("What is the price of onions in Salem?", crops) == ["Onion"]
    assert "Tomato" in prompt.relevant_names("price of tomatoe in Erode", crops)
    assert "Paddy(dhan)(common)" in prompt.relevant_names("how much is paddy today", crops)
    assert prompt.relevant_names("how many districts are there", crops) == []


def test_no_evaluation_question_or_gold_sql_leaks_into_the_prompt():
    text = json.dumps(prompt.build_messages("x", ["Salem"], ["Maize"]))
    for q in QUESTIONS:
        assert q["question"] not in text and q["gold_sql"] not in text


# ---------- the model client ----------
def test_llm_client_sends_greedy_chat_request_and_reads_the_reply():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(request.url), json.loads(request.read())
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello"}}]})

    llm = OpenAICompatLLM("http://x:1/", "m", api_key="K", transport=httpx.MockTransport(handler))
    assert llm.complete([{"role": "user", "content": "hi"}]) == "hello"
    assert seen["url"] == "http://x:1/v1/chat/completions"
    assert seen["body"]["temperature"] == 0 and seen["auth"] == "Bearer K"


# ---------- answering, repair and scoring ----------
class Scripted:
    """Fake model: returns replies in order and records what it was asked."""

    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def complete(self, messages):
        self.calls.append(messages)
        return self.replies.pop(0)


def test_answer_repairs_one_bad_query_using_the_error_message(db):
    llm = Scripted("```sql\nDROP TABLE fact_daily\n```",
                   "```sql\nSELECT COUNT(*) FROM dim_district\n```")
    a = text2sql.answer("how many districts?", llm, QueryEngine(db), ["Salem"], ["Maize"])
    assert a.ok and a.result.rows == [(2,)] and len(a.attempts) == 1
    assert "only SELECT" in llm.calls[1][-1]["content"]  # the model was told why it failed


def test_answer_gives_up_after_the_repair_budget(db):
    llm = Scripted("DROP TABLE x", "DROP TABLE y")
    a = text2sql.answer("q", llm, QueryEngine(db), [], [], max_repairs=1)
    assert not a.ok and len(a.attempts) == 2 and a.error


def test_results_match_rules():
    d = datetime.date(2025, 1, 1)
    assert ev.results_match([(1, 2.0)], [(1.0, 2.0004)], ordered=False)
    assert not ev.results_match([(1, 2.0)], [(1, 2.5)], ordered=False)
    assert ev.results_match([("a",), ("b",)], [("b",), ("a",)], ordered=False)
    assert not ev.results_match([("a",), ("b",)], [("b",), ("a",)], ordered=True)
    assert not ev.results_match([(1,)], [(1, 2)], ordered=False)  # an extra column is a miss
    assert not ev.results_match([(1,), (1,)], [(1,)], ordered=False)
    assert ev.results_match([(d,)], [(datetime.datetime(2025, 1, 1),)], ordered=False)


def test_is_ordered_looks_for_a_top_level_order_by():
    assert ev.is_ordered("SELECT a FROM t ORDER BY a")
    assert not ev.is_ordered("SELECT a FROM t WHERE a IN (SELECT a FROM u ORDER BY a)")


def test_evaluate_scores_a_perfect_and_a_wrong_model(db):
    engine = QueryEngine(db)
    qs = [{"id": 1, "question": "how many districts?", "difficulty": "easy",
           "gold_sql": "SELECT COUNT(*) FROM dim_district"},
          {"id": 2, "question": "list districts", "difficulty": "hard",
           "gold_sql": "SELECT district FROM dim_district ORDER BY district"}]
    perfect = Scripted("SELECT COUNT(*) FROM dim_district",
                       "SELECT district FROM dim_district ORDER BY district")
    recs = ev.evaluate(qs, perfect, engine, [], [])
    s = ev.summarize(recs)["all"]
    assert (s["correct"], s["total"], s["accuracy"], s["lenient_correct"]) == (2, 2, 1.0, 2)
    assert s["ci95"][1] == 1.0 and s["ci95"][0] < 0.5  # 2 of 2 is still very uncertain
    wrong = Scripted("SELECT COUNT(*) FROM fact_daily", "SELECT district FROM nowhere",
                     "SELECT district FROM nowhere")  # second question: retry also fails
    recs = ev.evaluate(qs, wrong, engine, [], [])
    s = ev.summarize(recs)
    assert s["all"]["correct"] == 0 and s["ran_ok"] == 1 and s["easy"]["total"] == 1


def test_a_model_server_error_is_a_miss_not_a_crash(db):
    class Down:
        def complete(self, messages):
            raise httpx.ConnectError("refused")

    recs = ev.evaluate(QUESTIONS[:2], Down(), QueryEngine(db), [], [])
    assert [r["matched"] for r in recs] == [False, False] and "ConnectError" in recs[0]["error"]


def test_lenient_matching_accepts_extra_or_reordered_columns_but_not_wrong_rows():
    strict, lenient = ev.results_match, ev.results_match_lenient
    assert not strict([("Erode",)], [("Erode", 2100.5)], ordered=False)
    assert lenient([("Erode",)], [("Erode", 2100.5)], ordered=False)
    assert lenient([(5, "w")], [("w", 5)], ordered=False)  # swapped columns
    assert not lenient([("Erode",)], [("Salem", 2100.5)], ordered=False)  # wrong value
    assert not lenient([("a",), ("b",)], [("a", 1)], ordered=False)  # wrong number of rows
    assert not lenient([(1, 2)], [(1,)], ordered=False)  # missing column


def test_wilson_interval_is_wide_for_30_questions_and_tight_for_many():
    lo, hi = ev.wilson(21, 30)
    assert 0.5 < lo < 0.55 and 0.80 < hi < 0.86  # 70% of 30 is anywhere from ~52% to ~83%
    lo, hi = ev.wilson(2100, 3000)
    assert hi - lo < 0.04
    assert ev.wilson(0, 0) == (0.0, 0.0)
