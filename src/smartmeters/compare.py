"""Naive 2013 comparison of the two price groups: mean kWh per half-hour by group and price band.

Descriptive only. Households chose their group, so a gap mixes the effect of the prices with who
chose to join (see docs/analysis_plan.md). No household is excluded here and no time-zone question
is settled: readings are joined to bands on the timestamp as written.
"""

import json
import time
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

from smartmeters.ingest import container_memory
from smartmeters.spark import get_spark
from smartmeters.tariffs import price_pence_per_kwh, read_bands

# Readings whose timestamp has no row in Tariffs.xlsx. They are kept visible, not dropped.
UNMATCHED = "Unmatched"
# The profile of one month is summed by Spark and again by pandas. The sums differ only by the
# order in which doubles are added, so a relative gap above this means the two paths disagree.
SUM_TOLERANCE = 1e-9
KEYS = ["tariff_group", "band"]


def bands_table(spark: SparkSession, bands: pd.DataFrame) -> DataFrame:
    """The band labels as a small Spark table with a real timestamp column."""
    text = bands.assign(ts=bands["ts"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    return spark.createDataFrame(text).withColumn("ts", F.to_timestamp("ts"))


def clean_readings(readings: DataFrame) -> DataFrame:
    """Remove rows with a null kWh, then rows that repeat household, timestamp, group and kWh."""
    return readings.where(F.col("kwh").isNotNull()).dropDuplicates(
        ["household_id", "ts", "tariff_group", "kwh"]
    )


def build_profile(
    spark: SparkSession, parquet_dir: Path, bands: pd.DataFrame, year: int
) -> tuple[pd.DataFrame, dict]:
    """Sum kWh and count readings per group, date, half-hour of the day and band, month by month.

    Rows with a null kWh are removed, then rows that repeat household, timestamp, group and kWh.
    Each month is done on its own because a repeated reading always lies in one month, and one
    deduplication over the whole year would not fit in the Docker memory.
    Returns the profile and the counts of what was removed.
    """
    band_table = F.broadcast(bands_table(spark, bands))
    readings = spark.read.parquet(str(parquet_dir)).where(F.col("year") == year)
    months = sorted(r["month"] for r in readings.select("month").distinct().collect())

    profiles = []
    rows_read = null_kwh = 0
    for month in months:
        part = readings.where(F.col("month") == month)
        counts = part.agg(
            F.count(F.lit(1)).alias("rows"), F.sum(F.col("kwh").isNull().cast("long")).alias("nulls")
        ).collect()[0]
        rows_read += counts["rows"]
        null_kwh += counts["nulls"] or 0
        profiles.append(
            clean_readings(part)
            .join(band_table, "ts", "left")
            .groupBy(
                "tariff_group",
                F.to_date("ts").alias("date"),
                (F.hour("ts") * 2 + F.floor(F.minute("ts") / 30)).cast("int").alias("half_hour"),
                F.coalesce("band", F.lit(UNMATCHED)).alias("band"),
            )
            .agg(F.count(F.lit(1)).alias("readings"), F.sum("kwh").alias("sum_kwh"))
            .withColumn("month", F.lit(month))
            .toPandas()
        )
    profile = pd.concat(profiles, ignore_index=True)

    households = {
        r["tariff_group"]: r["n"]
        for r in readings.where(F.col("kwh").isNotNull())
        .groupBy("tariff_group")
        .agg(F.count_distinct("household_id").alias("n"))
        .collect()
    }
    kept = int(profile["readings"].sum())
    stats = {
        "year": year,
        "rows_read": rows_read,
        "null_kwh_removed": null_kwh,
        "exact_duplicates_removed": rows_read - null_kwh - kept,
        "readings_used": kept,
        "readings_without_band": int(profile.loc[profile["band"] == UNMATCHED, "readings"].sum()),
        "households_with_readings": dict(sorted(households.items())),
    }
    return profile, stats


def naive_comparison(profile: pd.DataFrame) -> pd.DataFrame:
    """Mean kWh per half-hour for each group and band, with the price that group paid in the band.

    The mean is weighted by readings, not by households: total kWh divided by the number of readings,
    so a household with more days of data counts for more. It is not an average of household averages.
    """
    table = profile.groupby(KEYS, as_index=False).agg(
        readings=("readings", "sum"), sum_kwh=("sum_kwh", "sum")
    )
    table["mean_kwh_per_half_hour"] = table["sum_kwh"] / table["readings"]
    table["price_pence_per_kwh"] = [
        price_pence_per_kwh(g, b) for g, b in zip(table["tariff_group"], table["band"], strict=True)
    ]
    return table.drop(columns="sum_kwh")


def check_month(parquet_dir: Path, bands: pd.DataFrame, profile: pd.DataFrame, year: int, month: int) -> dict:
    """Rebuild one month's group-by-band sums with pandas and compare them with the Spark profile.

    Raises if the reading counts differ or any sum differs by more than SUM_TOLERANCE.
    """
    table = pq.read_table(
        parquet_dir / f"year={year}" / f"month={month}", columns=["household_id", "tariff_group", "ts", "kwh"]
    )
    # Categoricals keep the string columns small enough for the Docker memory.
    frame = table.to_pandas(strings_to_categorical=True).dropna(subset=["kwh"]).drop_duplicates()
    if frame["ts"].dt.tz is not None:
        frame["ts"] = frame["ts"].dt.tz_convert("UTC").dt.tz_localize(None)
    merged = frame.merge(bands, on="ts", how="left")
    merged["band"] = merged["band"].fillna(UNMATCHED)
    merged["tariff_group"] = merged["tariff_group"].astype(str)
    from_pandas = merged.groupby(KEYS, as_index=False).agg(readings=("kwh", "size"), sum_kwh=("kwh", "sum"))

    from_spark = (
        profile[profile["month"] == month]
        .groupby(KEYS, as_index=False)
        .agg(readings=("readings", "sum"), sum_kwh=("sum_kwh", "sum"))
    )
    both = from_pandas.merge(from_spark, on=KEYS, how="outer", suffixes=("_pandas", "_spark"))
    if both.isna().any().any() or (both["readings_pandas"] != both["readings_spark"]).any():
        raise RuntimeError(f"pandas and Spark disagree on reading counts for {year}-{month:02d}:\n{both}")
    gap = ((both["sum_kwh_pandas"] - both["sum_kwh_spark"]).abs() / both["sum_kwh_spark"].abs()).max()
    if gap > SUM_TOLERANCE:
        raise RuntimeError(f"pandas and Spark sums differ by {gap} for {year}-{month:02d}:\n{both}")
    return {"month": f"{year}-{month:02d}", "groups_and_bands": len(both), "max_relative_sum_gap": float(gap)}


def main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    tariffs_path: Path = Path("/data/raw/tariffs/Tariffs.xlsx"),
    profile_path: Path = Path("/scratch/profile/group_half_hour_2013.csv"),
    results_dir: Path = Path("/work/results"),
    year: int = 2013,
    check_month_number: int = 2,
) -> None:
    spark = get_spark("compare")
    bands = read_bands(tariffs_path)

    start = time.monotonic()
    profile, stats = build_profile(spark, parquet_dir, bands, year)
    profile_seconds = round(time.monotonic() - start, 1)

    start = time.monotonic()
    check = check_month(parquet_dir, bands, profile, year, check_month_number)
    check_seconds = round(time.monotonic() - start, 1)

    profile_path.parent.mkdir(parents=True, exist_ok=True)
    profile.sort_values(["tariff_group", "date", "half_hour"]).to_csv(profile_path, index=False)
    results_dir.mkdir(parents=True, exist_ok=True)
    comparison = naive_comparison(profile)
    comparison.round({"mean_kwh_per_half_hour": 6}).to_csv(
        results_dir / "m1_naive_comparison.csv", index=False
    )
    summary = {
        **stats,
        "profile_rows": len(profile),
        "independent_check": check,
        "profile_seconds": profile_seconds,
        "check_seconds": check_seconds,
        **container_memory(),
    }
    (results_dir / "m1_naive_comparison_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(comparison.to_string(index=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
