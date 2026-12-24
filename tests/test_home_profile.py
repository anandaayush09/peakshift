from datetime import datetime

import pandas as pd
import pytest

from smartmeters.home_profile import build, reconcile
from smartmeters.panel import build_panel
from smartmeters.spark import get_spark


def bands_2013():
    """Normal everywhere, except High at 17:00 on 10 January."""
    stamps = pd.date_range("2013-01-01", "2013-12-31 23:30", freq="30min")
    bands = pd.DataFrame({"ts": stamps, "band": "Normal"})
    bands.loc[bands["ts"] == pd.Timestamp("2013-01-10 17:00"), "band"] = "High"
    return bands


def t(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm)


ROWS = [
    ("A", "Std", t(2012, 9, 30, 22, 0), 9.0),  # 22:30 London on 30 September: before the window
    ("A", "Std", t(2012, 9, 30, 23, 30), 1.0),  # 00:00 London on 1 October, in the September file
    ("A", "Std", t(2012, 10, 1, 16, 30), 2.0),  # summer time: 17:00 London, a Monday
    ("A", "Std", t(2012, 10, 1, 16, 30), 2.0),  # exact repeat
    ("A", "Std", t(2012, 10, 1, 18, 0), None),
    ("A", "Std", t(2012, 11, 3, 17, 30), 3.0),  # winter time: 17:00 London, a Saturday
    ("A", "Std", t(2013, 1, 1, 0, 0), 4.0),  # 23:30 on 31 December, in the January 2013 file
    ("A", "Std", t(2013, 1, 5, 17, 30), 100.0),  # 2013: must never reach an input
    ("A", "Std", t(2013, 1, 10, 17, 30), 2.0),  # High
    ("A", "Std", t(2013, 1, 11, 17, 30), 1.0),  # Normal, same clock time
    ("B", "ToU", t(2013, 1, 10, 17, 30), 0.5),
    ("B", "ToU", t(2013, 1, 11, 17, 30), 1.5),
    ("B", "ToU", t(2012, 10, 2, 10, 0), 0.2),
]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("home")
    spark = get_spark("test")
    frame = spark.createDataFrame(ROWS, "household_id string, tariff_group string, ts timestamp, kwh double")
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp / "readings"))
    build_panel(spark, tmp / "readings", bands_2013(), tmp / "panel")
    summary = build(spark, tmp / "readings", tmp / "panel", tmp / "home")
    return tmp, summary


def test_the_input_table_holds_only_the_window_in_london_time(built):
    tmp, summary = built
    profile = pd.read_parquet(tmp / "home" / "profile")
    a = profile[profile["household_id"] == "A"].set_index(["month", "weekend", "slot"]).sort_index()

    assert a["kwh"].to_dict() == {
        (10, False, 0): 1.0,
        (10, False, 34): 2.0,
        (11, True, 34): 3.0,
        (12, False, 47): 4.0,
    }
    assert a["readings"].sum() == 4
    assert summary["window_by_group"]["Std"] == {"households": 1, "readings": 4}


def test_the_months_add_up_to_milestone_3(built):
    tmp, summary = built
    monthly = pd.read_csv(tmp / "home" / "contrast_by_month.csv")
    row = monthly[
        (monthly["household_id"] == "B") & (monthly["version"] == "aligned") & (monthly["band"] == "High")
    ].iloc[0]

    assert (row["month"], row["weight"]) == (1, 1)
    assert row["weighted"] == pytest.approx(-1.0)
    assert row["usual_weighted"] == pytest.approx(1.5)
    assert summary["largest_gap_to_milestone_3_kwh"] < 1e-9

    saved = pd.read_csv(tmp / "panel" / "contrast.csv")
    saved.loc[0, "difference_kwh"] += 0.001
    with pytest.raises(RuntimeError, match="do not add up"):
        reconcile(monthly, saved)
