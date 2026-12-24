from xml.etree import ElementTree

import numpy as np
import pandas as pd
import pytest

from smartmeters.usage_change import (
    complete_days,
    disagrees,
    eligible,
    group_sizes,
    headline_runs,
    monthly_gap,
    plain_change,
    pretrend,
    readings_by_year,
    run_charts,
    within_2013,
)


def household_days(households=40, tou=15, start="2012-01-01", end="2012-12-31", bump_month=None):
    """A balanced made-up panel. The ToU households use 0.05 more in bump_month."""
    rng = np.random.default_rng(3)
    dates = pd.date_range(start, end, freq="D")
    days = pd.DataFrame(
        {
            "household_id": np.repeat([f"H{i:03d}" for i in range(households)], len(dates)),
            "tariff_group": np.repeat(["ToU"] * tou + ["Std"] * (households - tou), len(dates)),
            "day": np.tile(dates, households),
            "readings": 48,
        }
    )
    rate = 0.2 + rng.normal(0, 0.02, len(days))
    if bump_month:
        rate += 0.05 * ((days["tariff_group"] == "ToU") & (days["day"].dt.month == bump_month))
    days["kwh"] = rate * days["readings"]
    return days


def test_pretrend_finds_the_month_where_the_groups_part():
    table, summary = pretrend(household_days(bump_month=3))
    by_month = table.set_index("month")

    assert by_month.loc[3, "estimate"] == pytest.approx(0.05, abs=0.005)
    assert abs(by_month.loc[7, "estimate"]) < 0.005
    assert by_month.loc[12, "estimate"] == 0.0
    assert (by_month.loc[1, "households_tou"], by_month.loc[1, "households_std"]) == (15, 25)
    assert summary["rejects_at_5_percent"]


def test_pretrend_does_not_reject_when_the_groups_move_together():
    _, summary = pretrend(household_days())

    assert not summary["rejects_at_5_percent"]
    assert summary["joint_test"]["df"] == 11


def test_the_sample_needs_enough_readings_in_both_years():
    days = household_days(households=3, tou=1, start="2012-01-01", end="2013-12-31")
    # H001 has only 60 days in 2013.
    days = days[~((days["household_id"] == "H001") & (days["day"] > "2013-03-01"))]

    counts = readings_by_year(days)
    sample = eligible(counts)

    assert list(sample) == ["H000", "H002"]
    assert group_sizes(counts, sample) == {"Std": 1, "ToU": 1}
    assert list(eligible(counts, min_2013=0)) == ["H000", "H001", "H002"]


def test_a_household_in_two_groups_is_an_error():
    days = household_days(households=2, tou=1)
    days.loc[days.index[-1], "tariff_group"] = "ToU"

    with pytest.raises(ValueError, match="both tariff groups"):
        readings_by_year(days)


def two_years(effect=-0.02):
    """Made-up 2012 and 2013 where ToU use changes by `effect` kWh per half-hour in 2013."""
    days = household_days(start="2012-01-01", end="2013-12-31")
    hit = (days["tariff_group"] == "ToU") & (days["day"].dt.year == 2013)
    days.loc[hit, "kwh"] += effect * days.loc[hit, "readings"]
    return days


def test_every_run_of_the_headline_finds_the_planted_change():
    days = two_years()
    counts = readings_by_year(days)

    runs = {row["run"]: row for row in headline_runs(days, counts, pd.Index(["H000"]))}

    assert len(runs) == 6
    for row in runs.values():
        assert row["estimate"] == pytest.approx(-0.02, abs=0.002)
        assert row["estimate_percent"] == pytest.approx(-10, abs=1)
    assert runs["headline"]["households_tou"] == 15
    assert runs["without_mostly_zero_households"]["households_tou"] == 14
    assert plain_change(days)["difference"] == pytest.approx(-0.02, abs=0.002)


def test_monthly_gap_is_zero_at_december_2012_and_shows_the_change_after():
    table = monthly_gap(two_years()).set_index("month")

    assert len(table) == 24
    assert table.loc["2012-12", "estimate"] == 0.0
    assert table.loc["2013-06", "estimate"] == pytest.approx(-0.02, abs=0.006)


def test_complete_days_drop_short_days_and_clock_change_days():
    days = household_days(households=1, tou=1, start="2012-03-24", end="2012-03-26")
    days.loc[days.index[0], "readings"] = 47

    kept = complete_days(days)

    assert list(kept["day"].dt.day) == [26]


def test_the_same_season_check_disagrees_on_sign_or_interval():
    headline = {"estimate": -0.01}

    assert not disagrees(headline, {"estimate": -0.012, "low": -0.02, "high": -0.005})
    assert disagrees(headline, {"estimate": 0.001, "low": -0.02, "high": 0.02})
    assert disagrees(headline, {"estimate": -0.03, "low": -0.035, "high": -0.025})


def test_within_2013_is_the_gap_between_the_group_means():
    contrast = pd.DataFrame(
        {
            "version": "aligned",
            "band": "High",
            "household_id": ["A", "B", "C", "D"],
            "tariff_group": ["ToU", "ToU", "Std", "Std"],
            "difference_kwh": [-0.05, -0.03, 0.0, 0.02],
        }
    )

    row = within_2013(contrast, pd.Index(["A", "B", "C", "D"])).iloc[0]

    assert row["gap_kwh"] == pytest.approx(-0.05)
    assert row["low"] < row["gap_kwh"] < row["high"]
    assert (row["households_tou"], row["households_std"]) == (2, 2)


def test_charts_are_well_formed_and_draw_falls_below_zero(tmp_path):
    pd.DataFrame(
        {"month": ["2012-11", "2012-12"], "estimate": [0.01, 0.0], "low": [0.0, 0.0], "high": [0.02, 0.0]}
    ).to_csv(tmp_path / "m3_monthly_gap.csv", index=False)
    pd.DataFrame(
        {
            "outcome": ["high_share_points", "low_share_points", "daily_kwh"],
            "labels": ["aligned", "aligned", "none"],
            "estimate": [-0.3, 0.4, -0.2],
            "low": [-0.4, 0.3, -0.3],
            "high": [-0.2, 0.5, -0.1],
        }
    ).to_csv(tmp_path / "m3_usage_change.csv", index=False)

    run_charts(tmp_path, tmp_path)

    ElementTree.parse(tmp_path / "m3_monthly_gap.svg")
    bars = ElementTree.parse(tmp_path / "m3_share_change.svg").getroot()
    drawn = [e for e in bars.iter("{http://www.w3.org/2000/svg}rect") if e.get("fill") == "#0072B2"]
    assert len(drawn) == 2
    # The falling bar starts where the rising bar ends: at zero.
    fall, rise = drawn
    assert float(fall.get("y")) == pytest.approx(float(rise.get("y")) + float(rise.get("height")), abs=0.2)
    assert float(fall.get("height")) > 0
