import pandas as pd
import pytest

from smartmeters.compare import naive_comparison
from smartmeters.export import build_tables, check_against_reference, main


@pytest.fixture
def profile():
    return pd.DataFrame(
        {
            "tariff_group": ["Std", "Std", "ToU", "ToU", "ToU"],
            "date": ["2013-01-05", "2013-01-05", "2013-01-05", "2013-01-06", "2013-01-06"],
            "half_hour": [0, 1, 0, 0, 1],
            "band": ["Normal", "High", "Normal", "Normal", "Low"],
            "readings": [10, 10, 4, 4, 2],
            "sum_kwh": [2.0, 3.0, 1.0, 2.0, 0.5],
            "month": [1, 1, 1, 1, 1],
        }
    )


def test_keys_are_unique(profile):
    tables = build_tables(profile)

    fact = tables["fact_group_halfhour"]
    assert not fact.duplicated(["tariff_group", "date_key", "half_hour"]).any()
    assert tables["dim_date"]["date_key"].is_unique
    assert tables["dim_half_hour"]["half_hour"].is_unique
    assert tables["dim_price_band"]["band"].is_unique


def test_every_fact_key_has_a_dimension_row(profile):
    tables = build_tables(profile)
    fact = tables["fact_group_halfhour"]

    assert set(fact["date_key"]) <= set(tables["dim_date"]["date_key"])
    assert set(fact["half_hour"]) <= set(tables["dim_half_hour"]["half_hour"])
    assert set(fact["band"]) <= set(tables["dim_price_band"]["band"])


def test_fact_totals_give_the_comparison_mean(profile):
    fact = build_tables(profile)["fact_group_halfhour"]

    cell = fact[(fact["tariff_group"] == "ToU") & (fact["band"] == "Normal")]
    expected = naive_comparison(profile).set_index(["tariff_group", "band"])
    # (1.0 + 2.0) / (4 + 4): total kWh over total readings, not an average of the two daily means.
    assert cell["sum_kwh"].sum() / cell["readings"].sum() == 0.375
    assert expected.loc[("ToU", "Normal"), "mean_kwh_per_half_hour"] == 0.375


def test_dimensions_read_as_a_calendar_and_a_clock(profile):
    tables = build_tables(profile)

    dates = tables["dim_date"].set_index("date")
    assert dates.loc["2013-01-05", "day_name"] == "Saturday"
    assert bool(dates.loc["2013-01-05", "is_weekend"]) is True
    clock = tables["dim_half_hour"].set_index("half_hour")["clock_time"]
    assert clock[0] == "00:00"
    assert clock[47] == "23:30"


def test_price_bands_carry_both_prices(profile):
    bands = build_tables(profile)["dim_price_band"].set_index("band")

    assert list(bands.index) == ["Low", "Normal", "High"]
    assert bands.loc["High", "tou_price_pence_per_kwh"] == 67.20
    assert bands.loc["High", "std_price_pence_per_kwh"] == 14.228


def test_fact_table_reproduces_the_python_comparison(profile):
    fact = build_tables(profile)["fact_group_halfhour"]
    reference = naive_comparison(profile).round({"mean_kwh_per_half_hour": 6})

    assert check_against_reference(fact, reference) <= 5e-7


def test_a_wrong_fact_table_is_refused(profile):
    reference = naive_comparison(profile).round({"mean_kwh_per_half_hour": 6})
    fact = build_tables(profile)["fact_group_halfhour"]

    wrong_sum = fact.assign(sum_kwh=fact["sum_kwh"] + 1.0)
    wrong_count = fact.assign(readings=fact["readings"] + 1)
    with pytest.raises(RuntimeError, match="differ from the Python comparison"):
        check_against_reference(wrong_sum, reference)
    with pytest.raises(RuntimeError, match="reading counts"):
        check_against_reference(wrong_count, reference)


def write_inputs(profile, tmp_path):
    profile_path = tmp_path / "profile.csv"
    profile.to_csv(profile_path, index=False)
    reference = naive_comparison(profile).round({"mean_kwh_per_half_hour": 6})
    return profile_path, reference


def test_main_writes_the_four_tables_and_a_copy_of_the_reference(profile, tmp_path):
    profile_path, reference = write_inputs(profile, tmp_path)
    reference_path = tmp_path / "reference.csv"
    reference.to_csv(reference_path, index=False)

    main(profile_path, reference_path, tmp_path / "out")

    written = sorted(path.name for path in (tmp_path / "out").glob("*.csv"))
    assert written == [
        "check_python_naive_comparison.csv",
        "dim_date.csv",
        "dim_half_hour.csv",
        "dim_price_band.csv",
        "fact_group_halfhour.csv",
    ]
    assert (tmp_path / "out" / "check_python_naive_comparison.csv").read_text() == reference_path.read_text()


def test_main_writes_nothing_when_the_check_fails(profile, tmp_path):
    profile_path, reference = write_inputs(profile, tmp_path)
    wrong_mean = reference.assign(mean_kwh_per_half_hour=reference["mean_kwh_per_half_hour"] + 0.01)
    bad_references = {"wrong_mean": wrong_mean, "missing_row": reference.iloc[1:]}

    for name, bad in bad_references.items():
        reference_path = tmp_path / f"{name}.csv"
        bad.to_csv(reference_path, index=False)
        with pytest.raises(RuntimeError):
            main(profile_path, reference_path, tmp_path / f"out_{name}")
        assert not (tmp_path / f"out_{name}").exists()
