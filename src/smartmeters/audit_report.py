"""Charts and a few extra household counts for the data audit, built from tables the audit already wrote.

No Spark here. Inputs are the files in results/ and the household table in the scratch volume. Outputs
are SVG files in docs/figures/ and results/m2_audit_household_summary.json (counts only).
"""

import json
from pathlib import Path

import pandas as pd

from smartmeters.svgplot import bar_chart, line_chart

# Edges of the groups in the missing-share chart, as shares of a household's own span.
MISSING_EDGES = (0.0, 0.001, 0.005, 0.01, 0.05, 0.10, 1.01)
MISSING_LABELS = ("<0.1%", "0.1-0.5%", "0.5-1%", "1-5%", "5-10%", ">10%")


def clock_chart(table: pd.DataFrame, season: str) -> str:
    """Gap in the mean ToU/Std ratio between each label shift and shift 0, for High and Low half-hours."""
    rows = table[table["season"] == season].sort_values("shift_half_hours")
    return line_chart(
        [f"{s:+d}" if s else "0" for s in rows["shift_half_hours"]],
        {
            "High half-hours": list(rows["high_gap_to_shift0"]),
            "Low half-hours": list(rows["low_gap_to_shift0"]),
        },
        f"Label shift test, {season}: gap to shift 0 (95% interval shaded)",
        "labels moved by this many half-hours",
        "change in ToU / Std ratio vs shift 0",
        bands={
            "High half-hours": (list(rows["high_gap_ci_low"]), list(rows["high_gap_ci_high"])),
            "Low half-hours": (list(rows["low_gap_ci_low"]), list(rows["low_gap_ci_high"])),
        },
    )


def households_by_month_chart(by_month: pd.DataFrame) -> str:
    """Households with at least one reading in each month, by group."""
    wide = by_month.pivot_table(
        index=["year", "month"], columns="tariff_group", values="households"
    ).sort_index()
    labels = [f"{y}-{m:02d}" for y, m in wide.index]
    return line_chart(
        labels,
        {group: list(wide[group]) for group in wide.columns},
        "Households with readings, by month",
        "month",
        "households",
        y_range=(0, float(wide.max().max()) * 1.05),
    )


def daily_households_chart(daily: pd.DataFrame) -> str:
    """Households with a reading on each date, by group."""
    wide = daily.pivot(index="date", columns="tariff_group", values="households").sort_index()
    return line_chart(
        [str(d)[:7] for d in wide.index],
        {group: list(wide[group]) for group in wide.columns},
        "Households with a reading, by date",
        "date",
        "households",
        y_range=(0, float(wide.max().max()) * 1.05),
    )


def missing_share_chart(households: pd.DataFrame) -> str:
    """How many households are missing what share of the half-hours between their first and last reading."""
    share = households["missing_share"].clip(lower=0)
    counts = pd.cut(share, bins=list(MISSING_EDGES), labels=list(MISSING_LABELS), right=False).value_counts()
    return bar_chart(
        list(MISSING_LABELS),
        [float(counts.get(label, 0)) for label in MISSING_LABELS],
        "Households by share of half-hours missing in their own span",
        "share missing",
        "households",
    )


def high_end_chart(by_month: pd.DataFrame) -> str:
    """The 99.9th percentile and the largest reading in each month, by group, in kWh per half-hour."""
    wide = by_month.pivot_table(
        index=["year", "month"], columns="tariff_group", values=["p99_9", "kwh_max"]
    ).sort_index()
    labels = [f"{y}-{m:02d}" for y, m in wide.index]
    series = {}
    for group in sorted(by_month["tariff_group"].unique()):
        series[f"{group} 99.9th percentile"] = list(wide[("p99_9", group)])
        series[f"{group} largest"] = list(wide[("kwh_max", group)])
    return line_chart(
        labels, series, "Largest readings by month", "month", "kWh in a half-hour", y_range=(0, 12)
    )


def household_summary(households: pd.DataFrame) -> dict:
    """Counts of households by how often they read zero, and the kind of zero they show."""
    zero_share = households["zero"] / households["rows"]
    return {
        "households": int(len(households)),
        "zero_share_quantiles": {
            f"p{round(q * 100)}": float(zero_share.quantile(q)) for q in (0.5, 0.9, 0.99, 1.0)
        },
        "households_with_zero_share_over": {
            f"{level}": int((zero_share > level).sum()) for level in (0.05, 0.10, 0.50)
        },
        "households_with_no_zero": int((households["zero"] == 0).sum()),
        "households_with_one_reading_only": int((households["rows"] == 1).sum()),
    }


def main(
    results_dir: Path = Path("/work/results"),
    scratch_dir: Path = Path("/scratch/audit"),
    figures_dir: Path = Path("/work/docs/figures"),
) -> None:
    figures_dir.mkdir(parents=True, exist_ok=True)
    clock = pd.read_csv(results_dir / "m2_clock_test.csv")
    by_month = pd.read_csv(results_dir / "m2_audit_by_month_group.csv")
    daily = pd.read_csv(results_dir / "m2_audit_daily.csv")
    households = pd.read_csv(scratch_dir / "household_audit.csv")
    charts = {
        "m2_clock_winter.svg": clock_chart(clock, "winter"),
        "m2_clock_summer.svg": clock_chart(clock, "summer"),
        "m2_households_by_month.svg": households_by_month_chart(by_month),
        "m2_households_by_date.svg": daily_households_chart(daily),
        "m2_missing_share.svg": missing_share_chart(households),
        "m2_largest_readings.svg": high_end_chart(by_month),
    }
    for name, svg in charts.items():
        (figures_dir / name).write_text(svg + "\n", encoding="utf-8")
    summary = household_summary(households)
    (results_dir / "m2_audit_household_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
