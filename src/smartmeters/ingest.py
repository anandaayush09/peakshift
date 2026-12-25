"""Turn the raw Low Carbon London zip into Parquet partitioned by year and month.

No row is dropped here. Rows with a missing or unreadable kWh value or timestamp are kept
and counted, so the Parquet row count can be checked against the rows Spark reads from the CSV.
Both counts come from the same CSV reader, so a line the reader skips (a blank line, say) is in
neither. A separate pandas count of the whole file was made outside this repository.
"""

import json
import os
import platform
import shutil
import subprocess
import time
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

from smartmeters.spark import get_spark

# Every column is read as text. Spark 4 runs in ANSI mode, so a plain cast of the literal
# "Null" (which the file uses for a missing reading) would stop the whole job.
RAW_SCHEMA = StructType(
    [StructField(name, StringType()) for name in ("household_id", "tariff_group", "ts_raw", "kwh_raw")]
)

# The file pads kWh values with spaces, for example " 0.5 ". The timestamp text ends in seven
# fractional digits; the first 19 characters are enough.
KWH_EXPR = "try_cast(trim(kwh_raw) AS double)"
TS_EXPR = "try_to_timestamp(substring(ts_raw, 1, 19), 'yyyy-MM-dd HH:mm:ss')"


def extract_zip(zip_path: Path, out_dir: Path) -> Path:
    """Extract the archive with 7-Zip and return the CSV path. Python's zipfile cannot read Deflate64.

    The files are written to a sibling folder that is renamed once 7-Zip has finished, so out_dir
    exists only when the extraction is complete. A stopped run therefore cannot leave a short CSV
    that the next run would trust.
    """
    if not out_dir.exists():
        partial = out_dir.with_name(out_dir.name + ".partial")
        shutil.rmtree(partial, ignore_errors=True)
        partial.mkdir(parents=True)
        subprocess.run(["7z", "x", "-y", "-bso0", "-bsp0", f"-o{partial}", str(zip_path)], check=True)
        partial.rename(out_dir)
    csvs = sorted(out_dir.glob("*.csv"))
    if len(csvs) != 1:
        raise RuntimeError(f"expected one CSV in {out_dir}, found {len(csvs)}")
    return csvs[0]


def read_raw(spark: SparkSession, csv_path: Path) -> DataFrame:
    """Read the CSV as text with the declared schema. The header line is skipped."""
    return spark.read.csv(str(csv_path), header=True, schema=RAW_SCHEMA)


def parse(raw: DataFrame) -> DataFrame:
    """Add typed timestamp, kWh and the year and month used for partitioning."""
    return (
        raw.withColumn("ts", F.expr(TS_EXPR))
        .withColumn("kwh", F.expr(KWH_EXPR))
        .withColumn("year", F.year("ts"))
        .withColumn("month", F.month("ts"))
        .select("household_id", "tariff_group", "ts", "kwh", "year", "month")
    )


def write_parquet(parsed: DataFrame, parquet_dir: Path) -> None:
    """Write one file per (year, month). Without the repartition each task writes its own file for
    every month it holds, so there would be many small files (I did not run that case to count them)."""
    (
        parsed.repartition("year", "month")
        .write.mode("overwrite")
        .partitionBy("year", "month")
        .option("compression", "snappy")
        .parquet(str(parquet_dir))
    )


def count_raw_problems(raw: DataFrame) -> dict:
    """Count rows the typed columns cannot represent, split into the known cause and anything else."""
    is_null_literal = F.trim(F.col("kwh_raw")) == "Null"
    kwh_ok = F.expr(KWH_EXPR).isNotNull()
    ts_ok = F.expr(TS_EXPR).isNotNull()
    row = raw.agg(
        F.count(F.lit(1)).alias("csv_rows"),
        F.sum(is_null_literal.cast("long")).alias("kwh_null_literal"),
        F.sum((~kwh_ok & ~is_null_literal).cast("long")).alias("kwh_unparsed_other"),
        F.sum((~ts_ok).cast("long")).alias("ts_unparsed"),
    ).collect()[0]
    return {k: int(row[k] or 0) for k in row.asDict()}


