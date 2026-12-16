# Spark tuning (1.53M price rows + 1.22M arrivals rows, Tamil Nadu)

Pipeline timed: bronze JSON -> silver Delta -> gold Delta -> 13 quality checks.
Machine: 4 cores, 15 GB, Spark 3.5.3 local mode. Numbers below are medians of repeated runs, one
fresh process per run (the JVM start-up is not counted). Reproduce with
`scripts/benchmark.py` and `scripts/summarize_benchmark.py`.

## Method
- One change at a time; every run records a fingerprint of its output (row counts, flag counts,
  sums). A change only counts if the output is the same: counts and flags exactly, float sums to
  1 part in a billion (summation order differs between partitionings).
- Run-to-run noise is about +/-10%, so small differences need repeats. The final comparison
  alternates before / after / before / after so machine drift hits both equally.

## What I tried

| Change | Total (median) | Verdict |
|---|---|---|
| Baseline (8 shuffle partitions) | 70.9 s (5 runs) | |
| Driver memory 1 GB -> 6 GB | 77.4 s | No gain: memory is not the limit |
| Shuffle partitions 4 | 74.6 s (+5%) | Slightly worse |
| Shuffle partitions 16 | 92.8 s (+31%) | Worse |
| Shuffle partitions 200 (Spark default) | 90.0 s (+27%) | Worse: mostly empty tasks on 4 cores |
| **Parse the raw JSON once and share it** | **67.2 s (-5%)** | **Kept** |
| Group rows by year before writing | 67.3 s | Kept for layout: 125 files -> 25 (silver prices) |
| Lower percentile accuracy in the rolling median | within noise | Same results, no real gain; not kept |
| Dimension check by comparing id sets, not two joins | small | Kept |

Why parsing once matters: the JSON used to be parsed once per name lookup, once for the
unit-switch statistics and once for the main plan, separately for prices and again for arrivals
(about 7 parses). Now it is parsed once. Arrivals build time fell from 10.6 s to 4.5 s.

## Final before / after (4 alternating runs each)

| | silver prices | silver arrivals | gold | checks | **total** |
|---|---|---|---|---|---|
| before | 33.1 s | 10.6 s | 23.9 s | 10.1 s | **78.0 s** |
| after | 28.5 s | 4.5 s | 23.0 s | 9.6 s | **65.6 s** |

**-16% overall.** In all four alternating pairs the "after" run was faster
(75.8/67.4, 81.7/63.4, 73.7/63.9, 80.2/69.0 s).

## Honest notes
- This is a modest gain on a small dataset. The biggest costs left are the prices-by-arrivals join
  (~7 s), the rolling median (~4 s) and Delta writes (~4 s); none had a cheap fix.
- The only difference in the output between before and after is the arrivals total, which rose
  from 36.2M to 77.8M: not a tuning effect but a bug fix found on the way (state-level rows were
  not getting their arrivals because the join key was NULL there; fixed with a null-safe join and a
  test). The forecast was re-run afterwards, see `forecast.md`.
