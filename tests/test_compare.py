import json
from datetime import datetime, timedelta

import openpyxl
import pandas as pd
import pytest

from smartmeters.compare import build_profile, check_month, main, naive_comparison
from smartmeters.export import main as export_main
from smartmeters.spark import get_spark
from smartmeters.tariffs import price_pence_per_kwh, read_bands


def write_tariffs(path, rows):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Sheet1"
    sheet.append(["TariffDateTime", "Tariff"])
    for row in rows:
        sheet.append(row)
    workbook.save(path)
    return path


@pytest.fixture
def tariffs_path(tmp_path):
    """Every half-hour of 2013. The first four are Normal, High, Low, Normal; the rest are Normal."""
    first_labels = ["Normal", "High", "Low", "Normal"]
    start = datetime(2013, 1, 1, 0, 0)
    rows = [
        (start + timedelta(minutes=30 * i), first_labels[i] if i < len(first_labels) else "Normal")
        for i in range(365 * 48)
    ]
    return write_tariffs(tmp_path / "tariffs.xlsx", rows)


@pytest.fixture
def bands(tariffs_path):
    return read_bands(tariffs_path)


def test_read_bands_rejects_a_gap(tmp_path):
    path = write_tariffs(
        tmp_path / "gap.xlsx", [(datetime(2013, 1, 1, 0, 0), "Normal"), (datetime(2013, 1, 1, 1, 0), "High")]
    )

    with pytest.raises(ValueError, match="gap"):
        read_bands(path)


def test_read_bands_rejects_a_table_that_stops_early(tmp_path):
    rows = [(datetime(2013, 1, 1, 0, 0) + timedelta(minutes=30 * i), "Normal") for i in range(3)]

    with pytest.raises(ValueError, match="must cover"):
        read_bands(write_tariffs(tmp_path / "short.xlsx", rows))


def test_read_bands_rejects_an_unknown_label(tmp_path):
    path = write_tariffs(tmp_path / "label.xlsx", [(datetime(2013, 1, 1, 0, 0), "Medium")])

    with pytest.raises(ValueError, match="unknown"):
        read_bands(path)


def test_prices():
    assert price_pence_per_kwh("ToU", "High") == 67.20
    assert price_pence_per_kwh("Std", "High") == 14.228
    assert price_pence_per_kwh("ToU", "Unmatched") is None


@pytest.fixture
def readings_dir(tmp_path):
    """January 2013 readings of three households, with one null, one repeated row and one reading
    at 00:15, which is not a half-hour in Tariffs.xlsx."""
    t = lambda hh, mm: datetime(2013, 1, 1, hh, mm)  # noqa: E731
    rows = [
        ("A", "Std", t(0, 0), 1.0),
        ("A", "Std", t(0, 30), 2.0),
        ("A", "Std", t(0, 30), 2.0),
        ("A", "Std", t(1, 0), None),
        ("B", "ToU", t(0, 0), 3.0),
        ("B", "ToU", t(0, 30), 5.0),
        ("B", "ToU", t(1, 0), 0.5),
        ("B", "ToU", t(1, 30), 1.5),
        ("C", "Std", t(0, 30), 4.0),
        ("C", "Std", t(0, 15), 7.0),
    ]
    spark = get_spark("test")
    frame = spark.createDataFrame(rows, "household_id string, tariff_group string, ts timestamp, kwh double")
    frame.selectExpr("*", "year(ts) AS year", "month(ts) AS month").write.partitionBy(
        "year", "month"
    ).parquet(str(tmp_path / "readings"))
    return tmp_path / "readings"


def test_profile_removes_nulls_and_repeats_and_keeps_unmatched_visible(readings_dir, bands):
    profile, stats = build_profile(get_spark("test"), readings_dir, bands, 2013)

    assert stats["rows_read"] == 10
    assert stats["null_kwh_removed"] == 1
    assert stats["exact_duplicates_removed"] == 1
    assert stats["readings_used"] == 8
    assert stats["readings_without_band"] == 1
    assert stats["households_with_readings"] == {"Std": 2, "ToU": 1}


def test_naive_comparison_matches_hand_calculation(readings_dir, bands):
    profile, _ = build_profile(get_spark("test"), readings_dir, bands, 2013)

    table = naive_comparison(profile).set_index(["tariff_group", "band"])

    # Std High: (2.0 + 4.0) / 2. ToU Normal: (3.0 + 1.5) / 2. Unmatched Std: the single 7.0.
    assert table.loc[("Std", "High"), "mean_kwh_per_half_hour"] == 3.0
    assert table.loc[("Std", "High"), "readings"] == 2
    assert table.loc[("Std", "Normal"), "mean_kwh_per_half_hour"] == 1.0
    assert table.loc[("ToU", "High"), "mean_kwh_per_half_hour"] == 5.0
    assert table.loc[("ToU", "Low"), "mean_kwh_per_half_hour"] == 0.5
    assert table.loc[("ToU", "Normal"), "mean_kwh_per_half_hour"] == 2.25
    assert table.loc[("Std", "Unmatched"), "mean_kwh_per_half_hour"] == 7.0
    assert table.loc[("ToU", "High"), "price_pence_per_kwh"] == 67.20


def test_pandas_check_agrees_with_spark_on_the_fixture(readings_dir, bands):
    profile, _ = build_profile(get_spark("test"), readings_dir, bands, 2013)

    result = check_month(readings_dir, bands, profile, 2013, 1)

    assert result["max_relative_sum_gap"] == 0.0


def test_main_writes_the_files_that_export_reads(readings_dir, tariffs_path, tmp_path):
    results_dir = tmp_path / "results"
    profile_path = tmp_path / "profile" / "profile.csv"

    main(readings_dir, tariffs_path, profile_path, results_dir, year=2013, check_month_number=1)

    comparison = pd.read_csv(results_dir / "m1_naive_comparison.csv")
    assert list(comparison.columns) == [
        "tariff_group",
        "band",
        "readings",
        "mean_kwh_per_half_hour",
        "price_pence_per_kwh",
    ]
    summary = json.loads((results_dir / "m1_naive_comparison_summary.json").read_text())
    assert summary["readings_used"] == 8
    assert summary["independent_check"]["month"] == "2013-01"
    # The next step in the README takes these two files, so it must accept what this one wrote.
    export_main(profile_path, results_dir / "m1_naive_comparison.csv", tmp_path / "bi")
    assert (tmp_path / "bi" / "fact_group_halfhour.csv").exists()


def test_pandas_check_fails_when_the_profile_is_wrong(readings_dir, bands):
    profile, _ = build_profile(get_spark("test"), readings_dir, bands, 2013)
    profile.loc[0, "sum_kwh"] += 1.0

    with pytest.raises(RuntimeError):
        check_month(readings_dir, bands, profile, 2013, 1)
