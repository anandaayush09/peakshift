"""One place that configures Spark."""

from pyspark.sql import SparkSession


def get_spark(app: str = "smartmeters") -> SparkSession:
    """Return a local Spark session that uses every core.

    The driver is capped at 2 GB because the Docker virtual machine has under 4 GB in total.
    Timestamps are read and written as UTC so that Spark never shifts meter readings.
    """
    return (
        SparkSession.builder.master("local[*]")
        .appName(app)
        .config("spark.driver.memory", "2g")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
