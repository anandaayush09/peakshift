from datetime import date, datetime

import pandas as pd
import pytest

from smartmeters.panel import build_panel, combine_contrast, label_lookup, summarize
from smartmeters.spark import get_spark


def bands_2013():
    """Normal everywhere, except High 17:00 and Low 02:00 on 10 January and High 12:00 on 1 April."""
    stamps = pd.date_range("2013-01-01", "2013-12-31 23:30", freq="30min")
    bands = pd.DataFrame({"ts": stamps, "band": "Normal"})
    for stamp, band in (
        ("2013-01-10 17:00", "High"),
        ("2013-01-10 02:00", "Low"),
        ("2013-04-01 12:00", "High"),
    ):
        bands.loc[bands["ts"] == pd.Timestamp(stamp), "band"] = band
    return bands


def t(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm)


ROWS = [
    # Winter: London time is UTC, so the label half-hour is the stamp minus 30 minutes.
    ("A", "Std", t(2013, 1, 10, 17, 30), 2.0),  # label 17:00, High
    ("A", "Std", t(2013, 1, 10, 17, 30), 2.0),  # exact repeat
    ("A", "Std", t(2013, 1, 10, 2, 30), 0.5),  # label 02:00, Low
    ("A", "Std", t(2013, 1, 11, 17, 30), 1.0),  # label 17:00, Normal
    ("A", "Std", t(2013, 1, 11, 2, 30), 0.25),  # label 02:00, Normal
    ("A", "Std", t(2013, 1, 10, 3, 0), None),
    ("A", "Std", t(2013, 1, 11, 0, 0), 0.1),  # belongs to 10 January
    # Summer: London is UTC+1, so 11:30 UTC is local 12:30 and label 12:00.
    ("B", "ToU", t(2013, 4, 1, 11, 30), 4.0),
    # Year edges.
    ("B", "ToU", t(2013, 1, 1, 0, 0), 9.0),  # belongs to 31 December 2012
    ("B", "ToU", t(2014, 1, 1, 0, 0), 8.0),  # belongs to 31 December 2013
    ("B", "ToU", t(2012, 1, 1, 0, 0), 7.0),  # belongs to 2011: dropped
    # One day in two month files.
    ("C", "Std", t(2013, 1, 31, 23, 30), 1.0),
    ("C", "Std", t(2013, 2, 1, 0, 0), 2.0),
    # Clocks forward on 31 March: from then on 23:00 UTC is already midnight in London.
    ("C", "Std", t(2013, 3, 31, 23, 0), 0.4),
    ("C", "Std", t(2013, 3, 31, 23, 30), 0.6),
    # The night before clocks go back on 27 October, still an hour ahead of UTC.
    ("C", "Std", t(2013, 10, 26, 23, 0), 0.7),
    ("C", "Std", t(2013, 10, 26, 23, 30), 0.8),
    # 2012 copy: 12 January 2012 takes the labels of 10 January 2013.
    ("B", "ToU", t(2012, 1, 12, 17, 30), 3.0),
]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("panel")
    spark = get_spark("test")
    frame = spark.createDataFrame(ROWS, "household_id string, tariff_group string, ts timestamp, kwh double")
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp / "readings"))
    contrast = build_panel(spark, tmp / "readings", bands_2013(), tmp / "scratch")
    days = spark.read.parquet(str(tmp / "scratch" / "days")).toPandas()
    days["day"] = pd.to_datetime(days["day"]).dt.date
    return tmp, days.set_index(["household_id", "day"]).sort_index(), contrast


def test_labels_are_copied_364_days_back_and_two_days_of_2012_have_none():
    lookup = label_lookup(bands_2013()).set_index("ts")["band"]

    assert lookup[pd.Timestamp("2012-01-12 17:00")] == "High"
    assert pd.Timestamp("2012-01-01 12:00") not in lookup.index
    assert pd.Timestamp("2012-01-03 00:00") in lookup.index
    assert lookup.index.is_unique


