"""Build the household by day table that milestone 3 models, from the Parquet readings.

The rules are the ones in docs/analysis_plan.md (2026-12-24). A day is the London date of a reading's
time minus 30 minutes, reading the stamps as UTC. Each reading is labelled High, Low or Normal four ways
(see VERSIONS). 2012 half-hours take the label of the same clock time 364 days later.

Outputs, all in the scratch volume because they hold one row per household:
- days/: one row per household and day.
- contrast.csv: per household, High and Low minus Normal at the same clock time and month in 2013.
Only counts go to results/m3_panel_summary.json.
"""

import json
from pathlib import Path

import pandas as pd
from pyspark import StorageLevel
from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F

from smartmeters.compare import bands_table, clean_readings
from smartmeters.spark import get_spark
from smartmeters.tariffs import read_bands

# How the label half-hour is found. "aligned" is London time minus 30 minutes (the rule used).
# "written" joins the stamp as it is. "later" and "earlier" move the aligned label one half-hour.
VERSIONS = ("aligned", "written", "later", "earlier")
YEARS = (2012, 2013)
BANDS = ("High", "Low", "Normal")
KEYS = ["household_id", "tariff_group"]


def label_lookup(bands: pd.DataFrame) -> pd.DataFrame:
    """The 2013 labels plus a copy 364 days earlier for 2012, which keeps the weekday.

    1 and 2 January 2012 have no label: 364 days later is still 2012.
    """
    copy = bands.assign(ts=bands["ts"] - pd.Timedelta(364, unit="D"))
    return pd.concat([copy[copy["ts"].dt.year == 2012], bands], ignore_index=True)


def local_half_hour() -> Column:
    """London time at the start of a reading's half-hour: stamps are read as UTC and mark the end."""
    return F.from_utc_timestamp("ts", "Europe/London") - F.expr("INTERVAL 30 MINUTES")


def slot_of(column: str) -> Column:
    """Half-hour of the day, 0 to 47."""
    return (F.hour(column) * 2 + F.floor(F.minute(column) / 30)).cast("int")


def prepared(readings: DataFrame, lookup: DataFrame) -> DataFrame:
    """Clean one month of readings and attach the day and the four labels."""
    half = F.expr("INTERVAL 30 MINUTES")
    out = (
        clean_readings(readings)
        .withColumn("aligned_ts", local_half_hour())
        .withColumn("day", F.to_date("aligned_ts"))
        .where(F.year("day").isin(*YEARS))
    )
    stamps = {
        "aligned": F.col("aligned_ts"),
        "written": F.col("ts"),
        "later": F.col("aligned_ts") + half,
        "earlier": F.col("aligned_ts") - half,
    }
    for version, stamp in stamps.items():
        table = F.broadcast(lookup.select(F.col("ts").alias("key"), F.col("band").alias(f"band_{version}")))
        out = out.withColumn("key", stamp).join(table, "key", "left").drop("key")
    return out


def day_rows(clean: DataFrame) -> DataFrame:
    """One row per household and day: readings, kWh, and readings and kWh in High and Low per version."""
    aggregates = [
        F.count(F.lit(1)).alias("readings"),
        F.sum("kwh").alias("kwh"),
        F.count("band_aligned").alias("labelled"),
    ]
    for version in VERSIONS:
        for band in ("High", "Low"):
            hit = F.col(f"band_{version}") == band
            name = band.lower()
            aggregates.append(F.sum(F.when(hit, 1).otherwise(0)).alias(f"{name}_n_{version}"))
            aggregates.append(F.sum(F.when(hit, F.col("kwh")).otherwise(0.0)).alias(f"{name}_kwh_{version}"))
    return clean.groupBy(*KEYS, "day").agg(*aggregates)


def slot_rows(clean: DataFrame) -> DataFrame:
    """2013 sums per household, month, half-hour of the day, label version and band."""
    slot = slot_of("aligned_ts")
    versions = F.array(
        *[F.struct(F.lit(v).alias("version"), F.col(f"band_{v}").alias("band")) for v in VERSIONS]
    )
    return (
        clean.where(F.year("day") == 2013)
        .select(
            *KEYS,
            F.month("day").alias("day_month"),
            slot.alias("slot"),
            "kwh",
            F.explode(versions).alias("x"),
        )
        .where(F.col("x.band").isNotNull())
        .groupBy(*KEYS, "day_month", "slot", "x.version", "x.band")
        .agg(F.count(F.lit(1)).alias("n"), F.sum("kwh").alias("kwh"))
    )


def month_contrast(slots: DataFrame) -> DataFrame:
    """For one month: per household, version and band, the sum of (band mean - Normal mean) x band readings
    over half-hours of the day that have both, the same sum of the Normal mean alone (usual use), and
    the sum of those readings."""
    cells = slots.groupBy("version", *KEYS, "slot").agg(
        *[
            F.sum(F.when(F.col("band") == band, F.col(value)).otherwise(0)).alias(f"{band}_{value}")
            for band in BANDS
            for value in ("n", "kwh")
        ]
    )
    parts = []
    for band in ("High", "Low"):
        usual = F.col("Normal_kwh") / F.col("Normal_n")
        difference = F.col(f"{band}_kwh") / F.col(f"{band}_n") - usual
        parts.append(
            cells.where((F.col(f"{band}_n") > 0) & (F.col("Normal_n") > 0))
            .groupBy("version", *KEYS)
            .agg(
                F.sum(difference * F.col(f"{band}_n")).alias("weighted"),
                F.sum(usual * F.col(f"{band}_n")).alias("usual_weighted"),
                F.sum(f"{band}_n").alias("weight"),
            )
            .withColumn("band", F.lit(band))
        )
    return parts[0].unionByName(parts[1])


