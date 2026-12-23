"""Does it matter how the group mean is weighted, and how many households do the exclusion rules cost?

Two questions the milestone 1 comparison left open:
1. The comparison divides total kWh by the number of readings, so a household with more readings counts
   more. The household-weighted mean (the average of each household's own mean) counts everyone equally.
2. docs/analysis_plan.md excludes households with fewer than 90 days of readings in 2012 or 2013. How many
   does that remove from each group?

One row per household and band is collected from Spark, month by month, with the same cleaning as
compare.build_profile (null kWh removed, then exact repeats). The household table stays in the scratch
volume; only group-level numbers go into results/.
"""

import json
from pathlib import Path

import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from smartmeters.compare import UNMATCHED, bands_table
from smartmeters.spark import get_spark
from smartmeters.tariffs import read_bands

# 90 days of half-hours. "Days" here means readings divided by 48, so a household with 90 full days
# and one with 180 half-empty days are treated alike.
MIN_READINGS = 90 * 48


def household_band_sums(
    spark: SparkSession, parquet_dir: Path, bands: pd.DataFrame, year: int
) -> pd.DataFrame:
    """Readings and kWh per household and band for one year, cleaned as in compare.build_profile."""
    band_table = F.broadcast(bands_table(spark, bands))
    readings = spark.read.parquet(str(parquet_dir)).where(F.col("year") == year)
    months = sorted(r["month"] for r in readings.select("month").distinct().collect())
    frames = []
    for month in months:
        frames.append(
            readings.where((F.col("month") == month) & F.col("kwh").isNotNull())
            .dropDuplicates(["household_id", "ts", "tariff_group", "kwh"])
            .join(band_table, "ts", "left")
            .groupBy("household_id", "tariff_group", F.coalesce("band", F.lit(UNMATCHED)).alias("band"))
            .agg(F.count(F.lit(1)).alias("readings"), F.sum("kwh").alias("sum_kwh"))
            .toPandas()
        )
    table = pd.concat(frames, ignore_index=True)
    return table.groupby(["household_id", "tariff_group", "band"], as_index=False)[
        ["readings", "sum_kwh"]
    ].sum()


def weighting_table(sums: pd.DataFrame) -> pd.DataFrame:
    """Mean kWh per half-hour by group and band, weighted by readings and by households.

    `households` counts households with at least one reading in the band. The ToU to Std ratio of each
    kind of mean is added on the rows of the ToU group.
    """
    sums = sums.assign(household_mean=sums["sum_kwh"] / sums["readings"])
    table = sums.groupby(["tariff_group", "band"]).agg(
        households=("household_id", "nunique"),
        readings=("readings", "sum"),
        sum_kwh=("sum_kwh", "sum"),
        household_weighted_mean=("household_mean", "mean"),
    )
    table["reading_weighted_mean"] = table["sum_kwh"] / table["readings"]
    table = table.drop(columns="sum_kwh").reset_index()
    for kind in ("reading_weighted_mean", "household_weighted_mean"):
        wide = table.pivot(index="band", columns="tariff_group", values=kind)
        table[f"tou_over_std_{kind}"] = (
            table["band"].map(wide["ToU"] / wide["Std"]).where(table["tariff_group"] == "ToU")
        )
    return table


def exclusion_counts(sums_2012: pd.DataFrame, sums_2013: pd.DataFrame, minimum: int = MIN_READINGS) -> dict:
    """Households per group with any readings, and with at least `minimum`, in 2012, 2013 and both."""
    totals = {
        year: sums.groupby(["household_id", "tariff_group"])["readings"].sum().rename(f"r{year}")
        for year, sums in ((2012, sums_2012), (2013, sums_2013))
    }
    both = pd.concat(totals.values(), axis=1).fillna(0).reset_index()
    out = {"minimum_readings": minimum}
    for group, rows in both.groupby("tariff_group"):
        out[group] = {
            "households_in_data": int(len(rows)),
            "any_reading_2012": int((rows["r2012"] > 0).sum()),
            "any_reading_2013": int((rows["r2013"] > 0).sum()),
            "enough_in_2012": int((rows["r2012"] >= minimum).sum()),
            "enough_in_2013": int((rows["r2013"] >= minimum).sum()),
            "enough_in_both": int(((rows["r2012"] >= minimum) & (rows["r2013"] >= minimum)).sum()),
            "enough_in_2012_but_not_2013": int(
                ((rows["r2012"] >= minimum) & (rows["r2013"] < minimum)).sum()
            ),
        }
    return out


def main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    tariffs_path: Path = Path("/data/raw/tariffs/Tariffs.xlsx"),
    results_dir: Path = Path("/work/results"),
    scratch_dir: Path = Path("/scratch/audit"),
) -> None:
    spark = get_spark("weighting")
    bands = read_bands(tariffs_path)
    sums_2012 = household_band_sums(spark, parquet_dir, bands, 2012)
    sums_2013 = household_band_sums(spark, parquet_dir, bands, 2013)
    table = weighting_table(sums_2013)
    counts = exclusion_counts(sums_2012, sums_2013)

    results_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(results_dir / "m2_weighting_check.csv", index=False)
    (results_dir / "m2_exclusion_counts.json").write_text(json.dumps(counts, indent=2) + "\n")
    pd.concat([sums_2012.assign(year=2012), sums_2013.assign(year=2013)]).to_csv(
        scratch_dir / "household_band_sums.csv", index=False
    )
    print(table.round(4).to_string(index=False))
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
