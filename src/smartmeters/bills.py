"""What happened to bills? Milestone 4 results from the household by day table that panel.py builds.

    python -m smartmeters.bills before   # 2012 only, run and committed first
    python -m smartmeters.bills answer   # the split of the saving, and yearly bills
    python -m smartmeters.bills charts   # draw docs/figures/m4_*.svg from the result files

The rules are in docs/analysis_plan.md (Bills and the milestone 4 entry). Prices are as listed: no
standing charge, VAT or safety net. Every output holds group totals only.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from smartmeters.panel import VERSIONS
from smartmeters.svgplot import bar_chart, line_chart
from smartmeters.tariffs import STD_PENCE_PER_KWH, TOU_PENCE_PER_KWH
from smartmeters.usage_change import (
    GROUPS,
    PANEL_DIR,
    RESULTS_DIR,
    complete_days,
    effect,
    eligible,
    group_sizes,
    load_days,
    pretrend,
    readings_by_year,
)

FULL_YEAR = 365 * 48
YEARLY_MIN_READINGS = 16644  # 95 percent of a year of half-hours
PERCENTILES = (5, 25, 50, 75, 95)
# Pounds saved in a year, for the chart of the spread. The ends are open.
SPREAD_EDGES = [-np.inf, *range(-50, 85, 5), np.inf]
KEYS = ["household_id", "tariff_group", "day", "readings"]
BAND_COLUMNS = [f"{band}_kwh_{version}" for band in ("high", "low") for version in VERSIONS]


def costs(rows: pd.DataFrame, version: str) -> pd.DataFrame:
    """Flat and changing-price cost and the saving, in pence. Anything not High or Low is Normal."""
    high, low = rows[f"high_kwh_{version}"], rows[f"low_kwh_{version}"]
    flat = rows["kwh"] * STD_PENCE_PER_KWH
    changing = (
        high * TOU_PENCE_PER_KWH["High"]
        + low * TOU_PENCE_PER_KWH["Low"]
        + (rows["kwh"] - high - low) * TOU_PENCE_PER_KWH["Normal"]
    )
    return pd.DataFrame({"flat": flat, "changing": changing, "saving": flat - changing})


def split_days(days: pd.DataFrame) -> pd.DataFrame:
    """The days the split uses: all 48 readings, each with a label, clock-change days left out."""
    full = complete_days(days)
    return full[full["labelled"] == 48]


def before(days: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The 2012 event study with saving per day as the outcome, for each label alignment."""
    part = split_days(days)
    weight = pd.Series(1.0, index=part.index)
    tables, summaries = [], {}
    for version in VERSIONS:
        table, summary = pretrend(
            part, costs(part, version)["saving"], weight, "saving in pence per day", "mean_saving_pence"
        )
        # A share of a saving that can be near zero means nothing.
        del summary["largest_monthly_gap_percent_of_tou_mean"]
        tables.append(table.assign(labels=version))
        summaries[version] = summary
    return pd.concat(tables, ignore_index=True), summaries


def split(days: pd.DataFrame, using_less: dict, checks: dict) -> list[dict]:
    """ToU households' saving per day in 2013, split into moving use and the tariff itself.

    `days` holds 2012 and 2013 of the sample. `using_less` is milestone 3's change in daily kWh with
    its interval. `checks` is the 2012 test per alignment.
    """
    part = split_days(days)
    ones = pd.Series(1.0, index=part.index)
    rows = []
    for version in VERSIONS:
        saving = costs(part, version)["saving"]
        model = effect(part, saving, ones)
        std_2013 = (part["tariff_group"] == "Std") & (part["day"].dt.year == 2013)
        parts = {
            "total": (model["tou_mean_2013"], None, None),
            "from_moving_use": (model["estimate"], model["low"], model["high"]),
            "from_the_tariff": (model["tou_mean_2013"] - model["estimate"], None, None),
            # Using less saves money, so the sign turns and the interval ends swap.
            "from_using_less": (
                -using_less["estimate"] * STD_PENCE_PER_KWH,
                -using_less["high"] * STD_PENCE_PER_KWH,
                -using_less["low"] * STD_PENCE_PER_KWH,
            ),
            "std_households_total": (float(saving[std_2013].mean()), None, None),
        }
        # The 2012 check is about the split only. The totals are plain means, and using less is milestone 3.
        called = "association" if checks[version]["rejects_at_5_percent"] else "estimate"
        split_parts = ("from_moving_use", "from_the_tariff")
        for name, (pence, low, high) in parts.items():
            rows.append(
                {
                    "labels": version,
                    "part": name,
                    "pence_per_day": pence,
                    "low_pence": low,
                    "high_pence": high,
                    "pounds_per_year": pence * 365 / 100,
                    "low_pounds": None if low is None else low * 365 / 100,
                    "high_pounds": None if high is None else high * 365 / 100,
                    "called": called if name in split_parts else None,
                    "households_std": model["households_std"],
                    "households_tou": model["households_tou"],
                }
            )
    return rows