def test_a_day_is_london_time_minus_half_an_hour(built):
    _, days, _ = built

    # Two High-or-Low readings, two repeats and nulls removed, plus the 00:00 stamp of the next morning.
    assert days.loc[("A", date(2013, 1, 10)), "readings"] == 3
    assert days.loc[("A", date(2013, 1, 10)), "kwh"] == pytest.approx(2.6)
    assert days.loc[("B", date(2012, 12, 31)), "kwh"] == 9.0
    assert days.loc[("B", date(2013, 12, 31)), "kwh"] == 8.0
    assert ("B", date(2011, 12, 31)) not in days.index


def test_a_day_split_across_two_month_files_is_added_up(built):
    _, days, _ = built

    assert days.loc[("C", date(2013, 1, 31)), "readings"] == 2
    assert days.loc[("C", date(2013, 1, 31)), "kwh"] == 3.0


def test_days_around_the_clock_changes_follow_london_time(built):
    _, days, _ = built

    assert days.loc[("C", date(2013, 3, 31)), "kwh"] == 0.4
    assert days.loc[("C", date(2013, 4, 1)), "kwh"] == 0.6
    assert days.loc[("C", date(2013, 10, 26)), "kwh"] == 0.7
    assert days.loc[("C", date(2013, 10, 27)), "kwh"] == 0.8


def test_each_version_labels_its_own_half_hour(built):
    _, days, _ = built
    winter = days.loc[("A", date(2013, 1, 10))]

    assert (winter["high_n_aligned"], winter["low_n_aligned"]) == (1, 1)
    assert winter["high_kwh_aligned"] == 2.0
    assert winter["high_n_written"] == 0  # stamp 17:30 is Normal as written
    assert winter["high_n_later"] == 0 and winter["high_n_earlier"] == 0
    summer = days.loc[("B", date(2013, 4, 1))]
    assert summer["high_n_aligned"] == 1
    assert summer["high_n_later"] == 0


def test_2012_gets_the_copied_label(built):
    _, days, _ = built

    assert days.loc[("B", date(2012, 1, 12)), "high_kwh_aligned"] == 3.0


def test_contrast_compares_the_same_clock_time(built):
    _, _, contrast = built
    a = contrast[(contrast["household_id"] == "A") & (contrast["version"] == "aligned")].set_index("band")

    assert a.loc["High", "difference_kwh"] == pytest.approx(1.0)  # 2.0 against 1.0 at 17:00
    assert a.loc["Low", "difference_kwh"] == pytest.approx(0.25)  # 0.5 against 0.25 at 02:00


def test_combine_weights_months_by_their_readings():
    monthly = pd.DataFrame(
        {
            "version": ["aligned"] * 2,
            "band": ["High"] * 2,
            "household_id": ["A"] * 2,
            "tariff_group": ["ToU"] * 2,
            "weighted": [1.0, 9.0],
            "usual_weighted": [0.5, 3.5],
            "weight": [1, 3],
        }
    )

    total = combine_contrast(monthly).iloc[0]

    assert total["difference_kwh"] == pytest.approx(2.5)
    assert total["usual_kwh"] == pytest.approx(1.0)


def test_summary_reconciles_with_milestone_1_or_raises(built):
    tmp, _, _ = built
    spark = get_spark("test")
    # Cleaned readings stamped in 2013: A has 5 after the repeat and null, B has 2 (4.0 and 9.0), C has 6.
    m1 = 13

    summary = summarize(spark, tmp / "readings", tmp / "scratch", m1)

    assert summary["by_year"]["2013"]["readings"] == 13
    assert summary["stamped_midnight_1_jan_2013"] == 1 and summary["stamped_midnight_1_jan_2014"] == 1
    with pytest.raises(RuntimeError, match="do not match"):
        summarize(spark, tmp / "readings", tmp / "scratch", m1 + 1)
