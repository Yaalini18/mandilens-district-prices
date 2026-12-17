# "Ask your data": text-to-SQL with a free local model

You type a question in English; a local open-source model writes SQL; a guard checks it; DuckDB
runs it on the gold tables. No paid API and no data leaves the machine: the model sees only the
question and the table layout, never the prices.

## How it is built
1. **Serving layer.** `scripts/build_serving_db.py` copies the five gold Delta tables into one
   DuckDB file (read directly with `deltalake`, no Spark needed).
2. **Prompt.** Table layout, a few rules (units, the `level` column, NULL prices), all district
   names, the crop names that look relevant to the question, and 3 worked examples.
3. **Model.** Any OpenAI-compatible server. Tested with `llama-cpp-python` running
   Qwen2.5-Coder GGUF files (Apache-2.0 per their model cards), greedy decoding.
4. **Guard** (`src/mandi/ai/sqlguard.py`, parsed with sqlglot): exactly one statement, SELECT only,
   only the five approved tables, no table functions or file paths, `LIMIT 200` forced.
5. **Sandbox** (`src/mandi/ai/engine.py`): read-only connection, DuckDB file and network access
   switched off, 2 GB memory cap, 10 s timeout. Tests check that DROP, DELETE, COPY, ATTACH,
   `read_csv`, unknown tables and similar are refused, and that the engine blocks writes and file
   reads even if the guard were bypassed.
6. **One repair attempt.** If the SQL is refused or fails, the error message goes back to the
   model once.

## Run it yourself
```bash
uv sync --extra spark --extra ml --extra ai --extra llm      # compiles llama.cpp (needs gcc, cmake)
# download a model, e.g. Qwen2.5-Coder-7B-Instruct-GGUF q4_k_m (4.7 GB) from Hugging Face,
# and check its sha256 against the value shown on the model page
python -m llama_cpp.server --model model.gguf --host 127.0.0.1 --port 8080 --n_ctx 4096
uv run python scripts/build_serving_db.py --gold /path/lake/gold --out serving.duckdb
uv run python scripts/ask.py --db serving.duckdb "Which district had the highest Maize price in 2025?"
uv run python scripts/run_ai_eval.py --db serving.duckdb --label mymodel --out eval/results/mine.json
```

## The test
- 30 questions written by hand in `eval/questions.json` (9 easy, 12 medium, 9 hard), each with a
  correct SQL query. All 30 run on both the sample and the real data and return real results.
- **Execution accuracy**: a model is right if its SQL returns the same rows as the correct SQL
  (numbers to 0.1% or 0.01; row order only matters when the correct query sorts).
- **Strict** (the headline number): the same columns, nothing extra. **Lenient**: extra or
  reordered columns are allowed if all the right values are there (a model that answers "rank
  the districts" with district and average gets credit). Rows must still match exactly.
- Questions and gold SQL were written before any model ran, and the prompt was fixed before the
  first run; nothing was tuned on these 30 questions afterwards. A test checks that no question
  or gold query appears in the prompt. The 3 worked examples are the same *kind* of question
  with different crops, districts and wording.

## Results (CPU only, 4 cores, no GPU)

| model | data | strict | lenient | easy | medium | hard | ran without error | s/question |
|---|---|---|---|---|---|---|---|---|
| Qwen2.5-Coder 1.5B | synthetic sample | 21/30 (70%, 95% CI 52%-83%) | 22/30 (73%) | 8/9 | 8/12 | 5/9 | 26/30 | 7.3 |
| Qwen2.5-Coder 7B | synthetic sample | 22/30 (73%, 95% CI 56%-86%) | 25/30 (83%) | 9/9 | 9/12 | 4/9 | 29/30 | 23.7 |
| Qwen2.5-Coder 1.5B | real data (private) | 15/30 (50%, 95% CI 33%-67%) | 16/30 (53%) | 7/9 | 7/12 | 1/9 | 24/30 | 8.2 |
| **Qwen2.5-Coder 7B** | real data (private) | **21/30 (70%, 95% CI 52%-83%)** | 24/30 (80%) | 9/9 | 8/12 | 4/9 | 30/30 | 22.1 |

Per-question results for the sample runs are in `eval/results/`. Real-data results stay private;
only the numbers above are published.

## Honest reading
- **30 questions is a small test.** Each score is uncertain by roughly 15 points either way, as
  the intervals show, so one question's difference means nothing.
- On the sample, 1.5B and 7B are within noise of each other. On the real data the 7B model is
  clearly better (21 vs 15 correct, 30/30 vs 24/30 ran without error), and the real data is harder
  for the small model (many more crops and districts, messier values).
- Easy questions (a lookup, a max, a count) are solved almost every time. Hard ones (comparing two
  months, a week plus its maximum, a median) are mostly not.
- Six questions were never answered correctly under the strict rule by any model on either
  dataset: the two ranking/top-3 questions where the model adds an extra column (they pass under
  the lenient rule), the monthly-series question, the weekly-prices question, the
  month-minus-month difference, and the "highest week and which week" question. Typical errors:
  inventing a column name (`suspect_days` on a table that does not have it), using the wrong table,
  or wrong logic (a median computed with `PERCENT_RANK`).
- The synthetic sample is cleaner and smaller than the real data, so its scores are not a
  prediction for the real one. The real-data row is the one to quote.
- Speed: 7 to 8 s per question for the 1.5B model, about 22 to 24 s for the 7B model on 4 CPU
  cores. Fine for a demo, slow for anything interactive.
- Not tried: self-consistency voting, retrieving examples per question, schema-aware column
  checks, or larger models. Each is a plausible next step.
