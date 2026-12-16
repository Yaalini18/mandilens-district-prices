"""Silver -> gold: tables shaped for questions, forecasts and the app.

  fact_daily    one row per (level, district, crop, day): price + arrivals, suspect prices blanked
  agg_weekly    per (level, district, crop, Monday): same measures by week (forecasting input)
  agg_monthly   per (level, district, crop, month): average/min/max price, total arrivals, coverage
  dim_district / dim_commodity   id -> official name
"""
from __future__ import annotations

from functools import reduce
from operator import and_
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from mandi.transform.silver import NATURAL_KEY, write_delta


def build_fact_daily(prices: DataFrame, quantities: DataFrame) -> DataFrame:
    """Join prices with arrivals on the natural key. Suspect prices become NULL, never 0.

    Suspect modal price (null or far from its neighbours) blanks all three prices. An inconsistent
    min/max (min > max, or modal outside) blanks only min and max; the modal price is kept.

    Keeping the row (with `price_suspect`) means 'no price today' stays visible, while averages
    and models never see a x10 typo.
    """
    # Null-safe on every key: district_id is NULL for state-level rows, and a plain equality join
    # never matches NULL with NULL (state rows silently got no arrivals before this).
    qty = quantities.select(*[F.col(k).alias(f"q_{k}") for k in NATURAL_KEY], "qty",
                            F.col("flag_nonpositive").alias("qty_suspect"))
    cond = reduce(and_, [F.col(k).eqNullSafe(F.col(f"q_{k}")) for k in NATURAL_KEY])
    df = prices.join(qty, cond, "left").drop(*[f"q_{k}" for k in NATURAL_KEY])
    return df.select(
        "level", "state_id", "district_id", "district", "commodity_id", "commodity", "date",
        "year",
        F.when(F.col("is_suspect"), None).otherwise(F.col("p_modal")).alias("p_modal"),
        F.when(F.col("is_suspect") | F.col("flag_modal_outside_range"), None)
        .otherwise(F.col("p_min")).alias("p_min"),
        F.when(F.col("is_suspect") | F.col("flag_modal_outside_range"), None)
        .otherwise(F.col("p_max")).alias("p_max"),
        F.when(F.coalesce("qty_suspect", F.lit(False)), None).otherwise(F.col("qty")).alias("qty"),
        F.col("is_suspect").alias("price_suspect"),
    )


def _aggregate(fact: DataFrame, period: str, trunc: str) -> DataFrame:
    return (fact.withColumn(period, F.trunc("date", trunc))
            .groupBy("level", "state_id", "district_id", "district", "commodity_id", "commodity",
                     period)
            .agg(F.round(F.avg("p_modal"), 2).alias("avg_modal"),
                 F.min("p_min").alias("min_price"), F.max("p_max").alias("max_price"),
                 F.round(F.sum("qty"), 2).alias("total_qty"),
                 F.count("p_modal").alias("price_days"),
                 F.sum(F.col("price_suspect").cast("int")).alias("suspect_days"))
            .withColumn("year", F.year(period)))


def build_agg_monthly(fact: DataFrame) -> DataFrame:
    return _aggregate(fact, "month", "month")


def build_agg_weekly(fact: DataFrame) -> DataFrame:
    """Weeks start on Monday (F.trunc 'week')."""
    return _aggregate(fact, "week", "week")


def build_dimensions(fact: DataFrame) -> dict[str, DataFrame]:
    return {
        "dim_district": fact.where("level = 'district'")
        .select("state_id", "district_id", "district").distinct(),
        "dim_commodity": fact.select("commodity_id", "commodity").distinct(),
    }


def build_gold(spark: SparkSession, silver_dir: Path, gold_dir: Path) -> dict[str, int]:
    """Read silver Delta tables, write every gold table, return row counts."""
    def load(name: str) -> DataFrame:
        return spark.read.format("delta").load(str(silver_dir / name))

    fact = build_fact_daily(load("prices"), load("quantities"))
    write_delta(fact, gold_dir / "fact_daily")
    fact = spark.read.format("delta").load(str(gold_dir / "fact_daily"))  # re-read: no recompute
    write_delta(build_agg_monthly(fact), gold_dir / "agg_monthly")
    write_delta(build_agg_weekly(fact), gold_dir / "agg_weekly")
    for name, df in build_dimensions(fact).items():
        df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(
            str(gold_dir / name))
    return {n: spark.read.format("delta").load(str(gold_dir / n)).count()
            for n in ("fact_daily", "agg_weekly", "agg_monthly", "dim_district", "dim_commodity")}
