"""One table per household for milestones 5 and 6, from the Parquet readings and milestone 3's tables.

    python -m smartmeters.home_profile

Outputs, both in the scratch volume because they hold one row per household:
- profile/: readings and kWh per household, month, weekday or weekend and half-hour of the day, for
  1 October to 31 December 2012. A day and a half-hour are London time, as in panel.py.
- contrast_by_month.csv: milestone 3's High and Low against Normal figures, one month at a time.
Only counts go to results/m5_profile_summary.json.
"""

import json
from datetime import date
from pathlib import Path

import pandas as pd
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from smartmeters.compare import clean_readings
from smartmeters.panel import KEYS, combine_contrast, local_half_hour, month_contrast, slot_of
from smartmeters.spark import get_spark

WINDOW = (date(2012, 10, 1), date(2012, 12, 31))
# Files are split by the stamp, so the first and last day of the window reach into the months beside it.
FILE_MONTHS = ((2012, 9), (2012, 10), (2012, 11), (2012, 12), (2013, 1))
CELL = [*KEYS, "month", "weekend", "slot"]


def profile_rows(readings: DataFrame) -> DataFrame:
    """One month file: readings and kWh per household, month, day kind and half-hour, window days only."""
    local = clean_readings(readings).withColumn("local", local_half_hour())
    return (
        local.where(F.to_date("local").between(*WINDOW))
        .select(
            *KEYS,
            F.month("local").alias("month"),
            F.dayofweek("local").isin(1, 7).alias("weekend"),  # 1 is Sunday, 7 is Saturday
            slot_of("local").alias("slot"),
            "kwh",
        )
        .groupBy(*CELL)
        .agg(F.count(F.lit(1)).alias("readings"), F.sum("kwh").alias("kwh"))
    )


def build_profile_table(spark: SparkSession, parquet_dir: Path, home_dir: Path) -> None:
    readings = spark.read.parquet(str(parquet_dir))
    for year, month in FILE_MONTHS:
        name = f"{year}-{month:02d}"
        part = readings.where((F.col("year") == year) & (F.col("month") == month))
        profile_rows(part).write.mode("overwrite").parquet(str(home_dir / "profile_parts" / name))
        print(f"profile {name} done", flush=True)
    parts = spark.read.option("recursiveFileLookup", "true").parquet(str(home_dir / "profile_parts"))
    # A half-hour can sit in two month files, so the parts are added up again.
    total = parts.groupBy(*CELL).agg(F.sum("readings").alias("readings"), F.sum("kwh").alias("kwh"))
    total.write.mode("overwrite").parquet(str(home_dir / "profile"))


def monthly_contrast(spark: SparkSession, panel_dir: Path) -> pd.DataFrame:
    slots = spark.read.option("recursiveFileLookup", "true").parquet(str(panel_dir / "slot_parts"))
    frames = []
    for month in range(1, 13):
        part: pd.DataFrame = month_contrast(slots.where(F.col("day_month") == month)).toPandas()
        frames.append(part.assign(month=month))
        print(f"contrast {month:02d} done", flush=True)
    return pd.concat(frames, ignore_index=True)


def reconcile(monthly: pd.DataFrame, saved: pd.DataFrame) -> float:
    """The months added up must equal milestone 3's table for every household. Returns the largest gap."""
    keys = ["version", "band", *KEYS]
    both = combine_contrast(monthly).merge(
        saved, on=keys, how="outer", suffixes=("", "_m3"), validate="one_to_one"
    )
    gap = (both["difference_kwh"] - both["difference_kwh_m3"]).abs()
    if gap.isna().any() or gap.max() > 1e-9:
        raise RuntimeError(
            f"the monthly figures do not add up to milestone 3: {int(gap.isna().sum())} rows without a "
            f"partner, largest gap {gap.max()}"
        )
    return float(gap.max())


def build(spark: SparkSession, parquet_dir: Path, panel_dir: Path, home_dir: Path) -> dict:
    build_profile_table(spark, parquet_dir, home_dir)
    monthly = monthly_contrast(spark, panel_dir)
    largest = reconcile(monthly, pd.read_csv(panel_dir / "contrast.csv"))
    monthly.to_csv(home_dir / "contrast_by_month.csv", index=False)

    profile = spark.read.parquet(str(home_dir / "profile"))
    rows = profile.groupBy("tariff_group").agg(
        F.count_distinct("household_id").alias("households"), F.sum("readings").alias("readings")
    )
    return {
        "window": [d.isoformat() for d in WINDOW],
        "window_by_group": {
            r["tariff_group"]: {"households": r["households"], "readings": r["readings"]}
            for r in sorted(rows.collect())
        },
        "households_with_a_monthly_figure": int(monthly["household_id"].nunique()),
        "largest_gap_to_milestone_3_kwh": largest,
    }


def main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    panel_dir: Path = Path("/scratch/panel"),
    home_dir: Path = Path("/scratch/home"),
    results_dir: Path = Path("/work/results"),
) -> None:
    summary = build(get_spark("home_profile"), parquet_dir, panel_dir, home_dir)
    (results_dir / "m5_profile_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