def count_duplicates(spark: SparkSession, parquet_dir: Path) -> dict:
    """Count repeated readings month by month, so no single group-by has to hold all 168 million rows.

    A key duplicate repeats (household, timestamp). An exact duplicate also repeats group and kWh.
    The struct keeps rows with a null kWh in the distinct count, which countDistinct on separate
    columns would skip.
    """
    readings = spark.read.parquet(str(parquet_dir))
    months = readings.select("year", "month").distinct().collect()
    key_dups = exact_dups = 0
    for m in months:
        part = readings.where(F.col("year").eqNullSafe(m["year"]) & F.col("month").eqNullSafe(m["month"]))
        per_key = part.groupBy("household_id", "ts").agg(
            F.count(F.lit(1)).alias("n"),
            F.count_distinct(F.struct("tariff_group", "kwh")).alias("distinct_values"),
        )
        row = per_key.agg(
            F.sum(F.col("n") - 1).alias("key"),
            F.sum(F.col("n") - F.col("distinct_values")).alias("exact"),
        ).collect()[0]
        key_dups += int(row["key"] or 0)
        exact_dups += int(row["exact"] or 0)
    return {"key_duplicates": key_dups, "exact_duplicates": exact_dups}


def directory_bytes(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def container_memory() -> dict:
    """Peak and total memory of the Docker container, read from its cgroup. None where unavailable."""

    def read(path: str) -> int | None:
        try:
            return int(Path(path).read_text().strip())
        except (OSError, ValueError):
            return None

    meminfo_kb = None
    try:
        meminfo_kb = int(Path("/proc/meminfo").read_text().split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return {
        "container_peak_bytes": read("/sys/fs/cgroup/memory.peak"),
        "vm_total_bytes": meminfo_kb * 1024 if meminfo_kb else None,
    }


def ingest(csv_path: Path, parquet_dir: Path) -> dict:
    """Convert one CSV to Parquet and return the run summary.

    Raises if the Parquet row count differs from the rows Spark reads from the CSV.
    """
    spark = get_spark("ingest")
    timings = {}

    start = time.monotonic()
    raw = read_raw(spark, csv_path)
    problems = count_raw_problems(raw)
    timings["count_raw_seconds"] = round(time.monotonic() - start, 1)

    start = time.monotonic()
    write_parquet(parse(raw), parquet_dir)
    timings["write_seconds"] = round(time.monotonic() - start, 1)

    start = time.monotonic()
    written = spark.read.parquet(str(parquet_dir))
    parquet_rows = written.count()
    by_group_year = {
        f"{r['tariff_group']}|{r['year']}": r["n"]
        for r in written.groupBy("tariff_group", "year").agg(F.count(F.lit(1)).alias("n")).collect()
    }
    summary = {
        **problems,
        "parquet_rows": parquet_rows,
        "rows_match": parquet_rows == problems["csv_rows"],
        "rows_by_group_year": dict(sorted(by_group_year.items())),
        **count_duplicates(spark, parquet_dir),
        "parquet_bytes": directory_bytes(parquet_dir),
        "csv_bytes": csv_path.stat().st_size,
        "check_seconds": round(time.monotonic() - start, 1),
        **timings,
        **container_memory(),
        "cpus": os.cpu_count(),
        "spark_version": spark.version,
        "python": platform.python_version(),
    }
    if not summary["rows_match"]:
        raise RuntimeError(f"row count mismatch: {summary}")
    return summary


def main(
    zip_path: Path = Path("/data/raw/lcl/LCL-FullData.zip"),
    interim_dir: Path = Path("/scratch/interim/lcl"),
    parquet_dir: Path = Path("/scratch/parquet/readings"),
    summary_path: Path = Path("/work/results/m1_ingest_summary.json"),
) -> None:
    start = time.monotonic()
    csv_path = extract_zip(zip_path, interim_dir)
    extract_seconds = round(time.monotonic() - start, 1)
    summary = {"extract_seconds": extract_seconds, **ingest(csv_path, parquet_dir)}
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
