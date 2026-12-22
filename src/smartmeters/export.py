"""Write the 2013 group profile as a star schema of CSV files for the Power BI report.

The fact table holds sums and counts, never a mean. The report divides them with a DAX measure, so
every mean it shows is total kWh over total readings, the same weighting as the Python comparison.
Group-level numbers only: no household identifier leaves the pipeline.
"""

import shutil
from pathlib import Path

import pandas as pd

from smartmeters.tariffs import price_pence_per_kwh

KEYS = ["tariff_group", "band"]
# The Python comparison is rounded to six decimals, so a mean can differ from it by up to 5e-7.
# The extra 1e-12 only absorbs floating-point noise at that bound.
REFERENCE_TOLERANCE = 5e-7 + 1e-12
# Cheapest band first, so a chart that sorts by this column reads from low to high price.
BAND_ORDER = {"Low": 1, "Normal": 2, "High": 3, "Unmatched": 4}


def build_tables(profile: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split the profile into one fact table and three dimensions.

    The profile has the columns group, date, half_hour, band, readings and sum_kwh.
    """
    dates = pd.to_datetime(profile["date"])
    fact = pd.DataFrame(
        {
            "tariff_group": profile["tariff_group"],
            "date_key": dates.dt.strftime("%Y%m%d").astype(int),
            "half_hour": profile["half_hour"],
            "band": profile["band"],
            "readings": profile["readings"],
            "sum_kwh": profile["sum_kwh"],
        }
    ).sort_values(["tariff_group", "date_key", "half_hour"], ignore_index=True)

    days = pd.Series(sorted(dates.unique()))
    dim_date = pd.DataFrame(
        {
            "date_key": days.dt.strftime("%Y%m%d").astype(int),
            "date": days.dt.strftime("%Y-%m-%d"),
            "year": days.dt.year,
            "month": days.dt.month,
            "month_name": days.dt.month_name(),
            "day_name": days.dt.day_name(),
            "is_weekend": days.dt.dayofweek >= 5,
        }
    )
    dim_half_hour = pd.DataFrame({"half_hour": range(48)})
    dim_half_hour["clock_time"] = [f"{h // 2:02d}:{h % 2 * 30:02d}" for h in dim_half_hour["half_hour"]]
    bands = sorted(fact["band"].unique(), key=BAND_ORDER.__getitem__)
    dim_price_band = pd.DataFrame(
        {
            "band": bands,
            "sort_order": [BAND_ORDER[b] for b in bands],
            "tou_price_pence_per_kwh": [price_pence_per_kwh("ToU", b) for b in bands],
            "std_price_pence_per_kwh": [price_pence_per_kwh("Std", b) for b in bands],
        }
    )
    return {
        "fact_group_halfhour": fact,
        "dim_date": dim_date,
        "dim_half_hour": dim_half_hour,
        "dim_price_band": dim_price_band,
    }


def check_against_reference(fact: pd.DataFrame, reference: pd.DataFrame) -> float:
    """Recompute the group-by-band means from the fact table and compare them with the Python comparison.

    Raises if the reading counts differ or a mean differs by more than REFERENCE_TOLERANCE.
    Returns the largest difference.
    """
    totals = fact.groupby(KEYS, as_index=False).agg(readings=("readings", "sum"), sum_kwh=("sum_kwh", "sum"))
    totals["mean"] = totals["sum_kwh"] / totals["readings"]
    wanted = reference[[*KEYS, "readings", "mean_kwh_per_half_hour"]]
    both = totals.merge(wanted, on=KEYS, how="outer", suffixes=("", "_reference"))
    if both.isna().any().any() or (both["readings"] != both["readings_reference"]).any():
        raise RuntimeError(
            f"fact table and Python comparison differ in groups, bands or reading counts:\n{both}"
        )
    gap = (both["mean"] - both["mean_kwh_per_half_hour"]).abs().max()
    if gap > REFERENCE_TOLERANCE:
        raise RuntimeError(f"fact table means differ from the Python comparison by {gap}:\n{both}")
    return float(gap)


def main(
    profile_path: Path = Path("/scratch/profile/group_half_hour_2013.csv"),
    reference_path: Path = Path("/work/results/m1_naive_comparison.csv"),
    out_dir: Path = Path("/bi"),
) -> None:
    """Write the star schema and a copy of the Python comparison, which the report checks itself against.

    Nothing is written if the tables do not reproduce the Python comparison.
    """
    tables = build_tables(pd.read_csv(profile_path))
    gap = check_against_reference(tables["fact_group_halfhour"], pd.read_csv(reference_path))
    print(f"largest difference to the Python comparison: {gap:.3g}")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out_dir / f"{name}.csv", index=False)
        print(f"{name}.csv: {len(table)} rows")
    shutil.copyfile(reference_path, out_dir / "check_python_naive_comparison.csv")


if __name__ == "__main__":
    main()
