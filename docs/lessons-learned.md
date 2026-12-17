# Lessons learned: problems found, and what now prevents them

Every item below was a real mistake or surprise during the project. Each has a test or check.

| # | What went wrong | How it was found | Fix and guard |
|---|---|---|---|
| 1 | `.gitignore` rule `data/` also hid `sample/bronze/data/`, so the committed synthetic sample was missing its data file. Tests passed locally because the file existed on disk. | CI failed on a clean checkout. | Rules anchored to the repo root; the hygiene check now fails if anything under `sample/` is git-ignored (with a test). |
| 2 | **Source unit switch on 8 Jul 2024:** about 1,100 series that began in 2024 are in Rs/kg before that date and Rs/quintal after (a 100x step on one day). | Suspect-price share and the first forecast errors looked wrong; daily medians showed the exact day. My first guess (15 Jul) was wrong because a weekly detector reports when the shift becomes *visible*, not when it happened. | Silver rescales only series with no data before 2024 whose post/pre median ratio is 30-300x, marks every repaired row, and tests the narrow rule. 22,543 rows in 1,208 series repaired; suspect prices fell from about 13,000 to 8,457. |
| 3 | **State-level rows never got their arrivals:** the join key included `district_id`, which is NULL at state level, and NULL never equals NULL in Spark. | Found while tuning Spark, by reading the join. | Null-safe join and a test that fails without the fix. The forecast was re-run: headline moved from +3.5% to +2.7%, and the old figure is recorded as superseded. |
| 4 | A "unit break" detector flagged 1,423 series. It was catching single mistyped prices and normal vegetable swings (5-15x). | Implausible count; examples were ordinary volatility. | Compare medians of the next and previous 8 observations; threshold 20x. Tests for a one-off blip and for a sustained switch. |
| 5 | A fake June price dip appeared across three unrelated crops in the seasonality chart. | Looked at the chart. | A few weeks of per-kg values inside 2024 state series; extremes versus a 13-week rolling median are dropped first, with a test. |
| 6 | The report said "99% of weeks have a price". | Doubted a too-good number. | Short series looked complete. Now measured only on series with 2+ years of history: the median is 22%. |
| 7 | Spark benchmarks varied by about 10% between identical runs, so single timings meant nothing. | Two identical configurations disagreed. | Several runs, medians, a fingerprint of the output, and final before/after runs alternated so drift hits both. Result: 78.0 s to 65.6 s. |
| 8 | Profiling with `count()` showed a stage as nearly free. | The totals did not add up. | Spark skips columns it does not need for a count; profiling now forces all columns with the `noop` writer. |
| 9 | The text-to-SQL scorer marked "rank the districts" wrong because the model added an average column. | Read the failures instead of only the score. | Strict score stays the headline; a lenient score is reported next to it, both defined in the docs. |
| 10 | Cleanup that looks harmless: a `lambda` inside a loop captured the loop variable. | Ruff (B023). | Rewritten as a plain function. Lint runs in CI. |

## Habits that paid off
- Test the failure case, not only the happy path (several tests were first run *without* the fix to
  prove they fail).
- Distrust a result that is too good or too round; look at examples.
- Publish corrections with the old number visible.
- Keep private data out of the repo by construction (a CI check), not by promise.
