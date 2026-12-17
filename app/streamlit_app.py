"""MandiLens dashboard (Streamlit). Run:  uv run streamlit run app/streamlit_app.py

Data: the committed synthetic sample by default; set MANDI_DB to use a real serving database.
The "Ask" tab needs a local model server (MANDI_LLM_URL); without one it shows recorded examples.
"""
import json
import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from mandi.ai.text2sql import answer
from mandi.api import service as svc
from mandi.api.config import REPO, SAMPLE_LABEL, open_llm, open_service

REPO_URL = "https://github.com/Yaalini18/mandilens-district-prices"
STATE = "Tamil Nadu (all districts)"
ASK_PER_MINUTE = 6

st.set_page_config(page_title="MandiLens", page_icon="🌾", layout="wide")


@st.cache_resource
def get_service() -> svc.PriceService:
    return open_service()


@st.cache_resource
def get_llm():
    return open_llm()


service, llm = get_service(), get_llm()
is_sample = service.source == SAMPLE_LABEL

st.title("🌾 MandiLens: crop prices in Tamil Nadu")
(st.warning if is_sample else st.info)(service.source)


def date_range(key: str) -> tuple[str, str]:
    lo, hi = service.first_date, service.last_date
    picked = st.date_input("Dates", (lo, hi), min_value=lo, max_value=hi, key=key)
    if isinstance(picked, tuple) and len(picked) == 2:
        return picked[0].isoformat(), picked[1].isoformat()
    return lo.isoformat(), hi.isoformat()


tab_prices, tab_compare, tab_ask, tab_about = st.tabs(
    ["Prices over time", "Compare districts", "Ask a question", "About the data"])

# ------------------------------------------------------------------ prices
with tab_prices:
    c1, c2, c3 = st.columns(3)
    crop = c1.selectbox("Crop", service.crops, key="crop")
    areas = [STATE, *service.available(crop=crop)]
    area = c2.selectbox("Where", areas, key="area")
    freq = c3.selectbox("Detail", ["weekly", "monthly", "daily"], key="freq")
    start, end = date_range("dates_prices")
    district = None if area == STATE else area
    table = service.series(crop, district, start, end, freq)
    summary = svc.summarize(table)
    if summary["points"] == 0:
        st.info("No prices for this choice in these dates.")
    else:
        m = st.columns(4)
        m[0].metric("Latest", f"₹{summary['latest']:,.0f}", help=f"{summary['latest_period']}, per quintal")
        m[1].metric("Average", f"₹{summary['mean']:,.0f}")
        m[2].metric("Lowest", f"₹{summary['min']:,.0f}")
        m[3].metric("Highest", f"₹{summary['max']:,.0f}")
        df = pd.DataFrame(table.records()).dropna(subset=["price"])
        df["period"] = pd.to_datetime(df["period"])
        base = alt.Chart(df).encode(x=alt.X("period:T", title=None))
        band = base.mark_area(opacity=0.2).encode(
            y=alt.Y("price_min:Q", title="₹ per quintal", scale=alt.Scale(zero=False)),
            y2="price_max:Q")
        line = base.mark_line().encode(y="price:Q", tooltip=["period:T", "price:Q", "arrivals:Q"])
        st.altair_chart((band + line).properties(height=360), width="stretch")
        st.caption("Line = typical (modal) price. Shaded band = lowest to highest price in that "
                   "period. Prices are rupees per quintal. Gaps mean no price was reported.")
        with st.expander("Show the numbers"):
            st.dataframe(df, width="stretch", hide_index=True)
            st.download_button("Download CSV", df.to_csv(index=False), f"{crop}-{freq}.csv", "text/csv")

# ------------------------------------------------------------------ compare
with tab_compare:
    crop2 = st.selectbox("Crop", service.crops, key="crop_compare")
    start2, end2 = date_range("dates_compare")
    cmp = pd.DataFrame(service.compare(crop2, start2, end2).records())
    if cmp.empty:
        st.info("No district has prices for this crop in these dates.")
    else:
        chart = alt.Chart(cmp).mark_bar().encode(
            x=alt.X("avg_price:Q", title="Average ₹ per quintal"),
            y=alt.Y("district:N", sort="-x", title=None, axis=alt.Axis(labelLimit=200, labelOverlap=False)),
            tooltip=["district", alt.Tooltip("avg_price:Q", format=",.0f"), "price_days"])
        st.altair_chart(chart.properties(height=alt.Step(34)), width="stretch")
        st.dataframe(
            cmp, width="stretch", hide_index=True,
            column_config={
                "district": "District",
                "avg_price": st.column_config.NumberColumn("Average price (₹/quintal)", format="%.0f"),
                "price_days": st.column_config.NumberColumn("Days with a price", format="%d"),
                "total_arrivals": st.column_config.NumberColumn("Arrivals (tonnes)", format="%.0f")})

