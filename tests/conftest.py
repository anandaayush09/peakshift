"""Spark settings for tests. The defaults are meant for large data: 200 pieces after every shuffle."""

import os

from smartmeters.spark import SMALL_DATA_ARGS

# Read when the first test starts Spark, so tests that do not use it start no Spark.
os.environ.setdefault("PYSPARK_SUBMIT_ARGS", SMALL_DATA_ARGS)
