import numpy as np
import pandas as pd
import pytest

from smartmeters.usage_change import eligible, group_sizes, pretrend, readings_by_year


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
