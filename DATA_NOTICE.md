# Data notice

The project works with agricultural price and arrival data from **CEDA Agri-Market Data**
(Centre for Economic Data & Analysis, Ashoka University, https://agmarknet.ceda.ashoka.edu.in),
which is built on data from the **Directorate of Marketing & Inspection (DMI), Ministry of
Agriculture and Farmers Welfare, Government of India**.

**This repository does not contain that data.** The raw download is kept private. What is public:
the pipeline code, configuration, manifests and documentation, and a small **synthetic** sample
in `sample/` (`sample/bronze` and `sample/gold`: random numbers, not real prices; see
`sample/README.md`).

Processed outputs derived from the real data are published only where redistribution is
permitted. Reported figures (row counts, date ranges, shares of weeks reported, model scores) and
the charts in `docs/results/img` (counts, ratios and scores only, no price axis) are facts about
the private run and are labelled as such. Price-level statistics such as seasonality, volatility
and growth rates are **not** published; they are computed into a private report.

This is an independent learning project. It is not affiliated with or endorsed by CEDA, Ashoka
University or the Government of India.

**Models.** The "ask your data" feature uses open-source Qwen2.5-Coder models (Apache-2.0 per their
model cards), downloaded separately from Hugging Face and not stored in this repository.
Evaluation results on the real data are published as scores only; per-question results are
committed for the synthetic sample only.
