"""Write the tables the Power BI report reads: a star schema of the 2013 group profile, and one small
table for each later finding, built from the files in results/.

The fact table holds sums and counts, never a mean. The report divides them with a DAX measure, so
every mean it shows is total kWh over total readings, the same weighting as the Python comparison.
Group-level numbers only: no household identifier leaves the pipeline.
"""

import json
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
HALF_HOUR = pd.Timedelta(30, unit="min")
PRICE_HOMES, FLAT_HOMES = "Changing price", "Flat price"
# The report shows the alignment the analysis uses (London time minus 30 minutes); see docs/data_audit.md.
LABELS = "aligned"
# The share of homes picked at which the ranking methods are compared: the top fifth.
TOP_FIFTH = 0.2


def london_start(profile: pd.DataFrame) -> pd.Series:
    """London time at the start of each half-hour: the stamps are read as UTC and mark the end."""
    stamps = pd.to_datetime(profile["date"]) + pd.to_timedelta(profile["half_hour"] * 30, unit="min")
    utc = (stamps - HALF_HOUR).dt.tz_localize("UTC")
    return utc.dt.tz_convert("Europe/London").dt.tz_localize(None)


def build_tables(profile: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Split the profile into one fact table and three dimensions.

    The profile has the columns group, date, half_hour, band, readings and sum_kwh, by the stamps as
    written. The day and half-hour come out in London time. The band stays as written, so the fact table
    still adds up to the Python comparison.
    """
    start = london_start(profile)
    fact = (
        profile.assign(
            date_key=start.dt.strftime("%Y%m%d").astype(int),
            half_hour=start.dt.hour * 2 + start.dt.minute // 30,
        )
        # The hour the clocks repeat in October puts two stamps on one London half-hour.
        .groupby(["tariff_group", "date_key", "half_hour", "band"], as_index=False)[["readings", "sum_kwh"]]
        .sum()
    )

    days = pd.Series(sorted(start.dt.normalize().unique()))
    dim_date = pd.DataFrame(
        {
            "date_key": days.dt.strftime("%Y%m%d").astype(int),
            "date": days.dt.strftime("%Y-%m-%d"),
            "year": days.dt.year,
            "month": days.dt.month,
            "month_name": days.dt.month_name(),
            "day_name": days.dt.day_name(),
            "is_weekend": days.dt.dayofweek >= 5,
            "day_type": (days.dt.dayofweek >= 5).map({True: "Weekend", False: "Weekday"}),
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


def report_tables(results_dir: Path) -> dict[str, pd.DataFrame]:
    """One small table for each thing the report says beyond the 2013 means, taken from results/."""

    def table(file: str, **where) -> pd.DataFrame:
        rows = pd.read_csv(results_dir / file)
        for column, value in where.items():
            rows = rows[rows[column] == value]
        return rows

    def data(name: str) -> dict:
        return json.loads((results_dir / name).read_text(encoding="utf-8"))

    def one(file: str, **where) -> pd.Series:
        rows = table(file, **where)
        if len(rows) != 1:
            raise RuntimeError(f"{file} has {len(rows)} rows for {where}, expected one")
        return rows.iloc[0]

    split = data("m4_bills_summary.json")["split_pounds_per_year"]
    share = {
        band: one("m3_usage_change.csv", outcome=f"{band}_share_points", labels=LABELS)
        for band in ("high", "low")
    }
    bills = table("m4_yearly_bills.csv", labels=LABELS, sample="at_least_95_percent_of_2013")
    bills = bills.set_index("group")
    houses = data("m3_usage_change_summary.json")["households"]
    headline = pd.DataFrame(
        [
            {
                # The change as a fraction of what the share would have been without it.
                **{
                    f"{band}_share_change": row["estimate"] / (row["tou_mean_2013"] - row["estimate"])
                    for band, row in share.items()
                },
                "saving_pounds": split["total"],
                "paying_less_price": bills.loc["ToU", "share_paying_less"],
                "paying_less_flat": bills.loc["Std", "share_paying_less"],
                "households_price": houses["ToU"],
                "households_flat": houses["Std"],
            }
        ]
    )

    within = table("m3_within_2013.csv", labels=LABELS).set_index("band")
    response = pd.DataFrame(
        [
            {
                "price_time": time,
                "time_sort": sort,
                "homes": homes,
                "difference_kwh": within.loc[band, column],
            }
            for sort, (band, time) in enumerate((("High", "Expensive times"), ("Low", "Cheap times")), 1)
            for homes, column in ((PRICE_HOMES, "tou_difference_kwh"), (FLAT_HOMES, "std_difference_kwh"))
        ]
    )

    steps = table("m4_saving_spread.csv")
    lows = steps["saving_from_pounds"].tolist()
    spread = pd.DataFrame(
        {
            "saving_step": [f"<{lows[1]:.0f}", *(f"{low:.0f}" for low in lows[1:-1]), f"{lows[-1]:.0f}+"],
            "step_sort": range(1, len(lows) + 1),
            "share_price": steps["share_tou"],
            "share_flat": steps["share_std"],
        }
    )

    habits = one("m4_split.csv", labels=LABELS, part="from_moving_use")
    tariff = one("m4_split.csv", labels=LABELS, part="from_the_tariff")
    parts = pd.DataFrame(
        {
            "part": ["Moving use to cheaper times", "The cheaper tariff itself"],
            "part_sort": [1, 2],
            "pounds": [habits["pounds_per_year"], tariff["pounds_per_year"]],
        }
    )

    fifths = table("m5_by_fifth.csv", rule="size")
    names = {1: "Smallest fifth", 2: "Second", 3: "Middle", 4: "Fourth", 5: "Biggest fifth"}
    by_size = pd.DataFrame(
        {
            "size_group": fifths["fifth"].map(names),
            "size_sort": fifths["fifth"],
            "homes": fifths["group"].map({"ToU": PRICE_HOMES, "Std": FLAT_HOMES}),
            "cut_kwh": fifths["mean_cut_kwh"],
        }
    )

    picked = table("m5_picked.csv")
    picked = picked[(picked["households_picked"] - TOP_FIFTH).abs() < 1e-9].iloc[0]
    forest = one("m6_compare.csv", name="forest", labels=LABELS)
    picking = pd.DataFrame(
        {
            "method": [
                "Picked at random",
                "Highest evening use before",
                "Biggest homes before",
                "Best model",
                "Their own later response",
            ],
            "method_sort": range(1, 6),
            "share_found": [
                picked["random"],
                picked["evening_share"],
                picked["size"],
                forest["top_fifth_share"],
                picked["own_other_months"],
            ],
        }
    )

    total = one("m3_usage_change.csv", outcome="kwh_per_half_hour", run="headline")
    size = one("m5_rules.csv", labels=LABELS, rule="size")
    findings = pd.DataFrame(
        [
            (
                "Use when the price was high, against flat-price homes",
                f"{within.loc['High', 'gap_kwh']:+.4f} kWh per half-hour",
                f"{within.loc['High', 'low']:+.4f} to {within.loc['High', 'high']:+.4f}",
                "Clear: same direction however the price times are lined up",
            ),
            (
                "Use when the price was cheap, against flat-price homes",
                f"{within.loc['Low', 'gap_kwh']:+.4f} kWh per half-hour",
                f"{within.loc['Low', 'low']:+.4f} to {within.loc['Low', 'high']:+.4f}",
                "Clear: same direction however the price times are lined up",
            ),
            (
                "Total use",
                f"{total['estimate_percent']:+.1f} percent",
                f"{total['low_percent']:+.1f} to {total['high_percent']:+.1f} percent",
                "Small and likely, not settled: the gap drifts as much within 2012",
            ),
            (
                "Saving from moving use, a year",
                f"{habits['pounds_per_year']:.1f} pounds",
                f"{habits['low_pounds']:.1f} to {habits['high_pounds']:.1f} pounds",
                "Association only: the check on 2012 failed",
            ),
            (
                "Picking who responds by size of home",
                f"rank correlation {size['rank']:.2f}",
                f"{size['rank_low']:.2f} to {size['rank_high']:.2f}",
                "Weak",
            ),
            (
                "Would the prices do this to anyone?",
                "not estimated",
                "",
                "Not shown: these homes volunteered",
            ),
        ],
        columns=["finding", "estimate", "range_95", "how_sure"],
    )
    findings.insert(0, "sort", range(1, len(findings) + 1))

    return {
        "report_headline": headline,
        "report_price_response": response,
        "report_saving_spread": spread,
        "report_saving_parts": parts,
        "report_cut_by_size": by_size,
        "report_picking": picking,
        "report_findings": findings,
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
    results_dir: Path = Path("/work/results"),
) -> None:
    """Write the star schema and a copy of the Python comparison, which the report checks itself against.

    Nothing is written if the tables do not reproduce the Python comparison.
    """
    tables = build_tables(pd.read_csv(profile_path))
    gap = check_against_reference(tables["fact_group_halfhour"], pd.read_csv(reference_path))
    print(f"largest difference to the Python comparison: {gap:.3g}")
    tables |= report_tables(results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(out_dir / f"{name}.csv", index=False)
        print(f"{name}.csv: {len(table)} rows")
    shutil.copyfile(reference_path, out_dir / "check_python_naive_comparison.csv")


if __name__ == "__main__":
    main()
