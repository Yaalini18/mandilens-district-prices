"""One place that builds the local Spark session (with Delta Lake switched on)."""
from __future__ import annotations

from pyspark.sql import SparkSession


def get_spark(app: str = "mandilens", shuffle_partitions: int = 8,
              conf: dict[str, str] | None = None) -> SparkSession:
    """Local Spark. Small data, so few shuffle partitions (the default 200 would be mostly empty)."""
    from delta import configure_spark_with_delta_pip

    builder = (
        SparkSession.builder.appName(app)
        .master("local[*]")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog",
                "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.sql.session.timeZone", "UTC")
    )
    for key, value in (conf or {}).items():  # tuning experiments override anything above
        builder = builder.config(key, value)
    spark = configure_spark_with_delta_pip(builder).getOrCreate()
    spark.sparkContext.setLogLevel("ERROR")
    return spark
