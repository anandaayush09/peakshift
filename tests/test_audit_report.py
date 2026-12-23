import json
import xml.etree.ElementTree as ET

import pandas as pd

from smartmeters.audit_report import (
    clock_chart,
    daily_households_chart,
    high_end_chart,
    household_summary,
    households_by_month_chart,
    main,
    missing_share_chart,
)

NS = "{http://www.w3.org/2000/svg}"


def clock_table():
    rows = []
    for season in ("winter", "summer"):
        for shift in range(-2, 3):
            rows.append(
                {
                    "season": season,
                    "shift_half_hours": shift,
                    "high_gap_to_shift0": 0.01 * shift,
                    "high_gap_ci_low": 0.01 * shift - 0.005,
                    "high_gap_ci_high": 0.01 * shift + 0.005,
                    "low_gap_to_shift0": -0.01 * shift,
                    "low_gap_ci_low": -0.01 * shift - 0.005,
                    "low_gap_ci_high": -0.01 * shift + 0.005,
                }
            )
    return pd.DataFrame(rows)


def by_month_table():
    rows = []
    for year, month in ((2013, 1), (2013, 2), (2013, 3)):
        for group, base in (("Std", 4000), ("ToU", 1000)):
            rows.append(
                {
                    "year": year,
                    "month": month,
                    "tariff_group": group,
                    "households": base + month,
                    "p99_9": 3.0,
                    "kwh_max": 7.0 if group == "Std" else 5.0,
                }
            )
    return pd.DataFrame(rows)


def households_table():
    return pd.DataFrame(
        {
            "household_id": list("ABCDE"),
            "rows": [100, 100, 100, 100, 1],
            "zero": [0, 5, 60, 0, 0],
            "missing_share": [0.0, 0.0004, 0.02, 0.2, 0.0],
        }
    )


def test_every_chart_is_valid_svg():
    daily = pd.DataFrame(
        {
            "date": ["2013-01-01", "2013-01-01", "2013-01-02", "2013-01-02"],
            "tariff_group": ["Std", "ToU", "Std", "ToU"],
            "households": [10, 3, 11, 3],
        }
    )
    charts = [
        clock_chart(clock_table(), "winter"),
        households_by_month_chart(by_month_table()),
        daily_households_chart(daily),
        missing_share_chart(households_table()),
        high_end_chart(by_month_table()),
    ]

    for svg in charts:
        assert ET.fromstring(svg).tag == f"{NS}svg"


def test_the_clock_chart_draws_one_line_and_one_band_per_kind():
    root = ET.fromstring(clock_chart(clock_table(), "summer"))

    assert len(root.findall(f"{NS}polyline")) == 2
    assert len(root.findall(f"{NS}polygon")) == 2


def test_missing_share_chart_puts_each_household_in_the_right_bin():
    root = ET.fromstring(missing_share_chart(households_table()))
    bars = [r for r in root.iter(f"{NS}rect") if r.get("fill") == "#0072B2"]
    heights = [float(b.get("height")) for b in bars]

    # Bins: <0.1% has A, B and E (3); 0.1-0.5% none; 0.5-1% none; 1-5% has C; 5-10% none; >10% has D.
    assert len(bars) == 6
    assert heights[0] > heights[3] == heights[5] > 0
    assert heights[1] == heights[2] == heights[4] == 0


def test_household_summary_counts_zero_heavy_households():
    summary = household_summary(households_table())

    assert summary["households_with_zero_share_over"] == {"0.05": 1, "0.1": 1, "0.5": 1}
    assert summary["households_with_no_zero"] == 3
    assert summary["households_with_one_reading_only"] == 1


def test_main_writes_six_charts_and_the_summary(tmp_path):
    results, scratch, figures = tmp_path / "results", tmp_path / "scratch", tmp_path / "figures"
    results.mkdir()
    scratch.mkdir()
    clock_table().to_csv(results / "m2_clock_test.csv", index=False)
    by_month_table().to_csv(results / "m2_audit_by_month_group.csv", index=False)
    pd.DataFrame({"date": ["2013-01-01"] * 2, "tariff_group": ["Std", "ToU"], "households": [10, 3]}).to_csv(
        results / "m2_audit_daily.csv", index=False
    )
    households_table().to_csv(scratch / "household_audit.csv", index=False)

    main(results, scratch, figures)

    assert len(list(figures.glob("*.svg"))) == 6
    assert json.loads((results / "m2_audit_household_summary.json").read_text())["households"] == 5
