from pathlib import Path

import pandas as pd
import pytest

from smartmeters.compare import naive_comparison
from smartmeters.export import build_tables, check_against_reference, main, report_tables

RESULTS = Path(__file__).resolve().parents[1] / "results"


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


def test_the_day_and_half_hour_are_london_time_at_the_start():
    stamps = [("2013-01-05", 0), ("2013-07-01", 0), ("2013-10-27", 2), ("2013-10-27", 4)]
    profile = pd.DataFrame(stamps, columns=["date", "half_hour"])
    profile = profile.assign(tariff_group="ToU", band="Normal", readings=1, sum_kwh=[0.1, 0.2, 0.3, 0.4])

    fact = build_tables(profile)["fact_group_halfhour"]

    got = fact.set_index(["date_key", "half_hour"])["sum_kwh"].to_dict()
    # Midnight UTC ends the half-hour from 23:30 in winter and from 00:30 the same day in summer.
    # On 27 October 01:30 happens twice, so the two readings share a half-hour.
    assert got == pytest.approx({(20130104, 47): 0.1, (20130701, 1): 0.2, (20131027, 3): 0.7})


def test_the_report_tables_say_what_the_results_say():
    tables = report_tables(RESULTS)

    top = tables["report_headline"].iloc[0]
    assert top["high_share_change"] == pytest.approx(-0.058, abs=0.001)
    assert top["low_share_change"] == pytest.approx(0.044, abs=0.001)
    assert top["saving_pounds"] == pytest.approx(13.4, abs=0.05)
    assert len(tables["report_saving_spread"]) == 28
    steps = tables["report_saving_spread"]["saving_step"]
    assert (steps.iloc[0], steps.iloc[1], steps.iloc[-1]) == ("<-50", "-50", "80+")
    assert tables["report_saving_spread"][["share_price", "share_flat"]].sum().tolist() == pytest.approx(
        [1.0, 1.0]
    )
    assert tables["report_saving_parts"]["pounds"].sum() == pytest.approx(top["saving_pounds"])
    assert tables["report_picking"]["share_found"].tolist() == pytest.approx(
        [0.2, 0.272, 0.322, 0.331, 0.602], abs=0.001
    )
    # The report calls the High and Low findings clear under every way of lining up the price labels.
    within = pd.read_csv(RESULTS / "m3_within_2013.csv")
    assert (within.loc[within["band"] == "High", "high"] < 0).all()
    assert (within.loc[within["band"] == "Low", "low"] > 0).all()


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


def test_main_writes_the_tables_and_a_copy_of_the_reference(profile, tmp_path):
    profile_path, reference = write_inputs(profile, tmp_path)
    reference_path = tmp_path / "reference.csv"
    reference.to_csv(reference_path, index=False)

    main(profile_path, reference_path, tmp_path / "out", RESULTS)

    written = sorted(path.name for path in (tmp_path / "out").glob("*.csv"))
    assert written == [
        "check_python_naive_comparison.csv",
        "dim_date.csv",
        "dim_half_hour.csv",
        "dim_price_band.csv",
        "fact_group_halfhour.csv",
        "report_cut_by_size.csv",
        "report_findings.csv",
        "report_headline.csv",
        "report_picking.csv",
        "report_price_response.csv",
        "report_saving_parts.csv",
        "report_saving_spread.csv",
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
