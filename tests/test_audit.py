import json
from datetime import datetime

import pytest

from smartmeters.audit import (
    audit_months,
    check_against_ingest,
    daily_coverage,
    household_table,
    long_gaps,
    main,
    odd_rows,
    summarize,
)
from smartmeters.spark import get_spark


def t(day, hh, mm, month=1):
    return datetime(2013, month, day, hh, mm)


@pytest.fixture
def readings_dir(tmp_path):
    """Three households with known problems.

    A (Std): a repeated row, a null, and a two-hour hole after 01:00.
    B (ToU in January, Std in February): a negative, a zero and a 30 kWh reading.
    C (Std): one reading at 00:15, off the half-hour grid.
    """
    rows = [
        ("A", "Std", t(1, 0, 0), 1.0),
        ("A", "Std", t(1, 0, 30), 2.0),
        ("A", "Std", t(1, 0, 30), 2.0),
        ("A", "Std", t(1, 1, 0), None),
        ("A", "Std", t(1, 3, 0), 1.5),
        ("B", "ToU", t(1, 0, 0), 3.0),
        ("B", "ToU", t(1, 0, 30), -1.0),
        ("B", "ToU", t(1, 1, 0), 0.0),
        ("B", "ToU", t(1, 1, 30), 30.0),
        ("B", "Std", t(1, 0, 0, month=2), 1.0),
        ("C", "Std", t(1, 0, 15), 7.0),
        ("C", "Std", t(1, 0, 30), 4.0),
    ]
    frame = get_spark("test").createDataFrame(
        rows, "household_id string, tariff_group string, ts timestamp, kwh double"
    )
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp_path / "readings"))
    return tmp_path / "readings"


@pytest.fixture
def audited(readings_dir):
    households, groups, slots = audit_months(get_spark("test"), readings_dir)
    _, odd_total = odd_rows(get_spark("test"), readings_dir)
    return households, groups, slots, odd_total


def test_summary_counts_every_planted_problem(audited):
    summary = summarize(*audited)

    assert summary["rows"] == 12
    assert summary["households"] == 3
    assert summary["months"] == 2
    assert summary["null_kwh_rows"] == 1
    assert summary["repeated_key_rows"] == 1
    assert summary["off_grid_rows"] == 1
    assert summary["off_grid_or_null_rows"] == 2
    assert summary["negative_rows"] == 1
    assert summary["zero_rows"] == 1
    assert summary["kwh_max_by_group"] == {"Std": 7.0, "ToU": 30.0}
    assert summary["households_whose_group_changes"] == 1


def test_readings_over_each_threshold_are_counted_by_group(audited):
    over = summarize(*audited)["rows_over_threshold_by_group"]

    assert over["Std"] == {"5": 1, "10": 0, "11.5": 0, "20": 0}
    assert over["ToU"] == {"5": 1, "10": 1, "11.5": 1, "20": 1}


def test_gaps_and_missing_half_hours_are_found_per_household(audited):
    households = household_table(audited[0]).set_index("household_id")

    # A runs from 00:00 to 03:00, which is 7 half-hours; it has 4 distinct timestamps.
    assert households.loc["A", "expected_ts"] == 7
    assert households.loc["A", "missing_ts"] == 3
    assert households.loc["A", "max_gap_minutes_in_month"] == 120
    assert households.loc["C", "max_gap_minutes_in_month"] == 15
    assert households.loc["B", "groups_seen"] == 2
    assert households.loc["A", "groups_seen"] == 1
    # C's stamp at 00:15 is off the grid: the span starts at 00:30, not before it.
    assert households.loc["C", "expected_ts"] == 1
    assert households.loc["C", "missing_ts"] == 0


def test_a_household_with_nothing_on_the_grid_has_no_missing_share(tmp_path):
    frame = get_spark("test").createDataFrame(
        [("D", "Std", t(1, 0, 15), None), ("E", "Std", t(1, 0, 30), 1.0)],
        "household_id string, tariff_group string, ts timestamp, kwh double",
    )
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp_path / "readings"))
    households, _, _ = audit_months(get_spark("test"), tmp_path / "readings")

    share = household_table(households).set_index("household_id")["missing_share"]

    assert share.isna().loc["D"]
    assert share.loc["E"] == 0


def test_gaps_over_a_limit_are_counted(audited):
    summary = summarize(*audited)

    assert summary["households_with_a_gap_within_a_month"] == {
        "over_1_hour": 1,
        "over_1_day": 0,
        "over_7_days": 0,
    }


