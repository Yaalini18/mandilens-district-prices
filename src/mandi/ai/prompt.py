"""Prompt for text-to-SQL. Kept short and explicit: small local models need all the help they get."""
from __future__ import annotations

import difflib
import re

SYSTEM = """You translate questions about Tamil Nadu crop market prices into DuckDB SQL.
Reply with exactly one SQL query inside a ```sql block and nothing else.

Tables:
fact_daily(level, state_id, district_id, district, commodity_id, commodity, date, year, \
p_modal, p_min, p_max, qty, price_suspect)
  One row per day per crop per district. level = 'district' for district rows; level = 'state' \
for Tamil Nadu as a whole (district and district_id are NULL there).
agg_weekly(level, state_id, district_id, district, commodity_id, commodity, week, avg_modal, \
min_price, max_price, total_qty, price_days, suspect_days, year)
  One row per week (week = the Monday, a date).
agg_monthly(level, state_id, district_id, district, commodity_id, commodity, month, avg_modal, \
min_price, max_price, total_qty, price_days, suspect_days, year)
  One row per month (month = the first day of the month, a date).
dim_district(state_id, district_id, district)
dim_commodity(commodity_id, commodity)

Rules:
- Prices are Rupees per quintal. qty and total_qty are arrivals in tonnes.
- For questions about districts, add level = 'district'. For Tamil Nadu overall, add level = 'state'.
- p_modal is the typical (modal) price of the day. It is NULL when the price looked wrong; \
aggregates skip NULLs.
- Dates are written 'YYYY-MM-DD'. The data ends on 2025-10-30.
- Use only the tables above. Use exact names from the lists below."""

# Entities and wording differ from the evaluation questions; none of those appear here.
EXAMPLES = [
    ("What was the maximum Groundnut price in Coimbatore in 2025?",
     ("SELECT MAX(p_modal) FROM fact_daily WHERE level = 'district' AND district = 'Coimbatore' "
     "AND commodity = 'Groundnut' AND date >= '2025-01-01' AND date <= '2025-12-31'")),
    ("Which 2 districts had the lowest average Tomato price in 2025?",
     ("SELECT district FROM fact_daily WHERE level = 'district' AND commodity = 'Tomato' "
     "AND date >= '2025-01-01' AND date <= '2025-12-31' GROUP BY district "
     "ORDER BY AVG(p_modal) ASC LIMIT 2")),
    ("What was the average Maize price for Tamil Nadu in April 2025?",
     ("SELECT AVG(p_modal) FROM fact_daily WHERE level = 'state' AND commodity = 'Maize' "
     "AND date >= '2025-04-01' AND date < '2025-05-01'")),
]


def relevant_names(question: str, names: list[str], limit: int = 6) -> list[str]:
    """Names (crops) the question seems to mention: exact words first, then close spellings."""
    q = question.lower()
    words = set(re.findall(r"[a-z]{3,}", q))
    hits = [n for n in names if n.lower() in q]
    for n in names:
        if n in hits:
            continue
        tokens = re.findall(r"[a-z]{3,}", n.lower())
        if any(t in words for t in tokens) or any(
                difflib.get_close_matches(w, tokens, n=1, cutoff=0.85) for w in words):
            hits.append(n)
    return hits[:limit]


def build_messages(question: str, districts: list[str], crops: list[str]) -> list[dict]:
    names = relevant_names(question, crops)
    system = (SYSTEM + "\n\nDistrict names: " + ", ".join(districts)
              + "\nCrop names that may be relevant: " + (", ".join(names) or "(none matched)"))
    messages = [{"role": "system", "content": system}]
    for q, sql in EXAMPLES:
        messages += [{"role": "user", "content": q},
                     {"role": "assistant", "content": f"```sql\n{sql}\n```"}]
    messages.append({"role": "user", "content": question})
    return messages
