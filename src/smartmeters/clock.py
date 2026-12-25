"""Do the readings and the High, Low and Normal labels use the same clock?

The decision rule is written in docs/analysis_plan.md ("Timestamp check") and was committed before this
code ran on the data. The test compares the ToU group with the Std group, which never saw the prices,
in half-hours that carry a label, after moving the labels by a few half-hours. The alignment where
ToU dips most in High half-hours and rises most in Low half-hours is the one the labels really use.
Only group totals go in: no household is read here.
"""

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from smartmeters.tariffs import read_bands

SHIFTS = list(range(-4, 5))
HALF_HOUR = pd.Timedelta(30, unit="min")
# UK clocks went forward on 31 March and back on 27 October 2013. Those two days are left out.
SUMMER = (date(2013, 4, 1), date(2013, 10, 26))
WINTER = ((date(2013, 1, 1), date(2013, 3, 30)), (date(2013, 10, 28), date(2013, 12, 31)))
RESAMPLES = 2000
# Morning window for the readings-only look, as half-hour numbers of the day: 05:00 up to 10:00.
MORNING = range(10, 20)
LAGS = list(range(-6, 7))


def ratio_series(profile: pd.DataFrame) -> pd.Series:
    """Mean kWh of ToU divided by mean kWh of Std for every half-hour that both groups have."""
    stamps = pd.to_datetime(profile["date"]) + pd.to_timedelta(profile["half_hour"] * 30, unit="min")
    totals = (
        profile.assign(ts=stamps)
        .groupby(["ts", "tariff_group"])[["readings", "sum_kwh"]]
        .sum()
        .unstack("tariff_group")
    )
    means = totals["sum_kwh"] / totals["readings"]
    return (means["ToU"] / means["Std"]).dropna()


def season_mask(days: pd.Series, season: str) -> np.ndarray:
    """True for the days of a season. `days` holds datetime.date values."""
    if season == "summer":
        return ((days >= SUMMER[0]) & (days <= SUMMER[1])).to_numpy()
    first, second = WINTER
    return (
        ((days >= first[0]) & (days <= first[1])) | ((days >= second[0]) & (days <= second[1]))
    ).to_numpy()


def shifted_labels(ratio: pd.Series, bands: pd.DataFrame, shift: int) -> np.ndarray:
    """The label the file has at t + shift half-hours, for every t in the ratio series."""
    labels = bands.set_index("ts")["band"]
    return labels.reindex(ratio.index + shift * HALF_HOUR).to_numpy()


def per_day_sums(ratio: pd.Series, labels: np.ndarray, label: str, days: np.ndarray) -> tuple:
    """Sum of the ratio and the number of half-hours with `label`, for each day in `days`."""
    hit = labels == label
    frame = pd.DataFrame({"day": ratio.index.date, "r": ratio.to_numpy(), "hit": hit})
    frame = frame[frame["hit"]].groupby("day")["r"].agg(["sum", "count"])
    sums = frame["sum"].reindex(days).fillna(0.0).to_numpy()
    counts = frame["count"].reindex(days).fillna(0).to_numpy()
    return sums, counts


def season_table(
    ratio: pd.Series, bands: pd.DataFrame, season: str, resamples: int, seed: int
) -> pd.DataFrame:
    """For each shift: mean ratio over High and Low half-hours, and the gap to shift 0 with a 95% interval.

    The interval comes from resampling whole days with replacement.
    """
    in_season = season_mask(pd.Series(ratio.index.date), season)
    ratio = ratio[in_season]
    days = np.array(sorted(set(ratio.index.date)))
    weights = np.random.default_rng(seed).multinomial(len(days), np.full(len(days), 1 / len(days)), resamples)
    rows, rows_sums, rows_counts = {}, {}, {}
    for label in ("High", "Low"):
        sums, counts = [], []
        for shift in SHIFTS:
            s, c = per_day_sums(ratio, shifted_labels(ratio, bands, shift), label, days)
            sums.append(s)
            counts.append(c)
        day_sums, day_counts = np.array(sums).T, np.array(counts).T  # days x shifts
        rows_sums[label], rows_counts[label] = day_sums, day_counts
        means = day_sums.sum(axis=0) / day_counts.sum(axis=0)
        boot = (weights @ day_sums) / (weights @ day_counts)  # resamples x shifts
        gap = boot - boot[:, [SHIFTS.index(0)]]
        rows[label] = (
            means,
            means - means[SHIFTS.index(0)],
            np.percentile(gap, 2.5, axis=0),
            np.percentile(gap, 97.5, axis=0),
        )
    normal_sums, normal_counts = per_day_sums(ratio, shifted_labels(ratio, bands, 0), "Normal", days)
    normal_mean = normal_sums.sum() / normal_counts.sum()
    # A flat curve (no dip in High half-hours at all) must not pass as "the clocks agree".
    boot_normal = (weights @ normal_sums) / (weights @ normal_counts)
    dip = rows["High"][0][SHIFTS.index(0)] - normal_mean
    boot_dip = (weights @ rows_sums["High"][:, SHIFTS.index(0)]) / (
        weights @ rows_counts["High"][:, SHIFTS.index(0)]
    ) - boot_normal
    table = pd.DataFrame({"shift_half_hours": SHIFTS})
    for label, key in (("High", "high"), ("Low", "low")):
        means, gap0, low, high = rows[label]
        table[f"{key}_mean_ratio"] = means
        table[f"{key}_gap_to_shift0"] = gap0
        table[f"{key}_gap_ci_low"] = low
        table[f"{key}_gap_ci_high"] = high
    table["normal_mean_ratio_at_shift0"] = normal_mean
    table["dip_high_minus_normal_at_shift0"] = dip
    table["dip_ci_high"] = np.percentile(boot_dip, 97.5)
    table.insert(0, "season", season)
    return table


