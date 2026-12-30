"""Run the real steps on made-up households and check that they find what was planted in them.

    python -m smartmeters.demo                  # homes that respond to the prices
    python -m smartmeters.demo --no-response    # homes that do not: the steps must find nothing
    python -m smartmeters.demo --keep /tmp/demo # keep the files (default: a folder that is deleted)

The households are invented, so no figure this prints says anything about London. What it shows is that
the code runs from a raw zip to the what-if table, and that the method recovers a known answer.
The models of milestone 6 and the Power BI export are not part of it.
"""

import argparse
import contextlib
import json
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd

from smartmeters import (
    audit,
    bills,
    clock,
    compare,
    home_profile,
    ingest,
    panel,
    responders,
    usage_change,
    whatif,
)
from smartmeters.spark import SMALL_DATA_ARGS

HOMES = {"Std": 30, "ToU": 30}
SEED = 2026
HIGH_CUT = (0.05, 0.35)  # each price-group home cuts this share of its use at High prices, drawn evenly
LOW_RISE = 0.2  # and uses this much more at Low prices
# Both bounds were fixed before the first run. From the noise put into the readings, chance moves a gap by
# about 0.001 kWh at this size: a tenth of a planted gap is about four times that.
GAP_TOLERANCE = 0.10  # share of the planted figure
ZERO_BOUND_KWH = 0.004  # with no response: a tenth of what is planted when the homes do respond
RANK_AT_LEAST = 0.8  # rank correlation between each home's planted and found cut
BANNER = "MADE-UP HOMES. Nothing here is about London or about any real household."
HEADER = "LCLid,stdorToU,DateTime,KWH/hh (per half hour) "


def schedule(rng: np.random.Generator) -> pd.DataFrame:
    """A made-up 2013 price table: one six-hour High block on 80 days and a Low one on 140 others."""
    stamps = pd.date_range("2013-01-01", "2013-12-31 23:30", freq="30min")
    band = np.full(len(stamps), "Normal", dtype=object)
    days = rng.permutation(365)
    for name, chosen in (("High", days[:80]), ("Low", days[80:220])):
        for day in chosen:
            first = day * 48 + rng.integers(0, 37)
            band[first : first + 12] = name
    return pd.DataFrame({"ts": stamps, "band": band})


def household_readings(rng: np.random.Generator, bands: pd.DataFrame, respond: bool):
    """Yield (household, group, kWh per stamp, planted) for every home, and the stamps with the first call.

    Stamps are UTC and mark the end of the half-hour; the price labels are London time at its start. That
    is the reading of the two clocks that the real analysis uses. `planted` holds what the response added
    on average to a High and to a Low half-hour (negative means less use).
    """
    stamps = pd.date_range("2012-01-01 00:30", "2014-01-01 00:00", freq="30min")
    start = (stamps - pd.Timedelta(30, unit="min")).tz_localize("UTC").tz_convert("Europe/London")
    start = start.tz_localize(None)
    band = bands.set_index("ts")["band"].reindex(start).to_numpy()  # empty outside 2013
    high, low = band == "High", band == "Low"
    slot = start.hour * 2 + start.minute // 30
    season = 1 + 0.2 * np.cos(2 * np.pi * start.dayofyear.to_numpy() / 365)
    day = (start.normalize() - start[0].normalize()).days.to_numpy()

    number = 0
    for group, homes in HOMES.items():
        for _ in range(homes):
            number += 1
            shape = np.repeat([0.5, 1.1, 0.9, 1.6, 0.9], [12, 8, 14, 12, 2])
            shape[34:46] *= rng.uniform(0.7, 1.5)  # homes differ in how much they use in the evening
            usual = (
                rng.lognormal(np.log(0.2), 0.4)
                * shape[slot]
                * season
                * rng.lognormal(0, 0.2, day.max() + 1)[day]
                * rng.lognormal(-0.125, 0.5, len(stamps))
            )
            kwh = usual.copy()
            if respond and group == "ToU":
                kwh[high] *= 1 - rng.uniform(*HIGH_CUT)
                kwh[low] *= 1 + LOW_RISE
            planted = {"High": (kwh - usual)[high].mean(), "Low": (kwh - usual)[low].mean()}
            yield f"DEMO{number:04d}", group, stamps, kwh.round(3), planted


