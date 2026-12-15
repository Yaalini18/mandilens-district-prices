# 0001: Where the raw (bronze) data lives

**Status:** superseded by 0002.

Initially: keep bronze data in the GitHub Actions cache, because the repository is public and the
terms of reuse were unconfirmed. Rejected after review: the cache expires after 7 days, so every
fresh run could cost about 3 hours of re-downloading, which defeats reproducibility.