def yearly_bills(days: pd.DataFrame, version: str) -> pd.DataFrame:
    """One row per household: 2013 cost both ways and the saving, scaled to a full year, in pounds."""
    totals = days.groupby(["household_id", "tariff_group"])[
        ["readings", "kwh", f"high_kwh_{version}", f"low_kwh_{version}"]
    ].sum()
    pounds = costs(totals, version).mul(FULL_YEAR / totals["readings"] / 100, axis=0)
    return pounds.reset_index("tariff_group")


def describe(bills: pd.DataFrame) -> list[dict]:
    """Group totals of the yearly bills."""
    rows = []
    for group in GROUPS:
        part = bills[bills["tariff_group"] == group]
        if part.empty:
            continue
        row = {"group": group, "households": int(len(part))}
        for name in ("flat", "changing", "saving"):
            row[f"mean_{name}"] = float(part[name].mean())
            row[f"median_{name}"] = float(part[name].median())
        row["share_paying_less"] = float((part["saving"] > 0).mean())
        row |= {f"saving_p{q}": float(np.percentile(part["saving"], q)) for q in PERCENTILES}
        rows.append(row)
    return rows


def spread(bills: pd.DataFrame) -> pd.DataFrame:
    """Share of each group's households in each 5 pound step of yearly saving."""
    out = {"saving_from_pounds": SPREAD_EDGES[:-1]}
    for group in GROUPS:
        saving = bills.loc[bills["tariff_group"] == group, "saving"]
        counts = pd.cut(saving, SPREAD_EDGES, right=False).value_counts(sort=False)
        out[f"share_{group.lower()}"] = counts.to_numpy() / len(saving)
    return pd.DataFrame(out)


def _load(panel_dir: Path, first_year: int, last_year: int) -> pd.DataFrame:
    return load_days(panel_dir, [*KEYS, "kwh", "labelled", *BAND_COLUMNS], first_year, last_year)


