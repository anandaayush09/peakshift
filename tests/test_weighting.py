from datetime import datetime

import pandas as pd
import pytest

from smartmeters.spark import get_spark
from smartmeters.weighting import exclusion_counts, household_band_sums, weighting_table


def t(day, hh, mm=0, year=2013):
    return datetime(year, 1, day, hh, mm)


@pytest.fixture
def readings_dir(tmp_path):
    """A has 3 readings and B has 1, both Std in January 2013, plus one repeat and one null.

    C (ToU) has one reading in 2012 and one in 2013.
    """
    rows = [
        ("A", "Std", t(1, 0), 1.0),
        ("A", "Std", t(1, 0, 30), 1.0),
        ("A", "Std", t(1, 1), 1.0),
        ("A", "Std", t(1, 1), 1.0),
        ("A", "Std", t(1, 1, 30), None),
        ("B", "Std", t(1, 0), 4.0),
        ("C", "ToU", t(1, 0), 2.0),
        ("C", "ToU", t(1, 0, year=2012), 5.0),
    ]
    frame = get_spark("test").createDataFrame(
        rows, "household_id string, tariff_group string, ts timestamp, kwh double"
    )
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp_path / "readings"))
    return tmp_path / "readings"


@pytest.fixture
def bands():
    stamps = pd.date_range("2013-01-01", periods=48, freq="30min")
    return pd.DataFrame({"ts": stamps, "band": ["Normal"] * 48})


def test_sums_drop_nulls_and_repeats(readings_dir, bands):
    sums = household_band_sums(get_spark("test"), readings_dir, bands, 2013).set_index("household_id")

    assert sums.loc["A", "readings"] == 3 and sums.loc["A", "sum_kwh"] == 3.0
    assert sums.loc["B", "readings"] == 1
    assert (sums["band"] == "Normal").all()


def test_the_two_weightings_differ_when_households_have_different_numbers_of_readings(readings_dir, bands):
    table = weighting_table(household_band_sums(get_spark("test"), readings_dir, bands, 2013))
    std = table[table["tariff_group"] == "Std"].iloc[0]

    # Readings: (1+1+1+4) / 4 = 1.75. Households: (1.0 + 4.0) / 2 = 2.5.
    assert std["reading_weighted_mean"] == pytest.approx(1.75)
    assert std["household_weighted_mean"] == pytest.approx(2.5)
    assert std["households"] == 2
    tou = table[table["tariff_group"] == "ToU"].iloc[0]
    assert tou["tou_over_std_reading_weighted_mean"] == pytest.approx(2.0 / 1.75)
    assert tou["tou_over_std_household_weighted_mean"] == pytest.approx(2.0 / 2.5)
    assert pd.isna(std["tou_over_std_reading_weighted_mean"])


def test_exclusion_counts_use_the_readings_minimum_in_each_year(readings_dir, bands):
    spark = get_spark("test")
    sums_2012 = household_band_sums(spark, readings_dir, bands, 2012)
    sums_2013 = household_band_sums(spark, readings_dir, bands, 2013)

    counts = exclusion_counts(sums_2012, sums_2013, minimum=2)

    assert counts["Std"]["households_in_data"] == 2
    assert counts["Std"]["any_reading_2012"] == 0
    assert counts["Std"]["enough_in_2013"] == 1  # A has 3 readings, B has 1
    assert counts["ToU"]["any_reading_2012"] == 1
    assert counts["ToU"]["enough_in_both"] == 0
    assert counts["Std"]["enough_in_2012_but_not_2013"] == 0
