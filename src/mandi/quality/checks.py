"""Data-quality checks on the lake. Each check returns a CheckResult; none of them raise.

Severity: 'error' = the data should not be used until looked at, 'warn' = look soon.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from mandi.transform.silver import NATURAL_KEY


@dataclass
class CheckResult:
    name: str
    severity: str  # "error" | "warn"
    passed: bool
    observed: float | str
    threshold: str
    message: str


def check_bronze_errors(manifest: Path) -> CheckResult:
    """Downloads that failed and were not retried successfully."""
    latest: dict[str, str] = {}
    for line in manifest.read_text().splitlines():
        r = json.loads(line)
        latest[r["key"]] = r["status"]
    errors = sum(1 for s in latest.values() if s == "error")
    return CheckResult("bronze_failed_series", "error", errors == 0, errors, "== 0",
                       f"{errors} of {len(latest)} series still failing" if errors
                       else f"all {len(latest)} series downloaded")


def check_unique_keys(df: DataFrame, table: str) -> CheckResult:
    dupes = df.count() - df.select(*NATURAL_KEY).distinct().count()
    return CheckResult(f"{table}_unique_keys", "error", dupes == 0, dupes, "== 0",
                       f"{dupes} duplicate (level, district, crop, day) rows")


def check_not_null(df: DataFrame, table: str, columns: list[str]) -> list[CheckResult]:
    counts = df.agg(*[F.sum(F.col(c).isNull().cast("int")).alias(c) for c in columns]).collect()[0]
    return [CheckResult(f"{table}_{c}_not_null", "error", (counts[c] or 0) == 0, counts[c] or 0,
                        "== 0", f"{counts[c] or 0} rows with null {c}") for c in columns]


def check_suspect_share(fact: DataFrame, max_share: float = 0.01) -> CheckResult:
    n, bad = fact.count(), fact.where("price_suspect").count()
    share = bad / n if n else 0.0
    return CheckResult("suspect_price_share", "warn", share <= max_share, round(share, 5),
                       f"<= {max_share}", f"{bad} of {n} price rows flagged as suspect")


def check_unstable_series(fact: DataFrame, max_share: float = 0.05, max_series: int = 100
                          ) -> CheckResult:
    """Series where many prices look wrong, usually mixed units (e.g. per nut and per quintal).

    The Tamil Nadu baseline is about 66 of ~2,800 series, so 100 is the alarm line: a sudden jump
    in their number is what we want to see.
    """
    per_series = (fact.groupBy("level", "district_id", "commodity_id")
                  .agg(F.avg(F.col("price_suspect").cast("double")).alias("share"),
                       F.count("*").alias("n"))
                  .where((F.col("share") > max_share) & (F.col("n") >= 30)))
    n = per_series.count()
    return CheckResult("unstable_series", "warn", n <= max_series, n, f"<= {max_series} series",
                       f"{n} series have more than {max_share:.0%} suspect prices")


def check_freshness(fact: DataFrame, as_of: date, max_lag_days: int = 3) -> CheckResult:
    """Latest price date vs the date we expect to have data for."""
    latest = fact.agg(F.max("date")).collect()[0][0]
    lag = (as_of - latest).days if latest else 10**6
    return CheckResult("freshness", "error", lag <= max_lag_days, lag, f"<= {max_lag_days} days",
                       f"latest price date {latest}, expected data up to {as_of}")


def check_price_range(fact: DataFrame, low: float = 1.0, high: float = 500_000.0) -> CheckResult:
    """Rs/quintal outside a sane absolute range (a coarse net; the rolling median is the fine one)."""
    bad = fact.where((F.col("p_modal") < low) | (F.col("p_modal") > high)).count()
    return CheckResult("price_in_sane_range", "error", bad == 0, bad, f"in [{low}, {high}]",
                       f"{bad} prices outside the range")


def check_dimension_coverage(fact: DataFrame, dim_district: DataFrame,
                             dim_commodity: DataFrame) -> list[CheckResult]:
    """Every id used in the fact table exists in its dimension.

    The id lists are tiny (tens to hundreds), so they are collected and compared as sets; two
    Spark anti-joins on such small inputs cost seconds for nothing.
    """
    def ids(df: DataFrame, col: str) -> set:
        return {r[0] for r in df.select(col).distinct().collect()}

    orphan_d = len(ids(fact.where("level = 'district'"), "district_id")
                   - ids(dim_district, "district_id"))
    orphan_c = len(ids(fact, "commodity_id") - ids(dim_commodity, "commodity_id"))
    return [CheckResult("fact_districts_in_dim", "error", orphan_d == 0, orphan_d, "== 0",
                        f"{orphan_d} district ids missing from dim_district"),
            CheckResult("fact_commodities_in_dim", "error", orphan_c == 0, orphan_c, "== 0",
                        f"{orphan_c} commodity ids missing from dim_commodity")]


def check_volume_vs_previous(rows_now: int, rows_before: int | None,
                             max_drop: float = 0.2) -> CheckResult:
    """A run that suddenly has far fewer rows than the last one usually means a broken download."""
    if not rows_before:
        return CheckResult("row_count_vs_previous", "warn", True, rows_now, "no previous run",
                           "no earlier run to compare with")
    change = (rows_now - rows_before) / rows_before
    return CheckResult("row_count_vs_previous", "warn", change >= -max_drop, round(change, 4),
                       f">= -{max_drop}", f"{rows_now:,} rows vs {rows_before:,} last run")


def run_all(spark: SparkSession, bronze: Path, silver: Path, gold: Path, as_of: date,
            rows_before: int | None = None, max_lag_days: int = 3) -> list[CheckResult]:
    def load(root: Path, name: str) -> DataFrame:
        return spark.read.format("delta").load(str(root / name))

    prices, qty = load(silver, "prices"), load(silver, "quantities")
    fact = load(gold, "fact_daily")
    results = [check_bronze_errors(bronze / "manifest.jsonl"),
               check_unique_keys(prices, "silver_prices"), check_unique_keys(qty, "silver_qty"),
               *check_not_null(fact, "fact_daily", ["date", "commodity_id", "level"]),
               check_suspect_share(fact), check_unstable_series(fact),
               check_freshness(fact, as_of, max_lag_days),
               check_price_range(fact),
               *check_dimension_coverage(fact, load(gold, "dim_district"),
                                         load(gold, "dim_commodity")),
               check_volume_vs_previous(fact.count(), rows_before)]
    return results


def to_json(results: list[CheckResult]) -> str:
    return json.dumps([asdict(r) for r in results], indent=2, default=str)
