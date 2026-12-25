"""The numbers behind the what-if screen: what the 2013 prices would have done to a flat-price home.

    python -m smartmeters.whatif

Definitions are in docs/analysis_plan.md (the milestone 7 entry). The output holds group figures only.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from smartmeters.bills import FULL_YEAR, YEARLY_MIN_READINGS
from smartmeters.panel import VERSIONS
from smartmeters.responders import HOME_DIR, features
from smartmeters.tariffs import STD_PENCE_PER_KWH, TOU_PENCE_PER_KWH
from smartmeters.usage_change import PANEL_DIR, RESULTS_DIR, load_days

MOVES = tuple(range(0, 101, 5))  # percent of High use charged at the Normal price instead
EVENING_GROUPS = ("less", "typical", "more")  # thirds by evening share, lowest first
COLUMNS = ["household_id", "tariff_group", "day", "readings", "kwh"]
COLUMNS += [f"{band}_kwh_{version}" for band in ("high", "low") for version in VERSIONS]


def shares(year: pd.DataFrame, version: str) -> pd.DataFrame:
    """One row per household with enough 2013 readings: yearly kWh and the High and Low shares of it.

    A household that used nothing has no shares.
    """
    totals = year.groupby("household_id")[
        ["readings", "kwh", f"high_kwh_{version}", f"low_kwh_{version}"]
    ].sum()
    totals = totals[totals["readings"] >= YEARLY_MIN_READINGS]
    return pd.DataFrame(
        {
            "yearly_kwh": totals["kwh"] * FULL_YEAR / totals["readings"],
            "high": totals[f"high_kwh_{version}"] / totals["kwh"],
            "low": totals[f"low_kwh_{version}"] / totals["kwh"],
        }
    )


def saving_rate(homes: pd.DataFrame, move: float = 0.0, high_shift: float = 0.0, low_shift: float = 0.0):
    """Pence saved per kWh against the flat price, for each home.

    `move` is the fraction of High use charged at the Normal price. The shifts add to the shares of use.
    """
    high = (homes["high"] * (1 - move) + high_shift).clip(lower=0)
    low = homes["low"] + low_shift
    normal = 1 - high - low
    price = high * TOU_PENCE_PER_KWH["High"] + low * TOU_PENCE_PER_KWH["Low"]
    return STD_PENCE_PER_KWH - price - normal * TOU_PENCE_PER_KWH["Normal"]


def evening_groups(profile: pd.DataFrame, households: pd.Index) -> pd.Series:
    """Which third of evening share each household is in. Those with no readings then are left out."""
    seen = households.intersection(profile["household_id"].unique())
    share = features(profile, seen)["evening_share"]
    third = pd.qcut(share.rank(method="first"), 3, labels=list(EVENING_GROUPS))
    return third.astype(str)


def trial_shifts(usage: pd.DataFrame, version: str) -> tuple[float, float]:
    """Change in the High and Low shares of use that milestone 3 measured, as fractions."""
    rows = usage[(usage["run"] == "headline") & (usage["labels"] == version)].set_index("outcome")
    high, low = (float(rows.loc[f"{band}_share_points", "estimate"]) / 100 for band in ("high", "low"))
    return high, low


def check_milestone_4(homes: pd.DataFrame, published: pd.DataFrame, version: str) -> None:
    """With nothing moved, the saving must be the milestone 4 figure for flat-price homes."""
    row = published[
        (published["labels"] == version)
        & (published["sample"] == "at_least_95_percent_of_2013")
        & (published["group"] == "Std")
    ].iloc[0]
    # A home that used nothing saved nothing, which is how the bills of milestone 4 count it.
    pounds = (saving_rate(homes) * homes["yearly_kwh"] / 100).fillna(0.0)
    ours = [len(homes), pounds.mean(), pounds.median()]
    theirs = [row["households"], row["mean_saving"], row["median_saving"]]
    if not np.allclose(ours, theirs, rtol=0, atol=1e-9):
        raise RuntimeError(f"{version}: homes, mean, median {ours} do not match milestone 4 {theirs}")


def table(year: pd.DataFrame, profile: pd.DataFrame, usage: pd.DataFrame, published: pd.DataFrame):
    """One row per label version, evening group and move: the spread of the saving per kWh across homes."""
    year = year[year["tariff_group"] == "Std"]
    rows = []
    for version in VERSIONS:
        homes = shares(year, version)
        check_milestone_4(homes, published, version)
        homes = homes[homes["yearly_kwh"] > 0]  # a saving per kWh needs some use
        third = evening_groups(profile, homes.index)
        groups = {"all": homes} | {name: homes.loc[third.index[third == name]] for name in EVENING_GROUPS}
        high_shift, low_shift = trial_shifts(usage, version)
        for evening, part in groups.items():
            rates = {str(m): saving_rate(part, move=m / 100) for m in MOVES}
            rates["trial"] = saving_rate(part, high_shift=high_shift, low_shift=low_shift)
            for move, rate in rates.items():
                low, middle, high = np.percentile(rate, [5, 50, 95])
                rows.append(
                    {
                        "labels": version,
                        "evening": evening,
                        "move": move,
                        "households": len(part),
                        "rate_p5": low,
                        "rate_p50": middle,
                        "rate_p95": high,
                        "share_paying_less": float((rate > 0).mean()),
                        "median_kwh": float(part["yearly_kwh"].median()),
                        "flat_pence": STD_PENCE_PER_KWH,
                    }
                )
    return pd.DataFrame(rows)


def run(panel_dir: Path = PANEL_DIR, home_dir: Path = HOME_DIR, results_dir: Path = RESULTS_DIR):
    year = load_days(panel_dir, COLUMNS, 2013, 2013)
    out = table(
        year,
        pd.read_parquet(home_dir / "profile"),
        pd.read_csv(results_dir / "m3_usage_change.csv"),
        pd.read_csv(results_dir / "m4_yearly_bills.csv"),
    )
    out.to_csv(results_dir / "m7_whatif.csv", index=False, lineterminator="\n")
    print(out[(out["labels"] == "aligned") & out["move"].isin(["0", "50", "100", "trial"])].to_string())
    return out


if __name__ == "__main__":
    run()