# ------------------------------------------------------------------ ask
def recorded_examples() -> list[dict]:
    """A spread of correct recorded answers: a couple easy, a few medium, a few hard."""
    path = REPO / "eval" / "results" / "qwen-7b-sample.json"
    if not (is_sample and path.exists()):
        return []
    records = json.loads(Path(path).read_text())["records"]
    wanted = {"easy": 2, "medium": 3, "hard": 3}
    picked = []
    for level, n in wanted.items():
        picked += [r for r in records if r["matched"] and r["difficulty"] == level][-n:]
    return picked


with tab_ask:
    st.write("Ask about the prices in plain English. A small open-source model running on the "
             "server writes the SQL; it only ever sees your question and the table layout, never "
             "the prices. Every query is checked to be a read-only SELECT before it runs.")
    if llm is None:
        st.info("The live model is switched off on this page (it needs a model server, see the "
                "README). Here are real answers recorded from the Qwen2.5-Coder 7B model on this "
                "sample data; the SQL is re-run live.")
        for r in recorded_examples():
            with st.expander(f"[{r['difficulty']}] {r['question']}"):
                st.code(r["sql"], language="sql", wrap_lines=True)
                res = service.engine.run(r["sql"])
                st.dataframe(pd.DataFrame(res.rows, columns=res.columns), hide_index=True)
    else:
        question = st.text_input("Your question", placeholder="Which district had the highest "
                                 "Maize price in 2025?", max_chars=300)
        recent = [t for t in st.session_state.get("asked", []) if time.time() - t < 60]
        if st.button("Ask", disabled=not question.strip()):
            if len(recent) >= ASK_PER_MINUTE:
                st.error(f"Please wait: at most {ASK_PER_MINUTE} questions per minute.")
            else:
                st.session_state["asked"] = [*recent, time.time()]
                with st.spinner("The model is writing a query (this can take 10 to 30 seconds)..."):
                    try:
                        a = answer(question, llm, service.engine, service.districts, service.crops)
                    except Exception as err:  # noqa: BLE001  any model-server failure ends here
                        st.error(f"The model server did not answer ({type(err).__name__}).")
                        a = None
                if a is not None and a.ok:
                    st.code(a.sql, language="sql", wrap_lines=True)
                    if a.attempts:
                        st.caption("The first query failed, so the model corrected it once.")
                    st.dataframe(pd.DataFrame(a.result.rows, columns=a.result.columns),
                                 hide_index=True, width="stretch")
                    st.caption("Small models make mistakes: check the SQL before relying on a number.")
                elif a is not None:
                    st.error(f"Could not answer that: {a.error}")

# ------------------------------------------------------------------ about
with tab_about:
    q = service.quality()
    st.subheader("What this is")
    st.write("A pipeline that downloads crop market prices (CEDA Agmarknet), cleans them with Spark "
             "and Delta Lake, checks them daily, and serves them here. Prices are district-level, "
             "Tamil Nadu only, rupees per quintal.")
    st.subheader("This copy of the data")
    st.write(f"{q['price_rows']:,} daily price rows, {q['districts_with_data']} districts, "
             f"{q['crops']} crops, {service.first_date} to {service.last_date}. "
             f"{q['flagged_suspect']:,} rows were flagged as suspect and are left out of averages.")
    if is_sample:
        st.write("The data here is **synthetic**: random numbers shaped like the real data, with "
                 "typos and gaps added on purpose to exercise the cleaning code. The real data is kept "
                 "private. Do not use any number on this page as a real price.")
    st.subheader("Honest limits")
    st.markdown(
        "- The real source is a snapshot that ends in October 2025, not live prices.\n"
        "- Reporting is patchy: many district and crop series have gaps.\n"
        "- A forecast model exists (4 weeks ahead) but it is trained on the private data, so it is "
        "not served here. Its evaluation is in the repository.")
    st.markdown(f"Code, tests and results: [{REPO_URL}]({REPO_URL})")