def write_inputs(folder: Path, respond: bool) -> dict:
    """Write the zip and the tariff file in the form of the real ones. Returns what was planted."""
    rng = np.random.default_rng(SEED)
    bands = schedule(rng)
    folder.mkdir(parents=True, exist_ok=True)
    book = openpyxl.Workbook(write_only=True)
    sheet = book.create_sheet("Sheet1")
    sheet.append(["TariffDateTime", "Tariff"])
    for stamp, band in zip(bands["ts"], bands["band"], strict=True):
        sheet.append([stamp.to_pydatetime(), band])
    book.save(folder / "Tariffs.xlsx")

    planted: dict = {"rows": 0, "nulls": 0, "repeats": 0, "homes": {}}
    text = None
    csv_path = folder / "made_up.csv"
    with csv_path.open("w", newline="\n") as out:
        out.write(HEADER + "\n")
        for household, group, stamps, kwh, effect in household_readings(rng, bands, respond):
            if text is None:
                text = stamps.strftime("%Y-%m-%d %H:%M:%S.0000000").to_numpy()
            rows = pd.DataFrame({"a": household, "b": group, "c": text, "d": [f" {v} " for v in kwh]})
            # The real file's oddities: the word Null on a stamp off the grid, and rows sent twice.
            odd = pd.DataFrame(
                {"a": [household], "b": [group], "c": ["2012-12-15 10:17:00.0000000"], "d": ["Null"]}
            )
            again = rows.iloc[rng.choice(len(rows), 5, replace=False)]
            pd.concat([rows, again, odd]).to_csv(out, header=False, index=False, lineterminator="\n")
            planted["rows"] += len(rows) + len(again) + 1
            planted["nulls"] += 1
            planted["repeats"] += len(again)
            planted["homes"][household] = {"group": group, **effect}
    with zipfile.ZipFile(folder / "made_up.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=1) as archive:
        archive.write(csv_path, csv_path.name)
    csv_path.unlink()
    return planted


def run_steps(work: Path, say) -> None:
    """The real steps, in the order docs/running.md gives, each writing under `work`."""
    tariffs, results, scratch = work / "Tariffs.xlsx", work / "results", work / "scratch"
    parquet, profile = scratch / "parquet", scratch / "group_half_hour_2013.csv"
    days, homes, audited = scratch / "panel", scratch / "home", scratch / "audit"
    ingested = results / "m1_ingest_summary.json"

    say("ingest: zip to Parquet")
    ingest.main(work / "made_up.zip", scratch / "interim", parquet, ingested)
    say("compare: first comparison of the groups")
    compare.main(parquet, tariffs, profile, results)
    say("clock: how the price labels line up with the readings")
    clock.main(profile, tariffs, results)
    say("audit: checks on the readings")
    audit.main(parquet, ingested, results, audited)
    say("panel: one row per household and day")
    panel.main(parquet, tariffs, results, days)
    say("usage change: did usage change?")
    usage_change.run_pretrend(days, results)
    usage_change.run_answer(days, results, audited / "household_audit.csv")
    say("bills: what happened to bills?")
    bills.run_before(days, results)
    bills.run_answer(days, results)
    say("responders: who responded?")
    home_profile.main(parquet, days, homes, results)
    if responders.run_check(days, homes, results)["by_labels"]["aligned"]["distinguishable"]:
        responders.run_rules(days, homes, results)
    say("what-if: the figures behind the app")
    whatif.run(days, homes, results)


def gap_row(band: str, planted: float, found: float) -> tuple[str, str, str, bool]:
    """A found gap must be within a tenth of the planted one, or near zero when nothing was planted."""
    allowed = GAP_TOLERANCE * abs(planted) if planted else ZERO_BOUND_KWH
    return (
        f"Price group against flat group at {band} prices, kWh per half-hour",
        f"{planted:+.4f}",
        f"{found:+.4f}",
        bool(abs(found - planted) <= allowed),
    )


def judge(work: Path, planted: dict, respond: bool) -> list[tuple[str, str, str, bool]]:
    """One row per check: what, planted, found, and whether they agree."""
    results = work / "results"
    read = json.loads((results / "m1_ingest_summary.json").read_text())
    counts = (
        ("Rows in the zip", "rows", "csv_rows"),
        ("Readings that say Null", "nulls", "kwh_null_literal"),
    )
    rows = [
        (name, str(planted[ours]), str(read[theirs]), planted[ours] == read[theirs])
        for name, ours, theirs in (*counts, ("Rows sent twice", "repeats", "exact_duplicates"))
    ]
    tou = pd.DataFrame(planted["homes"]).T.query("group == 'ToU'").astype({"High": float, "Low": float})
    within = pd.read_csv(results / "m3_within_2013.csv").set_index(["labels", "band"])["gap_kwh"]
    rows += [gap_row(band, tou[band].mean(), within["aligned", band]) for band in ("High", "Low")]

    spread = json.loads((results / "m5_spread.json").read_text())["by_labels"]["aligned"]
    yes = {True: "yes", False: "no"}
    apart = spread["distinguishable"]
    rows.append(("Do homes stand out from the flat group?", yes[respond], yes[apart], apart == respond))
    if respond:
        seasons = json.loads((results / "m2_clock_test.json").read_text())["seasons"]
        shifts = [seasons[s]["best_high_shift"] for s in ("winter", "summer")]
        rows.append(
            (
                "Best label shift, winter and summer (half-hours)",
                "-1, 1",
                f"{shifts[0]}, {shifts[1]}",
                shifts == [-1, 1],
            )
        )
        monthly = pd.read_csv(work / "scratch" / "home" / "contrast_by_month.csv")
        cut = responders.cuts(monthly, "aligned")["cut"].reindex(tou.index)
        rank = responders.rank_correlation((-tou["High"]).to_numpy(), cut.to_numpy())
        rows.append(
            (
                "Homes ranked by their cut: agreement with the planted order",
                f">= {RANK_AT_LEAST}",
                f"{rank:.2f}",
                rank >= RANK_AT_LEAST,
            )
        )
    return rows


def demo(work: Path, respond: bool) -> bool:
    began = time.monotonic()
    log_path = work / "steps.log"
    console = sys.stdout

    def say(line: str) -> None:
        print(f"[{time.monotonic() - began:5.0f} s] {line}", file=console, flush=True)

    say(BANNER)
    say(f"writing {sum(HOMES.values())} made-up homes over two years")
    planted = write_inputs(work, respond)
    try:
        with log_path.open("w") as log, contextlib.redirect_stdout(log):
            run_steps(work, say)
    except BaseException:
        print("".join(log_path.read_text().splitlines(keepends=True)[-30:]), file=sys.stderr)
        raise
    rows = judge(work, planted, respond)
    print(f"\n{BANNER}\n")
    print(f"{'Check':<62}{'Planted':>12}{'Found':>12}   Agrees")
    for name, expected, found, ok in rows:
        print(f"{name:<62}{expected:>12}{found:>12}   {'yes' if ok else 'NO'}")
    passed = all(row[3] for row in rows)
    print(
        f"\n{'All checks agree' if passed else 'SOME CHECKS DO NOT AGREE'} "
        f"after {time.monotonic() - began:.0f} s. {BANNER}"
    )
    return passed


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="python -m smartmeters.demo", description=BANNER)
    parser.add_argument("--no-response", action="store_true", help="homes that do not react to prices")
    parser.add_argument("--keep", type=Path, help="write the files here and keep them")
    args = parser.parse_args(argv)
    os.environ.setdefault("PYSPARK_SUBMIT_ARGS", SMALL_DATA_ARGS)
    if args.keep:
        args.keep.mkdir(parents=True, exist_ok=True)
        passed = demo(args.keep, not args.no_response)
    else:
        with tempfile.TemporaryDirectory(prefix="demo-") as folder:
            passed = demo(Path(folder), not args.no_response)
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main(sys.argv[1:])
