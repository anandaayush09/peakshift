"""Did usage change? Milestone 3 results from the household by day table that panel.py builds.

    python -m smartmeters.usage_change pretrend   # 2012 only, run and committed first
    python -m smartmeters.usage_change answer     # 2012 against 2013
    python -m smartmeters.usage_change charts     # draw docs/figures/m3_*.svg from the result files

The rules are in docs/analysis_plan.md (Main model and the 2026-12-24 entry).
"""

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from smartmeters.did import Z_95, fit, joint_test
from smartmeters.panel import VERSIONS
from smartmeters.svgplot import bar_chart, line_chart
from smartmeters.weighting import MIN_READINGS

PANEL_DIR = Path("/scratch/panel")
RESULTS_DIR = Path("/work/results")
GROUPS = ("Std", "ToU")
AUDIT_TABLE = Path("/scratch/audit/household_audit.csv")
CLOCK_CHANGE_DAYS = pd.to_datetime(["2012-03-25", "2012-10-28", "2013-03-31", "2013-10-27"])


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


def month_terms(treated: pd.Series, month: pd.Series, months) -> pd.DataFrame:
    """One 0 or 1 column per month in `months`: price-group days of that month."""
    return pd.DataFrame({m: (treated & (month == m)).astype(float) for m in months})


