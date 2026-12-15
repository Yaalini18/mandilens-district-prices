# 0001: Where the raw (bronze) data lives

**Status:** accepted for now, to revisit.

**Context.** The downloader saves every API response untouched. The repo is public and the data
belongs to CEDA / DMI. We have not confirmed CEDA's republishing terms, so raw data must not be
published in the repo, a release or an artifact.

**Decision.** Keep bronze data in the GitHub Actions cache. Public users cannot download it.
Each run restores the previous cache, continues where it stopped, and saves a new one.

**Consequences.**
- Free and needs no account. Fits the small size (a few hundred MB).
- Caches expire after 7 days without use and the repo limit is 10 GB, so data may have to be
  re-downloaded (about 3 hours). The pipeline is reproducible, so this is acceptable.
- Later stages (Spark cleaning) must also run in Actions, or against a private store.
- If CEDA's terms allow it, or the data moves to a private bucket, only the workflow changes.