def run_before(panel_dir: Path = PANEL_DIR, results_dir: Path = RESULTS_DIR) -> dict:
    # 2013 is read for reading counts only (the 90-day rule).
    counts = readings_by_year(load_days(panel_dir, KEYS, 2012, 2013))
    sample = eligible(counts)
    days = _load(panel_dir, 2012, 2012)
    table, summaries = before(days[days["household_id"].isin(sample)])
    summary = {"households": group_sizes(counts, sample), "by_labels": summaries}
    table.to_csv(results_dir / "m4_before_monthly.csv", index=False, lineterminator="\n")
    (results_dir / "m4_before_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return summary


def run_answer(panel_dir: Path = PANEL_DIR, results_dir: Path = RESULTS_DIR) -> dict:
    checks = json.loads((results_dir / "m4_before_summary.json").read_text())["by_labels"]
    usage = pd.read_csv(results_dir / "m3_usage_change.csv")
    using_less = usage[usage["outcome"] == "daily_kwh"].iloc[0].to_dict()

    days = _load(panel_dir, 2012, 2013)
    counts = readings_by_year(days[KEYS])
    sample = eligible(counts)
    split_rows = split(days[days["household_id"].isin(sample)], using_less, checks)

    year = days[days["day"].dt.year == 2013]
    samples = {
        "at_least_95_percent_of_2013": counts.index[counts[2013] >= YEARLY_MIN_READINGS],
        "milestone_3_households": sample,
    }
    yearly, spreads = [], None
    for version in VERSIONS:
        bills = yearly_bills(year, version)
        for name, households in samples.items():
            kept = bills[bills.index.isin(households)]
            yearly += [{"labels": version, "sample": name, **row} for row in describe(kept)]
            if version == "aligned" and name == "at_least_95_percent_of_2013":
                spreads = spread(kept)

    assert spreads is not None, "no aligned labels in VERSIONS"
    pd.DataFrame(split_rows).to_csv(results_dir / "m4_split.csv", index=False, lineterminator="\n")
    pd.DataFrame(yearly).to_csv(results_dir / "m4_yearly_bills.csv", index=False, lineterminator="\n")
    spreads.to_csv(results_dir / "m4_saving_spread.csv", index=False, lineterminator="\n")

    # A check against milestone 1: the average price per kWh with the labels as written, all households.
    cost = costs(year, "written").assign(kwh=year["kwh"], group=year["tariff_group"])
    totals = cost.groupby("group")[["changing", "kwh"]].sum()
    summary = {
        "split_households": group_sizes(counts, sample),
        "split_pounds_per_year": {
            row["part"]: row["pounds_per_year"] for row in split_rows if row["labels"] == "aligned"
        },
        "yearly": [
            row
            for row in yearly
            if row["labels"] == "aligned" and row["sample"] == "at_least_95_percent_of_2013"
        ],
        "average_pence_per_kwh_as_written": (totals["changing"] / totals["kwh"]).to_dict(),
    }
    (results_dir / "m4_bills_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(pd.DataFrame(split_rows).to_string(index=False))
    print(pd.DataFrame(yearly).to_string(index=False))
    print(json.dumps(summary, indent=2))
    return summary


def run_charts(results_dir: Path = RESULTS_DIR, figures_dir: Path = Path("/work/docs/figures")) -> None:
    rows = pd.read_csv(results_dir / "m4_split.csv")
    rows = rows[rows["labels"] == "aligned"].set_index("part")
    names = {
        "total": "Total saving",
        "from_moving_use": "From moving use",
        "from_the_tariff": "From the tariff",
        "from_using_less": "From using less",
    }
    values = [float(rows.loc[part, "pounds_per_year"]) for part in names]
    ends = []
    for part, value in zip(names, values, strict=True):
        low, high = rows.loc[part, "low_pounds"], rows.loc[part, "high_pounds"]
        ends.append((value, value) if pd.isna(low) else (float(low), float(high)))
    svg = bar_chart(
        list(names.values()),
        values,
        "Price-group households: what they saved in 2013",
        "Using less is extra, not part of the total",
        "Pounds a year per household",
        intervals=ends,
    )
    (figures_dir / "m4_split.svg").write_text(svg + "\n", encoding="utf-8")

    steps = pd.read_csv(results_dir / "m4_saving_spread.csv")
    labels = ["less" if np.isinf(v) else f"{v:g}" for v in steps["saving_from_pounds"]]
    svg = line_chart(
        labels,
        {
            "Price group": list(100 * steps["share_tou"]),
            "Flat group": list(100 * steps["share_std"]),
        },
        "How the yearly saving is spread",
        "Pounds saved in a year (start of each 5 pound step; below zero means paying more)",
        "Percent of households",
    )
    (figures_dir / "m4_saving_spread.svg").write_text(svg + "\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    steps = {"before": run_before, "answer": run_answer, "charts": run_charts}
    if len(argv) != 1 or argv[0] not in steps:
        raise SystemExit(f"usage: python -m smartmeters.bills [{'|'.join(steps)}]")
    steps[argv[0]]()


if __name__ == "__main__":
    main(sys.argv[1:])
