"""Did usage change? Milestone 3 results from the household by day table that panel.py builds.

    python -m smartmeters.usage_change pretrend   # 2012 only, run and committed first

The rules are in docs/analysis_plan.md (Main model and the 2026-12-24 entry).
"""

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from smartmeters.did import fit, joint_test
from smartmeters.weighting import MIN_READINGS

PANEL_DIR = Path("/scratch/panel")
RESULTS_DIR = Path("/work/results")
GROUPS = ("Std", "ToU")


def load_days(panel_dir: Path, columns: list[str], first_year: int, last_year: int) -> pd.DataFrame:
    days = pd.read_parquet(
        panel_dir / "days",
        columns=columns,
        filters=[("day", ">=", date(first_year, 1, 1)), ("day", "<=", date(last_year, 12, 31))],
    )
    days["day"] = pd.to_datetime(days["day"])
    return days


def readings_by_year(days: pd.DataFrame) -> pd.DataFrame:
    """Readings per household in 2012 and 2013, with its tariff group. Raises if a household has two."""
    counts = (
        days.groupby(["household_id", "tariff_group", days["day"].dt.year])["readings"]
        .sum()
        .unstack(fill_value=0)
        .reindex(columns=[2012, 2013], fill_value=0)
        .reset_index("tariff_group")
    )
    if counts.index.duplicated().any():
        raise ValueError("a household appears in both tariff groups")
    return counts


def eligible(counts: pd.DataFrame, min_2012: int = MIN_READINGS, min_2013: int = MIN_READINGS) -> pd.Index:
    return counts.index[(counts[2012] >= min_2012) & (counts[2013] >= min_2013)]


def group_sizes(counts: pd.DataFrame, households: pd.Index) -> dict:
    sizes = counts.loc[households, "tariff_group"].value_counts()
    return {group: int(sizes.get(group, 0)) for group in GROUPS}


def pretrend(days: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """ToU against Std month by month in 2012, relative to December, with the joint test.

    `days` holds 2012 household days of the households in the sample.
    """
    month = days["day"].dt.month
    treated = days["tariff_group"] == "ToU"
    terms = pd.DataFrame({f"month_{m:02d}": (treated & (month == m)).astype(float) for m in range(1, 12)})
    result = fit(days["kwh"] / days["readings"], terms, days["household_id"], days["day"], days["readings"])
    test = joint_test(result, list(terms.columns))

    cells = days.groupby([month.rename("month"), "tariff_group"]).agg(
        households=("household_id", "nunique"), kwh=("kwh", "sum"), readings=("readings", "sum")
    )
    cells["mean_kwh"] = cells["kwh"] / cells["readings"]
    wide = cells[["households", "mean_kwh"]].unstack("tariff_group")
    wide.columns = [f"{name}_{group.lower()}" for name, group in wide.columns]

    estimates = result.table()
    estimates.index = pd.Index(range(1, 12), name="month")
    table = estimates[["estimate", "low", "high"]].reindex(range(1, 13), fill_value=0.0).join(wide)

    tou_mean = days.loc[treated, "kwh"].sum() / days.loc[treated, "readings"].sum()
    largest = float(estimates["estimate"].abs().max())
    summary = {
        "outcome": "kWh per half-hour",
        "reference_month": 12,
        "joint_test": test,
        "rejects_at_5_percent": bool(test["p_value"] < 0.05),
        "household_days": result.rows,
        "tou_mean_2012": float(tou_mean),
        "largest_monthly_gap": largest,
        "largest_monthly_gap_percent_of_tou_mean": float(100 * largest / tou_mean),
    }
    return table.rename_axis("month").reset_index(), summary


def run_pretrend(panel_dir: Path = PANEL_DIR, results_dir: Path = RESULTS_DIR) -> dict:
    # 2013 is read for reading counts only (the 90-day rule), never for kWh.
    keys = ["household_id", "tariff_group", "day", "readings"]
    counts = readings_by_year(load_days(panel_dir, keys, 2012, 2013))
    sample = eligible(counts)
    days = load_days(panel_dir, [*keys, "kwh"], 2012, 2012)
    table, summary = pretrend(days[days["household_id"].isin(sample)])
    summary["households"] = group_sizes(counts, sample)
    table.to_csv(results_dir / "m3_pretrend.csv", index=False, lineterminator="\n")
    (results_dir / "m3_pretrend_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(table.to_string(index=False))
    print(json.dumps(summary, indent=2))
    return summary


def main(argv: list[str]) -> None:
    steps = {"pretrend": run_pretrend}
    if len(argv) != 1 or argv[0] not in steps:
        raise SystemExit(f"usage: python -m smartmeters.usage_change [{'|'.join(steps)}]")
    steps[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
