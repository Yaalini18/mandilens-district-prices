# Deploying the dashboard

Only the **synthetic sample** is ever deployed. The real data is private (see
`docs/decisions/0001-raw-data-stays-private.md`), so never set `MANDI_DB` on a public copy.

## Free hosting: Streamlit Community Cloud
This needs your own Streamlit account (free); it cannot be done from the development session.

1. Go to share.streamlit.io and sign in with GitHub.
2. New app, repository `Yaalini18/mandilens-district-prices`, branch `main`, main file
   `app/streamlit_app.py`. In advanced settings pick Python 3.12.
3. Deploy. It installs `requirements.txt` (which installs this package with the `app` extra) and
   loads the committed sample from `sample/gold`.
4. Leave the environment variables empty: with no `MANDI_LLM_URL` the Ask tab shows recorded
   model answers instead of calling a model.

What was verified without deploying: the app and its dependencies install and run from a clean
virtualenv that has no Spark, Delta, LightGBM or llama.cpp, and the browser rendering was checked
with a headless browser. What was not verified: the Streamlit Cloud build itself.

## Container
```bash
docker build -t mandilens .
docker run -p 8501:8501 mandilens
```
The `Dockerfile` was written but not built (the development session has no Docker daemon).

## Why the Ask tab is not live in a public copy
A live model needs a server with several GB of memory and about 20 s per answer on CPU, and an open
text box that runs model-written SQL invites abuse. The API has a per-client rate limit and the
SQL guard, which are enough for a private demo, but a public copy should keep it off.