def pretrend(
    days: pd.DataFrame,
    y: pd.Series | None = None,
    weight: pd.Series | None = None,
    outcome: str = "kWh per half-hour",
    mean_name: str = "mean_kwh",
) -> tuple[pd.DataFrame, dict]:
    """ToU against Std month by month in 2012, relative to December, with the joint test.

    `days` holds 2012 household days of the households in the sample. The outcome is mean kWh per
    half-hour weighted by readings, unless `y` and `weight` give another.
    """
    if y is None:
        y, weight = days["kwh"] / days["readings"], days["readings"]
    assert weight is not None, "y and weight come together"
    month = days["day"].dt.month
    treated = days["tariff_group"] == "ToU"
    terms = month_terms(treated, month, range(1, 12))  # December is the reference
    result = fit(y, terms, days["household_id"], days["day"], weight)
    test = joint_test(result, list(terms.columns))

    cells = (
        days[["tariff_group", "household_id"]]
        .assign(month=month, total=y * weight, weight=weight)
        .groupby(["month", "tariff_group"])
        .agg(households=("household_id", "nunique"), total=("total", "sum"), weight=("weight", "sum"))
    )
    cells[mean_name] = cells["total"] / cells["weight"]
    wide = cells[["households", mean_name]].unstack("tariff_group")
    wide.columns = [f"{name}_{group.lower()}" for name, group in wide.columns]

    estimates = result.table()
    estimates.index = pd.Index(range(1, 12), name="month")
    table = estimates[["estimate", "low", "high"]].reindex(range(1, 13), fill_value=0.0).join(wide)

    tou_mean = np.average(y[treated], weights=weight[treated])
    largest = float(estimates["estimate"].abs().max())
    summary = {
        "outcome": outcome,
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


def complete_days(days: pd.DataFrame) -> pd.DataFrame:
    """Days with all 48 readings, leaving out the four days of 2012 and 2013 when the clocks changed."""
    return days[(days["readings"] == 48) & ~days["day"].isin(CLOCK_CHANGE_DAYS)]


def effect(days: pd.DataFrame, y: pd.Series, weight: pd.Series, unit: pd.Series | None = None) -> dict:
    """The one-term model: how much more ToU changed from 2012 to 2013 than Std did."""
    year = days["day"].dt.year
    treated = (days["tariff_group"] == "ToU") & (year == 2013)
    terms = pd.DataFrame({"tou_2013": treated.astype(float)})
    units = days["household_id"] if unit is None else unit
    result = fit(y, terms, units, days["day"], weight, cluster=days["household_id"])
    row = result.table().iloc[0]
    sizes = days.drop_duplicates("household_id")["tariff_group"].value_counts()
    return {
        "estimate": float(row["estimate"]),
        "low": float(row["low"]),
        "high": float(row["high"]),
        "households_std": int(sizes.get("Std", 0)),
        "households_tou": int(sizes.get("ToU", 0)),
        "rows": result.rows,
        "tou_mean_2013": float(np.average(y[treated], weights=weight[treated])),
    }


def as_percent(row: dict) -> dict:
    """The estimate and its interval against what ToU use would have been: the 2013 mean less the estimate."""
    base = row["tou_mean_2013"] - row["estimate"]
    return {f"{key}_percent": 100 * row[key] / base for key in ("estimate", "low", "high")}


def headline_runs(days: pd.DataFrame, counts: pd.DataFrame, mostly_zero: pd.Index) -> list[dict]:
    """The headline model and every rerun listed in the plan. Outcome: mean kWh per half-hour."""
    main_sample = eligible(counts)
    runs = {
        "headline": main_sample,
        "same_season": main_sample,
        "without_mostly_zero_households": main_sample.difference(mostly_zero),
        "at_least_8640_readings_in_2012": eligible(counts, min_2012=8640),
        "without_2013_half_of_90_day_rule": eligible(counts, min_2013=0),
        "households_weighted_equally": main_sample,
    }
    rows = []
    for name, sample in runs.items():
        part = days[days["household_id"].isin(sample)]
        weight = part["readings"].astype(float)
        unit = None
        if name == "same_season":
            unit = part["household_id"].astype(str) + "-" + part["day"].dt.month.astype(str)
            years = part["day"].dt.year.groupby(unit).transform("nunique")
            part, unit, weight = part[years == 2], unit[years == 2], weight[years == 2]
        if name == "households_weighted_equally":
            weight = weight / weight.groupby(part["household_id"]).transform("sum")
        row = effect(part, part["kwh"] / part["readings"], weight, unit)
        rows.append({"outcome": "kwh_per_half_hour", "run": name, "labels": "none", **row, **as_percent(row)})
    return rows


def disagrees(headline: dict, check: dict) -> bool:
    """The rule of 2026-12-24: a different sign, or the headline outside the check's 95 percent interval."""
    other_sign = (headline["estimate"] > 0) != (check["estimate"] > 0)
    return bool(other_sign or not check["low"] <= headline["estimate"] <= check["high"])


def within_2013(contrast: pd.DataFrame, sample: pd.Index) -> pd.DataFrame:
    """ToU against Std in each household's High (or Low) use less its Normal use at the same clock time."""
    rows = []
    kept = contrast[contrast["household_id"].isin(sample)]
    for (version, band), part in kept.groupby(["version", "band"]):
        stats = part.groupby("tariff_group")["difference_kwh"].agg(["mean", "var", "count"])
        gap = stats.loc["ToU", "mean"] - stats.loc["Std", "mean"]
        se = float(np.sqrt((stats["var"] / stats["count"]).sum()))
        rows.append(
            {
                "band": band,
                "labels": version,
                "tou_difference_kwh": stats.loc["ToU", "mean"],
                "std_difference_kwh": stats.loc["Std", "mean"],
                "gap_kwh": gap,
                "low": gap - Z_95 * se,
                "high": gap + Z_95 * se,
                "households_std": int(stats.loc["Std", "count"]),
                "households_tou": int(stats.loc["ToU", "count"]),
            }
        )
    return pd.DataFrame(rows)


def plain_change(days: pd.DataFrame) -> dict:
    """A check by hand: the average household's change in mean kWh per half-hour, by group."""
    year = days["day"].dt.year.rename("year")
    totals = days.groupby(["household_id", "tariff_group", year])[["kwh", "readings"]].sum()
    rate = (totals["kwh"] / totals["readings"]).unstack("year")
    change = (rate[2013] - rate[2012]).groupby("tariff_group").mean()
    return {
        "std_change": float(change["Std"]),
        "tou_change": float(change["ToU"]),
        "difference": float(change["ToU"] - change["Std"]),
    }


def monthly_gap(days: pd.DataFrame) -> pd.DataFrame:
    """The picture over both years, for the chart: ToU against Std each month, relative to December 2012."""
    month = days["day"].dt.year * 100 + days["day"].dt.month
    treated = days["tariff_group"] == "ToU"
    months = sorted(month.unique())
    terms = month_terms(treated, month, [m for m in months if m != 201212])
    result = fit(days["kwh"] / days["readings"], terms, days["household_id"], days["day"], days["readings"])
    table = result.table().set_index("term")[["estimate", "low", "high"]].reindex(months, fill_value=0.0)
    table.index = pd.Index([f"{m // 100}-{m % 100:02d}" for m in months], name="month")
    return table.reset_index()


def mostly_zero_households(audit_table: Path = AUDIT_TABLE) -> pd.Index:
    """Households whose readings are more than half zero, from the milestone 2 audit."""
    audit = pd.read_csv(audit_table, usecols=["household_id", "zero", "rows"])
    return pd.Index(audit.loc[audit["zero"] / audit["rows"] > 0.5, "household_id"])


def supporting_outcomes(days: pd.DataFrame) -> list[dict]:
    """Daily kWh and the High and Low shares, on complete days of the households in the sample."""
    full = complete_days(days)
    ones = pd.Series(1.0, index=full.index)
    row = effect(full, full["kwh"], ones)
    rows = [{"outcome": "daily_kwh", "run": "headline", "labels": "none", **row, **as_percent(row)}]
    # Days without a label (1 and 2 January 2012) and days with no use have no share.
    part = full[(full["labelled"] == 48) & (full["kwh"] > 0)]
    ones = pd.Series(1.0, index=part.index)
    for band in ("high", "low"):
        for version in VERSIONS:
            share = 100 * part[f"{band}_kwh_{version}"] / part["kwh"]
            row = effect(part, share, ones)
            rows.append({"outcome": f"{band}_share_points", "run": "headline", "labels": version, **row})
    return rows


def run_answer(
    panel_dir: Path = PANEL_DIR, results_dir: Path = RESULTS_DIR, audit_table: Path = AUDIT_TABLE
) -> dict:
    before = json.loads((results_dir / "m3_pretrend_summary.json").read_text())
    keys = ["household_id", "tariff_group", "day", "readings"]
    bands = [f"{band}_kwh_{version}" for band in ("high", "low") for version in VERSIONS]
    days = load_days(panel_dir, [*keys, "kwh", "labelled", *bands], 2012, 2013)
    counts = readings_by_year(days)
    sample = eligible(counts)
    zero = mostly_zero_households(audit_table)
    # The widest sample any run needs.
    days = days[days["household_id"].isin(eligible(counts, min_2013=0))]
    main_days = days[days["household_id"].isin(sample)]

    runs = headline_runs(days, counts, zero)
    rows = runs + supporting_outcomes(main_days)
    pd.DataFrame(rows).to_csv(results_dir / "m3_usage_change.csv", index=False, lineterminator="\n")
    inside = within_2013(pd.read_csv(panel_dir / "contrast.csv"), sample)
    inside.to_csv(results_dir / "m3_within_2013.csv", index=False, lineterminator="\n")
    monthly_gap(main_days).to_csv(results_dir / "m3_monthly_gap.csv", index=False, lineterminator="\n")

    by_run = {row["run"]: row for row in runs}
    summary = {
        "households": group_sizes(counts, sample),
        "households_mostly_zero_in_sample": int(sample.isin(zero).sum()),
        "called": "association" if before["rejects_at_5_percent"] else "difference-in-differences estimate",
        "headline": by_run["headline"],
        "same_season_disagrees": disagrees(by_run["headline"], by_run["same_season"]),
        "plain_change_check": plain_change(main_days),
    }
    (results_dir / "m3_usage_change_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(pd.DataFrame(rows).to_string(index=False))
    print(inside.to_string(index=False))
    print(json.dumps(summary, indent=2))
    return summary


def run_charts(results_dir: Path = RESULTS_DIR, figures_dir: Path = Path("/work/docs/figures")) -> None:
    gap = pd.read_csv(results_dir / "m3_monthly_gap.csv")
    name = "ToU minus Std"
    svg = line_chart(
        list(gap["month"]),
        {name: list(gap["estimate"])},
        "Gap between the groups, month by month",
        "Month",
        "kWh per half-hour, against December 2012",
        bands={name: (list(gap["low"]), list(gap["high"]))},
    )
    (figures_dir / "m3_monthly_gap.svg").write_text(svg + "\n", encoding="utf-8")

    rows = pd.read_csv(results_dir / "m3_usage_change.csv")
    shares = rows[rows["outcome"].str.endswith("share_points")]
    svg = bar_chart(
        [f"{o.split('_')[0].title()}, {v}" for o, v in zip(shares["outcome"], shares["labels"], strict=True)],
        list(shares["estimate"]),
        "Change in the share of use, 2012 to 2013, ToU against Std",
        "Price band and label alignment",
        "Percentage points",
        intervals=list(zip(shares["low"], shares["high"], strict=True)),
    )
    (figures_dir / "m3_share_change.svg").write_text(svg + "\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    steps = {"pretrend": run_pretrend, "answer": run_answer, "charts": run_charts}
    if len(argv) != 1 or argv[0] not in steps:
        raise SystemExit(f"usage: python -m smartmeters.usage_change [{'|'.join(steps)}]")
    steps[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
