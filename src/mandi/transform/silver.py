"""Bronze -> silver: typed, de-duplicated, consistently named, with problems flagged (not deleted).

Bronze = raw JSON lines, one line per downloaded series: {key, fetched_at, data: [rows]}.
Silver = one tidy row per (level, state, district, crop, day), as Delta tables.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

# One schema for all four response shapes; fields a shape lacks simply come back null.
ROW = T.StructType([
    T.StructField("t", T.StringType()), T.StructField("cmdty", T.StringType()),
    T.StructField("state_id", T.IntegerType()), T.StructField("state", T.StringType()),
    T.StructField("district_id", T.IntegerType()), T.StructField("district", T.StringType()),
    T.StructField("p_min", T.DoubleType()), T.StructField("p_max", T.DoubleType()),
    T.StructField("p_modal", T.DoubleType()), T.StructField("qty", T.DoubleType()),
])
BRONZE = T.StructType([
    T.StructField("key", T.StringType()), T.StructField("fetched_at", T.StringType()),
    T.StructField("data", T.ArrayType(ROW)),
])

OUTLIER_RATIO = 5.0   # price this many times above/below its own recent median is suspect
WINDOW_DAYS = 15      # rows either side of a day used for that median
PRICE_FLOOR = 1.0     # Rs/quintal; below this is a unit slip (e.g. a per-nut price in a quintal series)

# Series that first appeared in 2024 report Rs/kg up to 7 Jul 2024 and Rs/quintal from 8 Jul on.
# In the real Tamil Nadu data ~1,100 series step by ~100x on that same day (daily medians sit at
# 0.011x their later level through 7 Jul and 1.1x from 8 Jul).
UNIT_SWITCH_DATE = date(2024, 7, 8)
NEW_SERIES_FROM = date(2024, 1, 1)
SWITCH_RATIO = (30.0, 300.0)   # post/pre median must look like kg -> quintal (100x) to repair
KG_TO_QUINTAL = 100.0
SERIES_KEY = ["level", "state_id", "district_id", "commodity_id"]

NATURAL_KEY = ["level", "state_id", "district_id", "commodity_id", "date"]


def read_all(spark: SparkSession, bronze: Path) -> DataFrame:
    """Parse every downloaded series once: one row per day, for prices and quantities alike.

    Ids come from the series key: district-level price rows carry no state fields. The result is
    persisted because several steps read it (name lookups, unit-switch statistics, both
    endpoints); without that, Spark re-parses the JSON every time.
    """
    raw = spark.read.schema(BRONZE).json(str(bronze / "data"))
    parts = F.split("key", r"\|")
    df = (raw.withColumn("endpoint", parts[0])
          .withColumn("state_id", parts[1].cast("int"))
          .withColumn("district_id", parts[2].cast("int"))
          .withColumn("commodity_id", parts[3].cast("int"))
          .select("endpoint", "state_id", "district_id", "commodity_id", "fetched_at",
                  F.explode("data").alias("r")))
    flat = df.select(
        "endpoint",
        F.when(F.col("district_id") == 0, "state").otherwise("district").alias("level"),
        "state_id",
        F.when(F.col("district_id") == 0, F.lit(None)).otherwise(F.col("district_id"))
        .alias("district_id"),
        "commodity_id",
        F.col("r.cmdty").alias("commodity_raw"),
        F.col("r.district").alias("district_raw"),
        F.to_date("r.t").alias("date"),
        F.col("r.p_min").alias("p_min"), F.col("r.p_max").alias("p_max"),
        F.col("r.p_modal").alias("p_modal"), F.col("r.qty").alias("qty"),
        F.to_timestamp("fetched_at").alias("fetched_at"),
    )
    return flat.persist(StorageLevel.MEMORY_AND_DISK)


def read_bronze(spark: SparkSession, bronze: Path, endpoint: str,
                flat: DataFrame | None = None) -> DataFrame:
    """Rows of one endpoint. Pass `flat` (from read_all) to share one parse between endpoints."""
    flat = flat if flat is not None else read_all(spark, bronze)
    return flat.where(F.col("endpoint") == endpoint).drop("endpoint")


def canonical_names(df: DataFrame, id_col: str, name_col: str) -> DataFrame:
    """Most common cleaned spelling per id -> one official name per id.

    Names like 'SALEM', 'Salem ' and 'Sale' are all rows with district_id 608; the id wins.
    """
    cleaned = df.where(F.col(id_col).isNotNull() & F.col(name_col).isNotNull()).select(
        id_col, F.initcap(F.trim(F.col(name_col))).alias("name"))
    counts = cleaned.groupBy(id_col, "name").count()
    w = Window.partitionBy(id_col).orderBy(F.desc("count"), F.asc("name"))
    return (counts.withColumn("rn", F.row_number().over(w)).where("rn = 1")
            .select(id_col, F.col("name").alias(name_col.replace("_raw", ""))))


def dedupe(df: DataFrame, tie_break: str) -> DataFrame:
    """One row per natural key: keep the most recently fetched copy (ties: highest `tie_break`)."""
    w = Window.partitionBy(*NATURAL_KEY).orderBy(F.desc("fetched_at"), F.desc_nulls_last(tie_break))
    return df.withColumn("_rn", F.row_number().over(w)).where("_rn = 1").drop("_rn")


def fix_unit_switch(df: DataFrame) -> DataFrame:
    """Rescale Rs/kg values to Rs/quintal for series that switched unit on UNIT_SWITCH_DATE.

    Deliberately narrow: only series with no data before 2024, whose median price in the 12 weeks
    after the switch is 30-300x their median before it. Repaired rows are marked, never silent.
    """
    pre = F.col("date") < F.lit(UNIT_SWITCH_DATE)
    post = (~pre) & (F.col("date") < F.lit(UNIT_SWITCH_DATE + timedelta(weeks=12)))
    stats = df.groupBy(*SERIES_KEY).agg(
        F.min("date").alias("_first"),
        F.percentile_approx(F.when(pre, F.col("p_modal")), 0.5).alias("_pre"),
        F.percentile_approx(F.when(post, F.col("p_modal")), 0.5).alias("_post"))
    ratio = F.col("_post") / F.col("_pre")
    repair = stats.where((F.col("_first") >= F.lit(NEW_SERIES_FROM))
                         & ratio.between(*SWITCH_RATIO)).select(*SERIES_KEY, F.lit(True).alias("_fix"))
    d = df.join(repair, SERIES_KEY, "left")
    rescale = F.col("_fix").isNotNull() & (F.col("date") < F.lit(UNIT_SWITCH_DATE))
    out = d.withColumn("flag_unit_rescaled", rescale)
    for c in ("p_min", "p_max", "p_modal"):
        out = out.withColumn(c, F.when(rescale, F.col(c) * KG_TO_QUINTAL).otherwise(F.col(c)))
    return out.drop("_fix")


def _with_names(df: DataFrame) -> DataFrame:
    commodities = canonical_names(df, "commodity_id", "commodity_raw")
    districts = canonical_names(df, "district_id", "district_raw")
    return (df.join(commodities, "commodity_id", "left")
            .join(districts, "district_id", "left")
            .drop("commodity_raw", "district_raw"))


def build_prices(spark: SparkSession, bronze: Path, flat: DataFrame | None = None) -> DataFrame:
    df = _with_names(read_bronze(spark, bronze, "prices", flat))
    df = fix_unit_switch(dedupe(df.drop("qty"), "p_modal"))
    series = Window.partitionBy("level", "state_id", "district_id", "commodity_id").orderBy("date")
    around = series.rowsBetween(-WINDOW_DAYS, WINDOW_DAYS)
    median = F.percentile_approx("p_modal", 0.5).over(around)
    return (df.withColumn("rolling_median", median)
            .withColumn("flag_nonpositive", F.col("p_modal").isNull() | (F.col("p_modal") <= 0))
            .withColumn("flag_outlier",
                        (F.col("p_modal") >= OUTLIER_RATIO * F.col("rolling_median"))
                        | (F.col("p_modal") <= F.col("rolling_median") / OUTLIER_RATIO))
            # min/max entry problems (seen in the real data: min > max, modal outside the range).
            # They make min/max untrustworthy but say nothing about the modal price itself.
            .withColumn("flag_below_floor", F.col("p_modal") < PRICE_FLOOR)
            .withColumn("flag_modal_outside_range",
                        (F.col("p_modal") < F.col("p_min")) | (F.col("p_modal") > F.col("p_max"))
                        | (F.col("p_min") > F.col("p_max")))
            # is_suspect = the modal price itself cannot be trusted
            .withColumn("is_suspect", F.col("flag_nonpositive") | F.col("flag_outlier")
                        | F.col("flag_below_floor"))
            .withColumn("year", F.year("date")))


def build_quantities(spark: SparkSession, bronze: Path,
                     flat: DataFrame | None = None) -> DataFrame:
    df = _with_names(read_bronze(spark, bronze, "quantities", flat))
    df = dedupe(df.drop("p_min", "p_max", "p_modal"), "qty")
    return (df.withColumn("flag_nonpositive", F.col("qty").isNull() | (F.col("qty") <= 0))
            .withColumn("year", F.year("date")))


def write_delta(df: DataFrame, path: Path) -> None:
    """Overwrite a Delta table, split into one folder per year.

    Rows are grouped by year first so each year folder gets one or few files, not one per Spark
    task (without it a 15 MB table was written as 125 files of about 120 KB).
    """
    (df.repartition("year").write.format("delta").mode("overwrite")
     .option("overwriteSchema", "true").partitionBy("year").save(str(path)))
