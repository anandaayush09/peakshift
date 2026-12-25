"""Audit the readings: coverage, the half-hour grid, value ranges, gaps, repeats and changing groups.

Everything is computed one (year, month) at a time, so no single group-by has to hold all 168 million
rows. Spark returns small tables (one row per household and month, one per group and month, one per
half-hour slot). The rest is pandas. The household table has one row per household and stays outside
the repository, in the scratch volume. Only counts and distributions go into results/.
"""

import calendar
import json
from pathlib import Path

import pandas as pd
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from smartmeters.spark import get_spark

# A UK home has a supply of up to 100 A at 230 V, which is 23 kW, or 11.5 kWh in a half-hour. The other
# values are round steps below and above it. They only count readings; nothing is removed here.
THRESHOLDS = (5.0, 10.0, 11.5, 20.0)
# p99_99 comes back equal to the largest reading in every month: percentile_approx's default accuracy
# (rank error 0.01 percent) is as wide as that tail, so the column says nothing. Use p99_9 and kwh_max.
QUANTILES = {"p50": 0.5, "p99": 0.99, "p99_9": 0.999, "p99_99": 0.9999}
COVERAGE_LEVELS = (0.99, 0.95, 0.90)
GAP_LIMITS_MINUTES = {"over_1_hour": 60, "over_1_day": 24 * 60, "over_7_days": 7 * 24 * 60}
ODD_ROWS_LIMIT = 20000


def on_grid() -> F.Column:
    """True when the timestamp falls on a whole or half hour exactly."""
    return (F.minute("ts") % 30 == 0) & (F.second("ts") == 0)


def household_month(part: DataFrame) -> pd.DataFrame:
    """One row per household for one month: counts, first and last reading and the longest gap."""
    window = Window.partitionBy("household_id").orderBy("ts")
    step = F.unix_timestamp("ts") - F.unix_timestamp(F.lag("ts").over(window))
    gaps = (
        part.select("household_id", "ts")
        .distinct()
        .withColumn("gap_minutes", step / 60)
        .groupBy("household_id")
        .agg(F.max("gap_minutes").alias("max_gap_minutes"))
    )
    per_household = part.groupBy("household_id").agg(
        F.count(F.lit(1)).alias("rows"),
        F.count_distinct("ts").alias("distinct_ts"),
        F.sum(F.col("kwh").isNull().cast("long")).alias("null_kwh"),
        F.sum((~on_grid()).cast("long")).alias("off_grid"),
        F.sum((F.col("kwh") < 0).cast("long")).alias("negative"),
        F.sum((F.col("kwh") == 0).cast("long")).alias("zero"),
        F.min("ts").alias("first_ts"),
        F.max("ts").alias("last_ts"),
        F.count_distinct(F.when(on_grid(), F.col("ts"))).alias("grid_ts"),
        F.min(F.when(on_grid(), F.col("ts"))).alias("first_grid_ts"),
        F.max(F.when(on_grid(), F.col("ts"))).alias("last_grid_ts"),
        F.min("tariff_group").alias("group_min"),
        F.max("tariff_group").alias("group_max"),
    )
    return per_household.join(gaps, "household_id").toPandas()


def group_month(part: DataFrame) -> pd.DataFrame:
    """One row per tariff group for one month: counts, the largest reading and approximate quantiles."""
    quantiles = F.expr(f"percentile_approx(kwh, array({', '.join(str(q) for q in QUANTILES.values())}))")
    aggregates = [
        F.count(F.lit(1)).alias("rows"),
        F.count_distinct("household_id").alias("households"),
        F.sum(F.col("kwh").isNull().cast("long")).alias("null_kwh"),
        F.sum((~on_grid()).cast("long")).alias("off_grid"),
        F.sum((F.col("kwh") < 0).cast("long")).alias("negative"),
        F.sum((F.col("kwh") == 0).cast("long")).alias("zero"),
        F.max("kwh").alias("kwh_max"),
        F.mean("kwh").alias("kwh_mean"),
        quantiles.alias("q"),
        *(F.sum((F.col("kwh") > t).cast("long")).alias(f"over_{t:g}".replace(".", "_")) for t in THRESHOLDS),
    ]
    table: pd.DataFrame = part.groupBy("tariff_group").agg(*aggregates).toPandas()
    for position, name in enumerate(QUANTILES):
        table[name] = table["q"].map(lambda values, i=position: values[i])
    return table.drop(columns="q")