def test_the_slot_table_has_one_slot_per_half_hour_present(audited):
    summary = summarize(*audited)

    # Slots used: 00:00, 00:30 (the 00:15 reading falls in slot 0), 01:00, 01:30 and 03:00.
    assert summary["slots_found"] == 5
    assert summary["rows_per_slot_max"] == 4


def test_year_coverage_counts_households_that_have_most_of_the_year(audited):
    coverage = summarize(*audited)["coverage_by_year"]

    assert coverage["2012"] == {}
    assert coverage["2013"]["Std"]["households_with_a_reading"] == 2
    assert coverage["2013"]["Std"]["at_least_90_percent_of_half_hours"] == 0


def test_odd_rows_lists_the_off_grid_and_the_null_without_the_household(readings_dir):
    odd, total = odd_rows(get_spark("test"), readings_dir)

    assert total == 2
    assert set(odd["reason"]) == {"off grid", "no kwh"}
    assert "household_id" not in odd.columns


def test_the_ingest_check_passes_when_counts_agree_and_fails_when_they_do_not(audited):
    summary = summarize(*audited)
    ingest = {"csv_rows": 12, "kwh_null_literal": 1, "key_duplicates": 1}

    check_against_ingest(summary, ingest)
    with pytest.raises(RuntimeError, match="rows"):
        check_against_ingest(summary, {**ingest, "csv_rows": 13})


def test_main_writes_the_summary_and_keeps_household_rows_out_of_results(readings_dir, tmp_path):
    ingest_path = tmp_path / "ingest.json"
    ingest_path.write_text(json.dumps({"csv_rows": 12, "kwh_null_literal": 1, "key_duplicates": 1}))

    main(readings_dir, ingest_path, tmp_path / "results", tmp_path / "scratch")

    results = tmp_path / "results"
    assert json.loads((results / "m2_audit_summary.json").read_text())["rows"] == 12
    assert "household_id" not in (results / "m2_audit_by_month_group.csv").read_text().splitlines()[0]
    assert "household_id" not in (results / "m2_audit_odd_rows.csv").read_text().splitlines()[0]
    assert "household_id" in (tmp_path / "scratch" / "household_audit.csv").read_text().splitlines()[0]


def test_daily_coverage_counts_rows_and_households_per_date_and_group(readings_dir):
    daily = daily_coverage(get_spark("test"), readings_dir)

    jan = daily[(daily["date"].astype(str) == "2013-01-01") & (daily["tariff_group"] == "Std")].iloc[0]
    assert (jan["rows"], jan["households"]) == (7, 2)  # A has 5 rows, C has 2
    assert daily["rows"].sum() == 12


def test_high_readings_counts_households_and_dates_without_listing_them(readings_dir):
    from smartmeters.audit import high_readings  # noqa: PLC0415

    high = high_readings(get_spark("test"), readings_dir, limit=5.0)

    # Only B's 30 kWh (ToU) and C's 7 kWh (Std) are above 5.
    assert high["by_group"] == {
        "ToU": {"readings": 1, "households": 1, "dates": 1},
        "Std": {"readings": 1, "households": 1, "dates": 1},
    }
    assert high["most_readings_from_one_household"] == 1


def test_long_gaps_are_counted_with_their_start_and_whole_day_pattern(tmp_path):
    rows = [
        ("X", "Std", datetime(2013, 1, 1, 0, 0), 1.0),
        ("X", "Std", datetime(2013, 1, 2, 0, 30), 1.0),  # 1,470 minutes after 00:00: one whole day missing
        (
            "X",
            "Std",
            datetime(2013, 1, 5, 12, 0),
            1.0,
        ),  # 5,010 minutes after 00:30: not a whole number of days
        ("Y", "Std", datetime(2013, 1, 1, 0, 0), 1.0),
        ("Y", "Std", datetime(2013, 1, 1, 6, 0), 1.0),  # 360 minutes: too short to count
    ]
    frame = get_spark("test").createDataFrame(
        rows, "household_id string, tariff_group string, ts timestamp, kwh double"
    )
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp_path / "gaps"))

    gaps = long_gaps(get_spark("test"), tmp_path / "gaps").iloc[0]

    assert (gaps["long_gaps"], gaps["households"]) == (2, 1)
    assert (gaps["starts_at_midnight"], gaps["whole_days"]) == (1, 1)
    assert gaps["longest_minutes"] == 5010