def decide(tables: dict[str, pd.DataFrame]) -> dict:
    """Apply the rule fixed in docs/analysis_plan.md to the two season tables."""
    out: dict = {"seasons": {}}
    for season, table in tables.items():
        zero = table[table["shift_half_hours"] == 0].iloc[0]
        others = table[table["shift_half_hours"] != 0]
        high_better = others[others["high_gap_ci_high"] < 0]
        low_better = others[others["low_gap_ci_low"] > 0]
        out["seasons"][season] = {
            "high_at_shift0": float(zero["high_mean_ratio"]),
            "normal_at_shift0": float(zero["normal_mean_ratio_at_shift0"]),
            "dip_at_shift0": bool(zero["dip_ci_high"] < 0),
            "best_high_shift": int(table.loc[table["high_mean_ratio"].idxmin(), "shift_half_hours"]),
            "best_low_shift": int(table.loc[table["low_mean_ratio"].idxmax(), "shift_half_hours"]),
            "high_shifts_clearly_better_than_0": [int(s) for s in high_better["shift_half_hours"]],
            "low_shifts_clearly_better_than_0": [int(s) for s in low_better["shift_half_hours"]],
        }
    winter, summer = out["seasons"]["winter"], out["seasons"]["summer"]
    if not (winter["dip_at_shift0"] and summer["dip_at_shift0"]):
        out.update(
            verdict="unresolved", reason="no clear dip in High half-hours at shift 0 in at least one season"
        )
    elif winter["high_shifts_clearly_better_than_0"] or winter["low_shifts_clearly_better_than_0"]:
        out.update(verdict="unresolved", reason="winter does not fit shift 0")
    elif not summer["high_shifts_clearly_better_than_0"]:
        if summer["low_shifts_clearly_better_than_0"]:
            out.update(
                verdict="unresolved", reason="High fits shift 0 in summer but Low prefers another shift"
            )
        else:
            out.update(verdict="as_written", summer_shift_half_hours=0)
    else:
        table = tables["summer"]
        better = table[table["shift_half_hours"].isin(summer["high_shifts_clearly_better_than_0"])]
        best = int(better.loc[better["high_mean_ratio"].idxmin(), "shift_half_hours"])
        # Low may also show several shifts clearly better than 0. It disagrees only if its best one differs.
        low_disagrees = bool(summer["low_shifts_clearly_better_than_0"]) and summer["best_low_shift"] != best
        if not low_disagrees:
            out.update(verdict="summer_offset", summer_shift_half_hours=best)
        else:
            out.update(verdict="unresolved", reason="High and Low prefer different shifts in summer")
    return out


def contrast_by_shift(ratio: pd.Series, bands: pd.DataFrame, mask: np.ndarray) -> dict[int, float]:
    """Mean ratio over Low half-hours minus mean ratio over High half-hours, for each shift, on some days.

    The right alignment has the largest contrast. A shift with no High or no Low half-hour gives NaN.
    """
    values = ratio.to_numpy()[mask]
    out = {}
    for shift in SHIFTS:
        labels = shifted_labels(ratio, bands, shift)[mask]
        high, low = values[labels == "High"], values[labels == "Low"]
        out[shift] = float(low.mean() - high.mean()) if len(high) and len(low) else float("nan")
    return out