def slot_month(part: DataFrame) -> pd.DataFrame:
    """Readings in each half-hour of the day, 0 for 00:00 up to 47 for 23:30."""
    slot = (F.hour("ts") * 2 + F.floor(F.minute("ts") / 30)).alias("slot")
    return part.groupBy(slot).count().withColumnRenamed("count", "rows").toPandas()


def audit_months(spark: SparkSession, parquet_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run the three month tables over every (year, month) of the Parquet folder."""
    readings = spark.read.parquet(str(parquet_dir))
    months = sorted((r["year"], r["month"]) for r in readings.select("year", "month").distinct().collect())
    households: list[pd.DataFrame] = []
    groups: list[pd.DataFrame] = []
    slots: list[pd.DataFrame] = []
    for year, month in months:
        part = readings.where((F.col("year") == year) & (F.col("month") == month))
        for tables, build in ((households, household_month), (groups, group_month), (slots, slot_month)):
            tables.append(build(part).assign(year=year, month=month))
    return pd.concat(households, ignore_index=True), pd.concat(groups, ignore_index=True), pd.concat(slots)


def daily_coverage(spark: SparkSession, parquet_dir: Path) -> pd.DataFrame:
    """Readings and households per calendar date and group, one month at a time.

    A date on which many households have no readings shows up here as a dip in `households`.
    """
    readings = spark.read.parquet(str(parquet_dir))
    months = sorted((r["year"], r["month"]) for r in readings.select("year", "month").distinct().collect())
    frames = []
    for year, month in months:
        part = readings.where((F.col("year") == year) & (F.col("month") == month))
        frames.append(
            part.groupBy(F.to_date("ts").alias("date"), "tariff_group")
            .agg(F.count(F.lit(1)).alias("rows"), F.count_distinct("household_id").alias("households"))
            .toPandas()
        )
    return pd.concat(frames, ignore_index=True).sort_values(["date", "tariff_group"])


def long_gaps(spark: SparkSession, parquet_dir: Path, minutes: int = 24 * 60) -> pd.DataFrame:
    """Gaps of a day or more between two readings of a household, month by month.

    `starts_at_midnight` counts gaps whose last reading before the hole was stamped 00:00. `whole_days` counts
    gaps of exactly n days plus one half-hour step (1,470 minutes for one day), which is what a missing block
    of 48 readings stamped 00:30 to 00:00 leaves. Gaps across a month boundary are not seen.
    """
    readings = spark.read.parquet(str(parquet_dir))
    months = sorted((r["year"], r["month"]) for r in readings.select("year", "month").distinct().collect())
    window = Window.partitionBy("household_id").orderBy("ts")
    frames = []
    for year, month in months:
        part = readings.where((F.col("year") == year) & (F.col("month") == month))
        gaps = (
            part.select("household_id", "ts")
            .distinct()
            .withColumn("previous", F.lag("ts").over(window))
            .withColumn("gap_minutes", (F.unix_timestamp("ts") - F.unix_timestamp("previous")) / 60)
            .where(F.col("gap_minutes") >= minutes)
        )
        row = gaps.agg(
            F.count(F.lit(1)).alias("long_gaps"),
            F.count_distinct("household_id").alias("households"),
            F.sum((F.date_format("previous", "HH:mm") == "00:00").cast("long")).alias("starts_at_midnight"),
            F.sum((F.col("gap_minutes") % 1440 == 30).cast("long")).alias("whole_days"),
            F.max("gap_minutes").alias("longest_minutes"),
        ).collect()[0]
        frames.append({"year": year, "month": month, **{k: row[k] or 0 for k in row.asDict()}})
    return pd.DataFrame(frames)


def daily_main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    results_dir: Path = Path("/work/results"),
) -> None:
    """Write the daily, long-gap and high-reading results: `python -m smartmeters.audit daily`."""
    results_dir.mkdir(parents=True, exist_ok=True)
    spark = get_spark("audit_daily")
    daily = daily_coverage(spark, parquet_dir)
    daily.to_csv(results_dir / "m2_audit_daily.csv", index=False)
    gaps = long_gaps(spark, parquet_dir)
    gaps.to_csv(results_dir / "m2_audit_long_gaps.csv", index=False)
    high = high_readings(spark, parquet_dir)
    (results_dir / "m2_audit_high_readings.json").write_text(json.dumps(high, indent=2) + "\n")
    print(daily.groupby("tariff_group")["households"].describe().to_string())
    print(json.dumps(high, indent=2))


def high_readings(spark: SparkSession, parquet_dir: Path, limit: float = 10.0) -> dict:
    """Readings above `limit` kWh in a half-hour: how many, how many households, and which dates.

    Households and dates are counted, not listed, so the file can go in results/.
    """
    readings = spark.read.parquet(str(parquet_dir))
    high = readings.where(F.col("kwh") > limit)
    per_group = {
        r["tariff_group"]: {"readings": r["n"], "households": r["h"], "dates": r["d"]}
        for r in high.groupBy("tariff_group")
        .agg(
            F.count(F.lit(1)).alias("n"),
            F.count_distinct("household_id").alias("h"),
            F.count_distinct(F.to_date("ts")).alias("d"),
        )
        .collect()
    }
    top_household = high.groupBy("household_id").count().orderBy(F.desc("count")).limit(1).collect()
    return {
        "limit_kwh": limit,
        "by_group": per_group,
        "most_readings_from_one_household": int(top_household[0]["count"]) if top_household else 0,
    }


def odd_rows(spark: SparkSession, parquet_dir: Path) -> tuple[pd.DataFrame, int]:
    """Readings that are off the half-hour grid or have no kWh, without the household. Also their count."""
    readings = spark.read.parquet(str(parquet_dir))
    reason = (
        F.when(~on_grid() & F.col("kwh").isNull(), "off grid and no kwh")
        .when(~on_grid(), "off grid")
        .otherwise("no kwh")
    )
    odd = readings.where(~on_grid() | F.col("kwh").isNull()).select(
        "tariff_group", "ts", "kwh", reason.alias("reason")
    )
    total = odd.count()
    return odd.orderBy("ts").limit(ODD_ROWS_LIMIT).toPandas(), total


def household_table(households: pd.DataFrame) -> pd.DataFrame:
    """One row per household over all months: span, missing half-hours, longest gap, groups seen."""
    by_household = households.groupby("household_id").agg(
        first_ts=("first_ts", "min"),
        last_ts=("last_ts", "max"),
        grid_ts=("grid_ts", "sum"),
        first_grid_ts=("first_grid_ts", "min"),
        last_grid_ts=("last_grid_ts", "max"),
        rows=("rows", "sum"),
        distinct_ts=("distinct_ts", "sum"),
        null_kwh=("null_kwh", "sum"),
        off_grid=("off_grid", "sum"),
        negative=("negative", "sum"),
        zero=("zero", "sum"),
        max_gap_minutes_in_month=("max_gap_minutes", "max"),
    )
    seen = pd.concat(
        [
            households[["household_id", "group_min"]].rename(columns={"group_min": "group"}),
            households[["household_id", "group_max"]].rename(columns={"group_max": "group"}),
        ]
    )
    by_household["groups_seen"] = seen.groupby("household_id")["group"].nunique()
    by_household["group"] = households.groupby("household_id")["group_min"].first()
    # Months are separate, so distinct timestamps add up. A gap that spans two months is not seen here.
    # Missing is counted between the first and last reading on the half-hour grid. A stamp off the grid is
    # not a reading (in this data it is a row that says Null), and counting it stretched some spans by months.
    span = (by_household["last_grid_ts"] - by_household["first_grid_ts"]).dt.total_seconds() / 1800 + 1
    by_household["expected_ts"] = span.round().astype("Int64")  # empty when nothing is on the grid
    by_household["missing_ts"] = by_household["expected_ts"] - by_household["grid_ts"]
    by_household["missing_share"] = by_household["missing_ts"] / by_household["expected_ts"]
    return by_household.reset_index()


def year_coverage(households: pd.DataFrame, by_household: pd.DataFrame, year: int) -> dict:
    """For one calendar year: households with a reading, and how many have 99, 95 and 90 percent of it."""
    per_year = households[households["year"] == year].groupby("household_id")["distinct_ts"].sum()
    share = per_year / ((366 if calendar.isleap(year) else 365) * 48)
    groups = by_household.set_index("household_id")["group"].reindex(share.index)
    out = {}
    for group in sorted(groups.dropna().unique()):
        s = share[groups == group]
        out[group] = {"households_with_a_reading": int(len(s))} | {
            f"at_least_{round(level * 100)}_percent_of_half_hours": int((s >= level).sum())
            for level in COVERAGE_LEVELS
        }
    return out


def summarize(households: pd.DataFrame, groups: pd.DataFrame, slots: pd.DataFrame, odd_total: int) -> dict:
    by_household = household_table(households)
    slot_rows = slots.groupby("slot")["rows"].sum()
    over = [c for c in groups.columns if c.startswith("over_")]
    by_group = groups.groupby("tariff_group")
    return {
        "rows": int(households["rows"].sum()),
        "households": int(len(by_household)),
        "first_reading": str(by_household["first_ts"].min()),
        "last_reading": str(by_household["last_ts"].max()),
        "months": int(households[["year", "month"]].drop_duplicates().shape[0]),
        "null_kwh_rows": int(households["null_kwh"].sum()),
        "repeated_key_rows": int((households["rows"] - households["distinct_ts"]).sum()),
        "off_grid_rows": int(households["off_grid"].sum()),
        "off_grid_or_null_rows": odd_total,
        "negative_rows": int(households["negative"].sum()),
        "zero_rows": int(households["zero"].sum()),
        "kwh_max_by_group": {g: float(v) for g, v in by_group["kwh_max"].max().items()},
        "rows_over_threshold_by_group": {
            g: {c.removeprefix("over_").replace("_", "."): int(v) for c, v in row.items()}
            for g, row in by_group[over].sum().iterrows()
        },
        "households_by_group": {
            g: int(n) for g, n in by_household["group"].value_counts().sort_index().items()
        },
        "households_whose_group_changes": int((by_household["groups_seen"] > 1).sum()),
        "slots_found": int(len(slot_rows)),
        "rows_per_slot_min": int(slot_rows.min()),
        "rows_per_slot_max": int(slot_rows.max()),
        "missing_share_quantiles": {
            f"p{round(q * 100)}": float(by_household["missing_share"].quantile(q))
            for q in (0.5, 0.9, 0.99, 1.0)
        },
        "households_with_missing_share_over": {
            f"{level}": int((by_household["missing_share"] > level).sum()) for level in (0.01, 0.05, 0.10)
        },
        "households_with_a_gap_within_a_month": {
            name: int((by_household["max_gap_minutes_in_month"] > minutes).sum())
            for name, minutes in GAP_LIMITS_MINUTES.items()
        },
        "coverage_by_year": {str(y): year_coverage(households, by_household, y) for y in (2012, 2013)},
    }


def check_against_ingest(summary: dict, ingest_summary: dict) -> None:
    """The audit reads the same Parquet as the ingest check, so the shared counts must agree."""
    pairs = {
        "rows": (summary["rows"], ingest_summary["csv_rows"]),
        "null_kwh_rows": (summary["null_kwh_rows"], ingest_summary["kwh_null_literal"]),
        "repeated_key_rows": (summary["repeated_key_rows"], ingest_summary["key_duplicates"]),
    }
    wrong = {name: pair for name, pair in pairs.items() if pair[0] != pair[1]}
    if wrong:
        raise RuntimeError(f"the audit disagrees with the ingest summary: {wrong}")


def main(
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    ingest_summary_path: Path = Path("/work/results/m1_ingest_summary.json"),
    results_dir: Path = Path("/work/results"),
    scratch_dir: Path = Path("/scratch/audit"),
) -> None:
    spark = get_spark("audit")
    households, groups, slots = audit_months(spark, parquet_dir)
    odd, odd_total = odd_rows(spark, parquet_dir)
    summary = summarize(households, groups, slots, odd_total)
    check_against_ingest(summary, json.loads(ingest_summary_path.read_text()))

    results_dir.mkdir(parents=True, exist_ok=True)
    scratch_dir.mkdir(parents=True, exist_ok=True)
    columns = [
        "year",
        "month",
        "tariff_group",
        *[c for c in groups.columns if c not in ("year", "month", "tariff_group")],
    ]
    groups[columns].sort_values(["year", "month", "tariff_group"]).to_csv(
        results_dir / "m2_audit_by_month_group.csv", index=False
    )
    odd.to_csv(results_dir / "m2_audit_odd_rows.csv", index=False)
    (results_dir / "m2_audit_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    household_table(households).to_csv(scratch_dir / "household_audit.csv", index=False)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    import sys

    daily_main() if sys.argv[1:] == ["daily"] else main()
