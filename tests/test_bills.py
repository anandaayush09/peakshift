import json
from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pytest

from smartmeters.bills import (
    before,
    costs,
    describe,
    run_answer,
    run_before,
    run_charts,
    split,
    spread,
    yearly_bills,
)
from smartmeters.panel import VERSIONS


def household_days(moved=0.0, households=30, tou=12):
    """Made-up 2012 and 2013: every day 10 kWh, 2 in High and 3 in Low, under every alignment.

    In 2013 the ToU households move `moved` kWh a day from High to Normal.
    """
    dates = pd.date_range("2012-01-01", "2013-12-31", freq="D")
    rng = np.random.default_rng(5)
    days = pd.DataFrame(
        {
            "household_id": np.repeat([f"H{i:03d}" for i in range(households)], len(dates)),
            "tariff_group": np.repeat(["ToU"] * tou + ["Std"] * (households - tou), len(dates)),
            "day": np.tile(dates, households),
            "readings": 48,
            "labelled": 48,
            "kwh": 10.0,
        }
    )
    hit = (days["tariff_group"] == "ToU") & (days["day"].dt.year == 2013)
    wobble = rng.normal(0, 0.05, len(days))
    for version in VERSIONS:
        days[f"high_kwh_{version}"] = 2.0 + wobble - moved * hit
        days[f"low_kwh_{version}"] = 3.0
    return days


NOT_REJECTED = {version: {"rejects_at_5_percent": False} for version in VERSIONS}


def test_one_day_priced_by_hand():
    day = pd.DataFrame({"kwh": [10.0], "high_kwh_aligned": [2.0], "low_kwh_aligned": [3.0]})

    row = costs(day, "aligned").iloc[0]

    assert row["flat"] == pytest.approx(142.28)
    assert row["changing"] == pytest.approx(2 * 67.20 + 3 * 3.99 + 5 * 11.76)
    assert row["saving"] == pytest.approx(142.28 - 205.17)


def test_the_split_gives_back_what_was_moved_and_adds_up():
    using_less = {"estimate": -0.2, "low": -0.3, "high": -0.1}

    rows = split(household_days(moved=1.0), using_less, NOT_REJECTED)

    aligned = {r["part"]: r for r in rows if r["labels"] == "aligned"}
    # Moving 1 kWh from High to Normal saves the difference of the two prices.
    assert aligned["from_moving_use"]["pence_per_day"] == pytest.approx(67.20 - 11.76, abs=1)
    total = aligned["total"]["pence_per_day"]
    assert aligned["from_moving_use"]["pence_per_day"] + aligned["from_the_tariff"][
        "pence_per_day"
    ] == pytest.approx(total)
    less = aligned["from_using_less"]
    assert less["low_pence"] < less["pence_per_day"] < less["high_pence"]
    assert less["pence_per_day"] == pytest.approx(0.2 * 14.228)
    assert aligned["total"]["households_tou"] == 12


def test_no_movement_means_nothing_from_moving_use():
    rows = split(household_days(), {"estimate": 0.0, "low": 0.0, "high": 0.0}, NOT_REJECTED)

    moving = next(r for r in rows if r["part"] == "from_moving_use")
    assert moving["low_pence"] < 0 < moving["high_pence"]


def test_before_check_is_run_for_every_alignment():
    days = household_days()
    days = days[days["day"].dt.year == 2012]

    table, summaries = before(days)

    assert set(summaries) == set(VERSIONS)
    assert len(table) == 12 * len(VERSIONS)
    assert summaries["aligned"]["outcome"] == "saving in pence per day"


def test_yearly_bill_scales_a_short_year_and_counts_who_pays_less():
    days = household_days(households=2, tou=1)
    days = days[days["day"].dt.year == 2013]
    short = days[~((days["household_id"] == "H000") & (days["day"].dt.month == 12))]

    whole, part = yearly_bills(days, "aligned"), yearly_bills(short, "aligned")

    assert whole.loc["H000", "flat"] == pytest.approx(10 * 14.228 * 365 / 100)
    assert part.loc["H000", "flat"] == pytest.approx(whole.loc["H000", "flat"])
    by_group = {row["group"]: row for row in describe(whole)}
    assert by_group["ToU"]["share_paying_less"] == 0.0  # 2 kWh a day in High costs more than it saves
    assert spread(whole)["share_tou"].sum() == pytest.approx(1.0)


def test_charts_are_well_formed(tmp_path):
    pd.DataFrame(
        {
            "labels": "aligned",
            "part": ["total", "from_moving_use", "from_the_tariff", "from_using_less"],
            "pounds_per_year": [13.0, 6.0, 7.0, 12.0],
            "low_pounds": [None, 4.0, None, 5.0],
            "high_pounds": [None, 8.0, None, 19.0],
        }
    ).to_csv(tmp_path / "m4_split.csv", index=False)
    pd.DataFrame(
        {"saving_from_pounds": [-np.inf, -5, 0], "share_std": [0.1, 0.5, 0.4], "share_tou": [0, 0.2, 0.8]}
    ).to_csv(tmp_path / "m4_saving_spread.csv", index=False)

    run_charts(tmp_path, tmp_path)

    ElementTree.parse(tmp_path / "m4_split.svg")
    ElementTree.parse(tmp_path / "m4_saving_spread.svg")


def test_both_steps_run_from_the_day_table_and_keep_part_years_out(tmp_path):
    days = household_days(moved=1.0)
    # H001 (ToU) has nine months of 2013: enough for the split, not for a yearly bill.
    days = days[~((days["household_id"] == "H001") & (days["day"] > "2013-09-30"))]
    (tmp_path / "days").mkdir()
    days.assign(day=days["day"].dt.date).to_parquet(tmp_path / "days" / "part.parquet", index=False)
    pd.DataFrame({"outcome": ["daily_kwh"], "estimate": [-0.2], "low": [-0.3], "high": [-0.1]}).to_csv(
        tmp_path / "m3_usage_change.csv", index=False
    )

    run_before(tmp_path, tmp_path)
    summary = run_answer(tmp_path, tmp_path)

    assert summary["split_households"] == {"Std": 18, "ToU": 12}
    yearly = {row["group"]: row["households"] for row in summary["yearly"]}
    assert yearly == {"Std": 18, "ToU": 11}
    rows = pd.read_csv(tmp_path / "m4_split.csv")
    assert rows[rows["called"].notna()]["part"].unique().tolist() == ["from_moving_use", "from_the_tariff"]
    assert json.loads((tmp_path / "m4_before_summary.json").read_text())["households"]["ToU"] == 12
