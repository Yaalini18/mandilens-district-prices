# 0002: Publish bronze snapshots as GitHub Release assets

**Status:** accepted.

**Context.** The full Tamil Nadu download takes about 3 hours because we must be gentle with
CEDA's server. A project that needs 3 hours before anything runs is not reproducible in practice.
CEDA publishes terms for reuse (owner's reading; exact wording recorded in `DATA_NOTICE.md`).

**Decision.** After each backfill run, the workflow publishes `bronze-state<ID>.tar.gz` and a
`.sha256` file to the release tagged `data-bronze-state<ID>`. The next run restores from that
release and continues. Anyone can run `make data` to get the same snapshot in seconds, checksum
verified. Release notes record source, download window and the commit that produced it.

**Consequences.**
- One asset must stay under 2 GiB (expected: well under 200 MB compressed).
- Raw data is public, so attribution in `DATA_NOTICE.md` must be accurate and complete.
- If terms change, delete the release; `make backfill` still rebuilds from the source.