def combine_contrast(monthly: pd.DataFrame) -> pd.DataFrame:
    """Add the months up and divide: one difference and usual use per household, version and band."""
    sums = ["weighted", "usual_weighted", "weight"]
    total = monthly.groupby(["version", "band", *KEYS], as_index=False)[sums].sum()
    total["difference_kwh"] = total["weighted"] / total["weight"]
    total["usual_kwh"] = total["usual_weighted"] / total["weight"]
    return total.drop(columns=["weighted", "usual_weighted"])


def boundary_counts(readings: DataFrame) -> tuple[int, int]:
    """Cleaned readings stamped 00:00 on 1 January 2013 and on 1 January 2014."""
    counts = []
    for year in (2013, 2014):
        stamp = F.to_timestamp(F.lit(f"{year}-01-01 00:00:00"))
        counts.append(
            clean_readings(
                readings.where((F.col("year") == year) & (F.col("month") == 1) & (F.col("ts") == stamp))
            ).count()
        )
    return counts[0], counts[1]


def build_panel(
    spark: SparkSession, parquet_dir: Path, bands: pd.DataFrame, scratch_dir: Path
) -> pd.DataFrame:
    """Write days/ and contrast.csv under scratch_dir and return the contrast table."""
    lookup = bands_table(spark, label_lookup(bands))
    readings = spark.read.parquet(str(parquet_dir))
    months = sorted(
        (r["year"], r["month"])
        for r in readings.select("year", "month").distinct().collect()
        if r["year"] in YEARS or (r["year"], r["month"]) == (2014, 1)
    )
    for year, month in months:
        part = readings.where((F.col("year") == year) & (F.col("month") == month))
        name = f"{year}-{month:02d}"
        # Kept on disk so that a month is cleaned once, not once per output.
        clean = prepared(part, lookup).persist(StorageLevel.DISK_ONLY)
        day_rows(clean).write.mode("overwrite").parquet(str(scratch_dir / "day_parts" / name))
        if year != 2012:  # a 2012 file cannot hold a 2013 day
            slot_rows(clean).write.mode("overwrite").parquet(str(scratch_dir / "slot_parts" / name))
        clean.unpersist()
        print(f"panel {name} done", flush=True)

    # Reading the folder, not a "*" path, keeps Spark from logging a missing-file trace on a good run.
    folder = spark.read.option("recursiveFileLookup", "true")
    parts = folder.parquet(str(scratch_dir / "day_parts"))
    # A day can sit in two month files, so the parts are added up again.
    values = [c for c in parts.columns if c not in (*KEYS, "day")]
    parts.groupBy(*KEYS, "day").agg(*[F.sum(c).alias(c) for c in values]).write.mode("overwrite").parquet(
        str(scratch_dir / "days")
    )

    slots = folder.parquet(str(scratch_dir / "slot_parts"))
    monthly = pd.concat(
        [month_contrast(slots.where(F.col("day_month") == m)).toPandas() for m in range(1, 13)],
        ignore_index=True,
    )
    contrast = combine_contrast(monthly)
    contrast.to_csv(scratch_dir / "contrast.csv", index=False)
    return contrast


def summarize(spark: SparkSession, parquet_dir: Path, scratch_dir: Path, m1_readings_2013: int) -> dict:
    """Counts of the day table, and the check that its 2013 readings match milestone 1.

    Milestone 1 counted stamps in 2013. The day table counts 2013 days, so it loses the 00:00 stamp of
    1 January 2013 and gains the 00:00 stamp of 1 January 2014. Raises if the two do not reconcile.
    """
    days = spark.read.parquet(str(scratch_dir / "days"))
    by_year = {
        r["y"]: r
        for r in days.groupBy(F.year("day").alias("y"))
        .agg(
            F.sum("readings").alias("readings"),
            F.count(F.lit(1)).alias("household_days"),
            F.sum((F.col("readings") == 48).cast("int")).alias("complete_days"),
            F.count_distinct("household_id").alias("households"),
        )
        .collect()
    }
    first, last = boundary_counts(spark.read.parquet(str(parquet_dir)))
    expected = m1_readings_2013 - first + last
    if by_year[2013]["readings"] != expected:
        raise RuntimeError(f"2013 readings {by_year[2013]['readings']} do not match milestone 1 ({expected})")
    return {
        "by_year": {
            str(y): {
                k: int(by_year[y][k]) for k in ("readings", "household_days", "complete_days", "households")
            }
            for y in YEARS
        },
        "stamped_midnight_1_jan_2013": first,
        "stamped_midnight_1_jan_2014": last,
        "matches_milestone_1": True,
    }


def main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    tariffs_path: Path = Path("/data/raw/tariffs/Tariffs.xlsx"),
    results_dir: Path = Path("/work/results"),
    scratch_dir: Path = Path("/scratch/panel"),
) -> None:
    spark = get_spark("panel")
    build_panel(spark, parquet_dir, read_bands(tariffs_path), scratch_dir)
    m1 = json.loads((results_dir / "m1_naive_comparison_summary.json").read_text())
    summary = summarize(spark, parquet_dir, scratch_dir, m1["readings_used"])
    (results_dir / "m3_panel_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
