from datetime import date

import numpy as np
import openpyxl
import pandas as pd
import pytest

from smartmeters.clock import (
    SHIFTS,
    decide,
    main,
    monthly_view,
    morning_lag,
    ratio_series,
    season_mask,
    season_table,
)

START = pd.Timestamp("2013-01-01")
HALF = pd.Timedelta(30, unit="min")


def make_bands():
    """Every half-hour of 2013 in three-hour blocks. High on 17:00-20:00 every third day and on
    11:00-14:00 every fifth day, Low on 02:00-05:00 every fourth day, Normal otherwise."""
    stamps = pd.date_range(START, periods=365 * 48, freq="30min")
    band = ["Normal"] * len(stamps)
    for i, ts in enumerate(stamps):
        day = (ts - START).days
        if ts.hour in (17, 18, 19) and day % 3 == 0:
            band[i] = "High"
        elif ts.hour in (11, 12, 13) and day % 5 == 0:
            band[i] = "High"
        elif ts.hour in (2, 3, 4) and day % 4 == 0:
            band[i] = "Low"
    return pd.DataFrame({"ts": stamps, "band": band})


def make_profile(bands, summer_offset):
    """ToU uses 0.7 of Std in half-hours that are High on the clock the households really lived by,
    1.3 in Low ones. That clock is the file's clock moved by summer_offset half-hours in summer."""
    truth = bands.set_index("ts")["band"]
    rng = np.random.default_rng(1)
    rows = []
    for ts in bands["ts"]:
        in_summer = date(2013, 4, 1) <= ts.date() <= date(2013, 10, 26)
        # With readings in UTC and labels in London time, the label for a reading is two half-hours on.
        label = truth.get(ts + (summer_offset * HALF if in_summer else 0 * HALF), "Normal")
        std = 1.0 + 0.2 * np.sin(ts.hour / 24 * 2 * np.pi) + rng.normal(0, 0.01)
        factor = {"High": 0.7, "Low": 1.3}.get(label, 1.0)
        for group, mean in (("Std", std), ("ToU", std * factor)):
            rows.append((group, ts.date().isoformat(), ts.hour * 2 + ts.minute // 30, 10, mean * 10))
    return pd.DataFrame(rows, columns=["tariff_group", "date", "half_hour", "readings", "sum_kwh"])


@pytest.fixture(scope="module")
def bands():
    return make_bands()


def run(bands, summer_offset):
    ratio = ratio_series(make_profile(bands, summer_offset))
    tables = {
        season: season_table(ratio, bands, season, resamples=300, seed=0) for season in ("winter", "summer")
    }
    return tables, decide(tables)


def test_clocks_that_agree_are_reported_as_written(bands):
    tables, verdict = run(bands, summer_offset=0)

    assert verdict["verdict"] == "as_written"
    assert verdict["seasons"]["summer"]["best_high_shift"] == 0
    assert verdict["seasons"]["summer"]["best_low_shift"] == 0


def test_a_one_hour_summer_offset_is_found(bands):
    tables, verdict = run(bands, summer_offset=2)

    assert verdict["verdict"] == "summer_offset"
    assert verdict["summer_shift_half_hours"] == 2
    assert verdict["seasons"]["winter"]["best_high_shift"] == 0


def test_the_opposite_offset_is_found_with_its_sign(bands):
    _, verdict = run(bands, summer_offset=-2)

    assert verdict["verdict"] == "summer_offset"
    assert verdict["summer_shift_half_hours"] == -2


def test_no_response_to_the_labels_is_unresolved(bands):
    rng = np.random.default_rng(2)
    profile = make_profile(bands, 0)
    tou = profile["tariff_group"] == "ToU"
    profile.loc[tou, "sum_kwh"] = profile.loc[~tou, "sum_kwh"].to_numpy() * (
        1 + rng.normal(0, 0.01, tou.sum())
    )
    ratio = ratio_series(profile)
    tables = {
        season: season_table(ratio, bands, season, resamples=300, seed=0) for season in ("winter", "summer")
    }

    assert decide(tables)["verdict"] == "unresolved"


def test_the_two_clock_change_days_are_in_neither_season():
    days = pd.Series(
        [
            date(2013, 3, 30),
            date(2013, 3, 31),
            date(2013, 4, 1),
            date(2013, 10, 26),
            date(2013, 10, 27),
            date(2013, 10, 28),
        ]
    )

    assert list(season_mask(days, "summer")) == [False, False, True, True, False, False]
    assert list(season_mask(days, "winter")) == [True, False, False, False, False, True]


def test_the_gap_interval_excludes_zero_only_when_the_shift_is_really_better(bands):
    tables, _ = run(bands, summer_offset=2)
    summer = tables["summer"].set_index("shift_half_hours")

    assert summer.loc[2, "high_gap_ci_high"] < 0
    assert summer.loc[0, "high_gap_ci_low"] == 0 == summer.loc[0, "high_gap_ci_high"]
    assert set(summer.index) == set(SHIFTS)


def test_morning_lag_follows_the_readings_clock():
    def profile(summer_lead):
        rows = []
        for ts in pd.date_range(START, periods=365 * 48, freq="30min"):
            hour = ts.hour * 2 + ts.minute // 30
            if ts.month in (6, 7, 8):
                hour += summer_lead
            level = 0.3 + (0.9 if 14 <= hour <= 18 else 0.0) + 0.1 * np.sin(hour / 48 * 2 * np.pi)
            rows.append(("Std", ts.date().isoformat(), ts.hour * 2 + ts.minute // 30, 10, level * 10))
        return pd.DataFrame(rows, columns=["tariff_group", "date", "half_hour", "readings", "sum_kwh"])

    assert morning_lag(profile(0))["best_lag_half_hours"] == 0
    # Summer behaviour that happens two half-hours earlier on the readings clock.
    assert morning_lag(profile(2))["best_lag_half_hours"] == -2


def test_main_writes_the_table_and_the_verdict(bands, tmp_path):
    profile_path = tmp_path / "profile.csv"
    make_profile(bands, 0).to_csv(profile_path, index=False)
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.title = "Sheet1"
    sheet.append(["TariffDateTime", "Tariff"])
    for ts, band in zip(bands["ts"], bands["band"], strict=True):
        sheet.append([ts.to_pydatetime(), band])
    tariffs = tmp_path / "t.xlsx"
    workbook.save(tariffs)

    main(profile_path, tariffs, tmp_path / "out")

    table = pd.read_csv(tmp_path / "out" / "m2_clock_test.csv")
    assert set(table["season"]) == {"winter", "summer"}
    assert (tmp_path / "out" / "m2_clock_test.json").exists()
    assert (tmp_path / "out" / "m2_clock_by_month.csv").exists()


def test_the_monthly_view_follows_the_summer_offset(bands):
    ratio = ratio_series(make_profile(bands, summer_offset=2))

    view = monthly_view(ratio, bands).set_index("period")

    assert view.loc["2013-01", "best_shift_half_hours"] == 0
    assert view.loc["2013-07", "best_shift_half_hours"] == 2
    assert view.loc["2013-11", "best_shift_half_hours"] == 0
    assert view.loc["14 days before 27 October", "best_shift_half_hours"] == 2
    assert view.loc["14 days after 27 October", "best_shift_half_hours"] == 0