def best_shift(contrast: dict[int, float]) -> int | None:
    """The shift with the largest contrast, or None when there is nothing to compare."""
    valid = {shift: value for shift, value in contrast.items() if not np.isnan(value)}
    return max(valid, key=valid.__getitem__) if valid else None


def monthly_view(ratio: pd.Series, bands: pd.DataFrame) -> pd.DataFrame:
    """The best shift in each month and in the fortnights either side of the two clock changes.

    Descriptive only. It looks at the same data as the test above and was added after seeing that result,
    to see whether the best shift moves at the clock changes.
    """
    days = pd.Series(ratio.index.date)
    rows: list[dict] = []
    for month in range(1, 13):
        contrast = contrast_by_shift(ratio, bands, (ratio.index.month == month))
        rows.append(
            {
                "period": f"2013-{month:02d}",
                **{f"contrast_{shift:+d}": value for shift, value in contrast.items()},
            }
        )
    windows = {
        "14 days before 31 March": (date(2013, 3, 17), date(2013, 3, 30)),
        "14 days after 31 March": (date(2013, 4, 1), date(2013, 4, 14)),
        "14 days before 27 October": (date(2013, 10, 13), date(2013, 10, 26)),
        "14 days after 27 October": (date(2013, 10, 28), date(2013, 11, 10)),
    }
    for name, (first, last) in windows.items():
        contrast = contrast_by_shift(ratio, bands, ((days >= first) & (days <= last)).to_numpy())
        rows.append({"period": name, **{f"contrast_{shift:+d}": value for shift, value in contrast.items()}})
    table = pd.DataFrame(rows)
    table.insert(
        1, "best_shift_half_hours", [best_shift({s: r[f"contrast_{s:+d}"] for s in SHIFTS}) for r in rows]
    )
    return table


def morning_lag(profile: pd.DataFrame) -> dict:
    """Readings only: the shift that makes the Std morning profile of summer most like winter's.

    Both average profiles are scaled to mean 0 and spread 1 over 05:00 to 10:00. The lag is the number of
    half-hours by which summer is read ahead: summer(h + lag) is compared with winter(h).
    """
    std = profile[profile["tariff_group"] == "Std"].copy()
    std["date"] = pd.to_datetime(std["date"])
    std["mean"] = std["sum_kwh"] / std["readings"]
    month = std["date"].dt.month
    by_hour = {}
    for name, months in (("winter", (12, 1, 2)), ("summer", (6, 7, 8))):
        by_hour[name] = std[month.isin(months)].groupby("half_hour")["mean"].mean()

    def scaled(series: pd.Series, hours) -> np.ndarray:
        values = series.reindex(list(hours)).to_numpy()
        return (values - values.mean()) / values.std()

    winter = scaled(by_hour["winter"], MORNING)
    errors = {
        lag: float(((scaled(by_hour["summer"], [h + lag for h in MORNING]) - winter) ** 2).sum())
        for lag in LAGS
    }
    best = min(errors, key=errors.__getitem__)
    return {"best_lag_half_hours": best, "squared_error_by_lag": errors}


def main(
    profile_path: Path = Path("/scratch/profile/group_half_hour_2013.csv"),
    tariffs_path: Path = Path("/data/raw/tariffs/Tariffs.xlsx"),
    results_dir: Path = Path("/work/results"),
) -> None:
    profile = pd.read_csv(profile_path)
    bands = read_bands(tariffs_path)
    ratio = ratio_series(profile)
    tables = {
        season: season_table(ratio, bands, season, RESAMPLES, seed=0) for season in ("winter", "summer")
    }
    result = {**decide(tables), "readings_morning_lag": morning_lag(profile), "resamples": RESAMPLES}
    results_dir.mkdir(parents=True, exist_ok=True)
    pd.concat(tables.values()).round(6).to_csv(results_dir / "m2_clock_test.csv", index=False)
    monthly = monthly_view(ratio, bands)
    monthly.round(6).to_csv(results_dir / "m2_clock_by_month.csv", index=False)
    result["best_shift_by_period"] = dict(
        zip(monthly["period"], monthly["best_shift_half_hours"], strict=True)
    )
    (results_dir / "m2_clock_test.json").write_text(json.dumps(result, indent=2) + "\n")
    print(pd.concat(tables.values()).round(4).to_string(index=False))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
