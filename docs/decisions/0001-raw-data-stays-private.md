# 0001: Raw data stays private; code, configs, manifests and a synthetic sample are public

**Status:** accepted.

**Context.** The repository is public and the data belongs to CEDA / the Directorate of Marketing &
Inspection. The full Tamil Nadu download is slow (about 3 hours at a polite request rate), but
publishing the raw data is a separate question from reproducibility, and the terms of reuse are
the owner's to confirm.

**Decision.**
- Raw (bronze) data and anything derived from it are never committed or released. The repo's
  hygiene check (`scripts/check_repo_hygiene.py`, run in CI) fails if tracked files sit under
  `data/`, are parquet files, or exceed 2 MB.
- Raw data lives on private storage: the development machine's disk outside the repository
  (`/home/user/private-data` in the cloud session) or the GitHub Actions cache.
- Reproducibility comes from (a) a resumable downloader (`make backfill`), (b) manifests that say
  exactly what was fetched, and (c) a small **synthetic** sample in the same format
  (`sample/`, `make sample`) that lets anyone run and test the whole pipeline.
- Processed outputs are published only where redistribution is permitted. Until that is
  confirmed, only aggregate facts (row counts, date ranges, quality-check results, model scores)
  appear in documentation.

**Consequences.**
- A reader without the raw data can still run every stage on the sample; real numbers in the
  README come from the private run and are labelled as such.
- Rebuilding the real dataset costs about 3 hours, but it is resumable and automatic.
- The sample cannot reproduce real-data quirks; it contains injected defects that are assumptions.
